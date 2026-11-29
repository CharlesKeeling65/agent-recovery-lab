"""Read bounded, inert v1 trace records. All names in records are labels."""

import json
import os
import re
import stat
from pathlib import Path


MAX_BYTES = 256 * 1024
MAX_EVENTS = 512
MAX_TEXT = 128
MAX_COUNT = 1_000_000_000
_REVISION = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_HEADER = {"schema_version", "case_id", "origin", "target"}
_TARGET = {"task", "attempt", "revision", "artifact", "check", "effect", "expected_count"}
_EVENT = {"type", "source", "task", "attempt", "revision"}
# The second allowed source for each type is the agent's own account.
_KINDS = {
    "attempt_started": ("coordinator", set()),
    "cancelled": ("coordinator", set()),
    "turn_ended": ("transport", set()),
    "submission": ("transport", {"operation", "state"}),
    "artifact": ("observer", {"name", "present"}),
    "check": ("observer", {"name", "passed"}),
    "effect_count": ("observer", {"name", "count"}),
}


class TraceError(ValueError):
    """An input error with a stable machine-readable code."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


def _read_utf8(path: Path) -> str:
    # O_NONBLOCK keeps a POSIX FIFO substituted between stat and open from
    # waiting on a writer. Check the actual descriptor before reading bytes.
    def opener(name, flags):
        return os.open(name, flags | getattr(os, "O_NONBLOCK", 0))

    try:
        if not stat.S_ISREG(path.stat().st_mode):
            raise TraceError("INPUT_IO", "Expected a regular trace file.")
        with open(path, "rb", opener=opener) as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode):
                raise TraceError("INPUT_IO", "Expected a regular trace file.")
            if info.st_size > MAX_BYTES:
                raise TraceError("INPUT_LIMIT", "Trace exceeds 256 KiB.")
            data = stream.read(MAX_BYTES + 1)
    except OSError as error:
        raise TraceError("INPUT_IO", "Could not read the trace file.") from error
    if len(data) > MAX_BYTES:
        raise TraceError("INPUT_LIMIT", "Trace exceeds 256 KiB.")
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError as error:
        raise TraceError("INVALID_JSON", "Expected UTF-8 input.") from error


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _reject_constant(token):
    raise ValueError("non-finite constant")


def _decode(record: str, where: str):
    # Bound nesting before entering the platform JSON decoder. Valid v1 data
    # uses at most three containers; brackets in text labels are inert.
    depth = 0
    in_string = False
    escaped = False
    for char in record:
        if in_string:
            if escaped:
                escaped = False
            elif char == "\\":
                escaped = True
            elif char == '"':
                in_string = False
        elif char == '"':
            in_string = True
        elif char in "[{":
            depth += 1
            if depth > 8:
                raise TraceError("INPUT_LIMIT", f"JSON nesting exceeds eight containers in {where}.")
        elif char in "]}":
            depth -= 1
            if depth < 0:
                raise TraceError("INVALID_JSON", f"Unexpected closing delimiter in {where}.")
    try:
        return json.loads(record, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
    except (ValueError, RecursionError) as error:
        raise TraceError("INVALID_JSON", f"Invalid or ambiguous JSON in {where}.") from error


def _fields(record, expected: set, where: str) -> None:
    if not isinstance(record, dict) or record.keys() != expected:
        raise TraceError("INVALID_SCHEMA", f"Unexpected fields or record shape in {where}.")


def _text(value, where: str) -> None:
    if not isinstance(value, str) or not 1 <= len(value) <= MAX_TEXT or not value.isprintable():
        raise TraceError("INVALID_SCHEMA", f"Expected 1–128 printable characters in {where}.")


def _revision(value, where: str) -> None:
    if not isinstance(value, str) or not _REVISION.fullmatch(value):
        raise TraceError("INVALID_SCHEMA", f"Expected a full lowercase Git object ID in {where}.")


def _count(value, where: str) -> None:
    if type(value) is not int or not 0 <= value <= MAX_COUNT:
        raise TraceError("INVALID_SCHEMA", f"Expected an integer from 0 to {MAX_COUNT} in {where}.")


def _header(record, fields) -> None:
    if not isinstance(record, dict) or type(record.get("schema_version")) is not int:
        raise TraceError("INVALID_SCHEMA", "Expected an integer schema_version.")
    if record["schema_version"] != 1:
        raise TraceError("UNSUPPORTED_VERSION", "Only schema_version 1 is supported.")
    _fields(record, fields, "trace header")
    _text(record["case_id"], "case_id")
    if record["origin"] not in ("synthetic", "local-git", "adapter"):
        raise TraceError("INVALID_SCHEMA", "Unknown trace origin.")
    target = record["target"]
    _fields(target, _TARGET, "target")
    for field in ("task", "attempt", "artifact", "check", "effect"):
        _text(target[field], f"target.{field}")
    _revision(target["revision"], "target.revision")
    _count(target["expected_count"], "target.expected_count")


def _event(record, index: int) -> None:
    where = f"event {index}"
    if not isinstance(record, dict):
        raise TraceError("INVALID_SCHEMA", f"Expected an object for {where}.")
    kind = record.get("type")
    if not isinstance(kind, str) or kind not in _KINDS:
        raise TraceError("INVALID_SCHEMA", f"Unknown event type in {where}.")
    source, extra = _KINDS[kind]
    if kind == "artifact" and "sha256" in record:
        if record.get("present") is not True:
            raise TraceError("INVALID_SCHEMA", f"An artifact digest requires present=true in {where}.")
        digest = record["sha256"]
        if not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise TraceError("INVALID_SCHEMA", f"Expected 64 lowercase hex digits in {where}.sha256.")
        extra = extra | {"sha256"}
    _fields(record, _EVENT | extra, where)
    if record["source"] not in (source, "agent"):
        raise TraceError("INVALID_SCHEMA", f"Unexpected source for {kind} in {where}.")
    for field in ("task", "attempt"):
        _text(record[field], f"{where}.{field}")
    _revision(record["revision"], f"{where}.revision")
    if kind == "submission":
        _text(record["operation"], f"{where}.operation")
        if record["state"] not in ("unknown", "confirmed"):
            raise TraceError("INVALID_SCHEMA", f"Unknown submission state in {where}.")
    if "name" in extra:
        _text(record["name"], f"{where}.name")
    for field in ("present", "passed"):
        if field in extra and type(record[field]) is not bool:
            raise TraceError("INVALID_SCHEMA", f"Expected a boolean in {where}.{field}.")
    if kind == "effect_count":
        _count(record["count"], f"{where}.count")


def load_trace(path: Path) -> dict:
    """Read one .json or .jsonl file and return its validated JSON object."""
    path = Path(path)
    if path.suffix not in (".json", ".jsonl"):
        raise TraceError("INVALID_SCHEMA", "Expected a .json or .jsonl trace file.")
    data = _read_utf8(path)
    if path.suffix == ".jsonl":
        # Split on LF only. Unicode line separators inside JSON strings must
        # reach field validation. Strip at most one optional terminal newline.
        records = data.removesuffix("\n").split("\n", MAX_EVENTS + 1)
        if len(records) > MAX_EVENTS + 1:
            raise TraceError("INPUT_LIMIT", "Trace exceeds 512 events.")
        trace = _decode(records[0], "line 1")
        _header(trace, _HEADER)
        trace["events"] = [_decode(row, f"line {i}") for i, row in enumerate(records[1:], 2)]
    else:
        trace = _decode(data, "trace")
        _header(trace, _HEADER | {"events"})

    events = trace["events"]
    if not isinstance(events, list):
        raise TraceError("INVALID_SCHEMA", "Expected an events array.")
    if len(events) > MAX_EVENTS:
        raise TraceError("INPUT_LIMIT", "Trace exceeds 512 events.")
    for index, event in enumerate(events, 1):
        _event(event, index)
    return trace
