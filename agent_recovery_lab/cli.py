"""Command-line interface for the v1 replay lab."""

import argparse
import json
import os
import sys
import tempfile
from pathlib import Path

from .policy import evaluate
from .report import render_report
from .trace import TraceError, load_trace

CASES = Path(__file__).with_name("cases")
CASE_FILES = (
    "01-clean.json",
    "02-missing-artifact.json",
    "03-stale-revision.json",
    "04-duplicate-effect.json",
    "05-cancelled-handoff.json",
)
MAX_REPORT_TRACES = 32


def example_paths() -> list[Path]:
    return [CASES / filename for filename in CASE_FILES]


def table(results: list[dict], filenames: tuple[str, ...] = ()) -> str:
    columns = ("Case ID", "Naive", "Evidence", "Reason codes")
    if filenames:
        columns = ("Fixture", *columns)
    rows = [columns]
    for index, result in enumerate(results):
        row = (
            result["case_id"], result["naive"], result["evidence"],
            ", ".join(result["reasons"]) or "—",
        )
        rows.append((filenames[index], *row) if filenames else row)
    widths = [max(len(row[i]) for row in rows) for i in range(len(columns) - 1)]
    return "\n".join(
        "  ".join(value.ljust(width) for value, width in zip(row[:-1], widths))
        + "  " + row[-1] for row in rows
    )


def write_report(path: Path, html: str) -> None:
    # Publish only a complete document. The temporary file is on the same volume.
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(
            dir=path.parent, prefix=".replay-", suffix=".tmp", delete=False
        ) as stream:
            temporary = Path(stream.name)
            stream.write(html.encode("utf-8"))
        os.replace(temporary, path)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)


def parser() -> argparse.ArgumentParser:
    cli = argparse.ArgumentParser(
        prog="python -m agent_recovery_lab",
        description="Compare naive and evidence-based completion in offline v1 traces.",
    )
    commands = cli.add_subparsers(dest="command", required=True)
    commands.add_parser("demo", help="compare the five built-in synthetic cases")
    verify = commands.add_parser("verify", help="evaluate one JSON or JSONL trace")
    verify.add_argument("trace", metavar="TRACE", type=Path)
    verify.add_argument("--json", action="store_true", help="print the v1 JSON result")
    report = commands.add_parser("report", help="write a standalone HTML comparison")
    report.add_argument("traces", metavar="TRACE", type=Path, nargs="*",
                        help="trace files in display order (default: all five examples)")
    report.add_argument("-o", "--output", type=Path, default=Path("replay.html"),
                        help="HTML destination (default: replay.html)")
    return cli


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if args.command == "verify":
            result = evaluate(load_trace(args.trace))
            if args.json:
                print(json.dumps(result, ensure_ascii=True, sort_keys=True))
            else:
                print(f"Trace origin: {result['origin']}")
                print(table([result]))
            return 0 if result["evidence"] == "PASS" else 1

        if args.command == "demo":
            results = [evaluate(load_trace(path)) for path in example_paths()]
            print("Agent Recovery Lab  |  SYNTHETIC FIXTURES")
            print("Naive accepts any transport turn end. Evidence checks the target contract.\n")
            print(table(results, CASE_FILES))
            print("\nPASS depends on the supplied observations and their declared sources.")
            return 0

        paths = args.traces or example_paths()
        if len(paths) > MAX_REPORT_TRACES:
            print(f"INPUT_LIMIT: a report accepts up to {MAX_REPORT_TRACES} traces.", file=sys.stderr)
            return 2
        traces = [load_trace(path) for path in paths]
        # Do not let a report replace one of its inputs, including via an alias.
        if any(args.output.resolve() == path.resolve() for path in paths):
            print("OUTPUT_CONFLICT: the HTML destination refers to an input.", file=sys.stderr)
            return 2
        write_report(args.output, render_report(traces, filenames=[path.name for path in paths]))
        print(f"Wrote {ascii(str(args.output))} ({len(traces)} traces).")
        return 0
    except TraceError as exc:
        code, detail = exc.code, str(exc)
    except (OSError, RuntimeError) as exc:
        # Report output failures without echoing arbitrary filenames or OS-specific text.
        code, detail = "OUTPUT_IO", "Unable to write the requested report."
    if getattr(args, "json", False):
        print(json.dumps({"error": code, "message": detail}, sort_keys=True))
    else:
        print(f"{code}: {detail}", file=sys.stderr)
    return 2
