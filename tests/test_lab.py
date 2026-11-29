"""Replay contract regressions. Every input here is synthetic."""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path

from agent_recovery_lab.policy import evaluate
from agent_recovery_lab.trace import TraceError, load_trace


ROOT = Path(__file__).resolve().parents[1]
CASES = ROOT / "agent_recovery_lab" / "cases"
CLEAN = CASES / "01-clean.json"
STALE = CASES / "03-stale-revision.json"


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "agent_recovery_lab", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=10,
    )


def clean():
    return json.loads(CLEAN.read_text(encoding="utf-8"))


def event(trace, kind):
    return next(item for item in trace["events"] if item["type"] == kind and item["source"] != "agent")


def jsonl(trace):
    header = {key: value for key, value in trace.items() if key != "events"}
    return "\n".join(json.dumps(item) for item in [header, *trace["events"]]) + "\n"


class ReplayTests(unittest.TestCase):
    def reasons(self, trace):
        result = evaluate(trace)
        self.assertEqual(result["evidence"], "FAIL", result)
        return result["reasons"]

    def test_pair_differs_only_in_the_independent_check_revision(self):
        passing = load_trace(CLEAN)
        stale = load_trace(STALE)
        target = passing["target"]
        self.assertEqual(passing["case_id"], "note-revision-pair")
        bound = ("task", "attempt", "revision")
        ends = [entry for entry in passing["events"] if entry["type"] == "turn_ended"]
        self.assertEqual([entry["source"] for entry in ends], ["agent", "transport"])
        for entry in ends:
            self.assertEqual([entry[k] for k in bound], [target[k] for k in bound])
        artifact = event(passing, "artifact")
        self.assertEqual(artifact["source"], "observer")
        self.assertIs(artifact["present"], True)
        self.assertEqual(artifact["name"], target["artifact"])
        self.assertEqual(artifact["sha256"], hashlib.sha256(b"Release note\n").hexdigest())
        self.assertEqual([artifact[k] for k in bound], [target[k] for k in bound])
        receipt = event(passing, "check")
        self.assertEqual(receipt["source"], "observer")
        self.assertIs(receipt["passed"], True)
        self.assertEqual(receipt["name"], target["check"])
        self.assertEqual([receipt[k] for k in bound], [target[k] for k in bound])
        stale_receipt = event(stale, "check")
        self.assertNotEqual(stale_receipt["revision"], target["revision"])
        stale_receipt["revision"] = target["revision"]
        self.assertEqual(stale, passing)

    def test_observation_must_match_the_requested_subject(self):
        cases = (
            ("task", "different-task", "CHECK_MISSING"),
            ("attempt", "other-attempt", "CHECK_MISSING"),
            ("revision", "e" * 40, "CHECK_REVISION_MISMATCH"),
            ("name", "different-check", "CHECK_MISSING"),
            ("source", "agent", "CHECK_MISSING"),
        )
        for field, value, reason in cases:
            with self.subTest(field=field):
                trace = clean()
                event(trace, "check")[field] = value
                self.assertIn(reason, self.reasons(trace))

    def test_only_observations_after_completion_count(self):
        trace = clean()
        check = event(trace, "check")
        trace["events"].remove(check)
        trace["events"].insert(0, check)
        self.assertIn("CHECK_MISSING", self.reasons(trace))

    def test_latest_bound_artifact_and_check_control_their_results(self):
        cases = (
            ("artifact", {"present": False}, "ARTIFACT_ABSENT"),
            ("check", {"passed": False}, "CHECK_FAILED"),
        )
        for kind, change, reason in cases:
            with self.subTest(kind=kind):
                trace = clean()
                original = event(trace, kind)
                update = {**original, **change}
                if kind == "artifact":
                    del update["sha256"]
                trace["events"].append(update)
                self.assertIn(reason, self.reasons(trace))
                trace["events"].append(original.copy())
                self.assertEqual(evaluate(trace)["evidence"], "PASS")

    def test_excess_cumulative_effect_survives_replay_order_and_handoff(self):
        for position in ("before-start", "after-count"):
            for binding in ({}, {"attempt": "older"}, {"revision": "a" * 40}):
                with self.subTest(position=position, binding=binding):
                    trace = clean()
                    count = event(trace, "effect_count")
                    excess = {**count, **binding, "count": count["count"] + 1}
                    if position == "before-start":
                        trace["events"].insert(0, excess)
                    else:
                        trace["events"].extend([excess, count.copy()])
                    self.assertIn("EFFECT_COUNT_MISMATCH", self.reasons(trace))

    def test_other_ledgers_and_self_reported_excess_do_not_block_target(self):
        for difference in ({"task": "other-task"}, {"name": "other-effect"}, {"source": "agent"}):
            with self.subTest(difference=difference):
                trace = clean()
                count = event(trace, "effect_count")
                trace["events"].append({**count, **difference, "count": count["count"] + 1})
                self.assertEqual(evaluate(trace)["evidence"], "PASS")

    def test_undercount_can_reach_expected_total(self):
        trace = clean()
        count = event(trace, "effect_count")
        complete = count.copy()
        count["count"] = 0
        self.assertIn("EFFECT_COUNT_MISMATCH", self.reasons(trace))
        trace["events"].append(complete)
        self.assertEqual(evaluate(trace)["evidence"], "PASS")

    def test_latest_submission_requires_a_fresh_cumulative_count(self):
        trace = clean()
        submission = event(trace, "submission").copy()
        submission["operation"] = "next-receipt"
        submission["attempt"] = "previous-attempt"
        trace["events"].append(submission)
        self.assertIn("EFFECT_COUNT_MISSING", self.reasons(trace))
        trace["events"].append(event(trace, "effect_count").copy())
        self.assertEqual(evaluate(trace)["evidence"], "PASS")

    def test_unknown_on_same_task_requires_confirmation_for_same_operation(self):
        trace = clean()
        submission = event(trace, "submission")
        unresolved = {**submission, "operation": "pending", "state": "unknown"}
        trace["events"].insert(1, unresolved)
        self.assertIn("SUBMISSION_UNKNOWN", self.reasons(trace))
        trace["events"].insert(2, {**unresolved, "state": "confirmed"})
        self.assertEqual(evaluate(trace)["evidence"], "PASS")

    def test_agent_cannot_supply_transport_completion(self):
        trace = clean()
        event(trace, "turn_ended")["source"] = "agent"
        result = evaluate(trace)
        self.assertEqual(result["naive"], "FAIL")
        self.assertIn("TURN_END_MISSING", self.reasons(trace))

    def test_target_turn_must_follow_start_and_end_at_expected_revision(self):
        trace = clean()
        start = event(trace, "attempt_started")
        trace["events"].remove(start)
        self.assertIn("ATTEMPT_NOT_STARTED", self.reasons(trace))
        trace["events"].append(start)
        self.assertIn("TURN_END_MISSING", self.reasons(trace))
        finish = {**event(trace, "turn_ended"), "revision": "d" * 40}
        trace["events"].append(finish)
        self.assertIn("TURN_REVISION_MISMATCH", self.reasons(trace))

    def test_cancelled_or_superseded_target_fails(self):
        for change, reason in (
            ({"type": "cancelled"}, "ATTEMPT_CANCELLED"),
            ({"attempt": "next"}, "ATTEMPT_SUPERSEDED"),
            ({}, "AMBIGUOUS_ATTEMPT_START"),
        ):
            with self.subTest(reason=reason):
                trace = clean()
                trace["events"].append({**event(trace, "attempt_started"), **change})
                self.assertIn(reason, self.reasons(trace))

    def test_cancelled_foreign_attempt_cannot_poison_valid_target(self):
        trace = clean()
        foreign = {**event(trace, "attempt_started"), "task": "old-task"}
        cancellation = {**foreign, "type": "cancelled"}
        late_end = {**foreign, "type": "turn_ended", "source": "transport"}
        pending = {**event(trace, "submission"), "task": "old-task", "state": "unknown"}
        trace["events"] = [foreign, pending, cancellation, *trace["events"], late_end]
        self.assertEqual(evaluate(trace)["evidence"], "PASS")


class ReaderTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.path = self.directory / "case.json"

    def assert_invalid(self, data, code, path=None):
        path = self.path if path is None else path
        path.write_bytes(data)
        with self.assertRaises(TraceError) as caught:
            load_trace(path)
        self.assertEqual(caught.exception.code, code)

    def test_strict_schema(self):
        mutations = (
            ("root", "extra", 0),
            ("root", "schema_version", True),
            ("root", "origin", "unrecognized"),
            ("target", "expected_count", True),
            ("target", "expected_count", -1),
            ("target", "task", "line\nbreak"),
            ("target", "artifact", "x" * 129),
            ("target", "revision", "abc"),
            ("artifact", "present", 1),
            ("artifact", "source", "transport"),
            ("effect_count", "count", 1_000_000_001),
        )
        for where, key, value in mutations:
            with self.subTest(where=where, key=key, value=value):
                trace = clean()
                if where == "root":
                    record = trace
                elif where == "target":
                    record = trace["target"]
                else:
                    record = event(trace, where)
                record[key] = value
                self.assert_invalid(json.dumps(trace).encode(), "INVALID_SCHEMA")

    def test_unknown_version_and_missing_key(self):
        trace = clean()
        trace["schema_version"] = 2
        self.assert_invalid(json.dumps(trace).encode(), "UNSUPPORTED_VERSION")
        trace = clean()
        del event(trace, "artifact")["present"]
        self.assert_invalid(json.dumps(trace).encode(), "INVALID_SCHEMA")

    def test_optional_digest_is_valid_only_on_present_artifact(self):
        for digest in ("abcd", "a" * 65, "A" * 64, "x" * 64, 123, None):
            with self.subTest(digest=digest):
                trace = clean()
                event(trace, "artifact")["sha256"] = digest
                self.assert_invalid(json.dumps(trace).encode(), "INVALID_SCHEMA")
        trace = clean()
        artifact = event(trace, "artifact")
        artifact["present"] = False
        self.assert_invalid(json.dumps(trace).encode(), "INVALID_SCHEMA")
        del artifact["sha256"]
        for present in (True, False):
            with self.subTest(digest="omitted", present=present):
                artifact["present"] = present
                self.path.write_text(json.dumps(trace), encoding="utf-8")
                self.assertEqual(load_trace(self.path), trace)

    def test_invalid_encoding_syntax_and_ambiguous_json(self):
        for data in (
            b'{"origin":',
            b'{"case_id":"\xff"}',
            b'{"target":{"task":"one","task":"two"}}',
            b'{"number":NaN}',
            b'{"number":Infinity}',
        ):
            with self.subTest(data=data[:25]):
                self.assert_invalid(data, "INVALID_JSON")

    def test_nesting_limit_counts_containers_outside_of_strings(self):
        for depth in (9, 1500):
            with self.subTest(depth=depth):
                self.assert_invalid(b"[" * depth + b"]" * depth, "INPUT_LIMIT")
        trace = clean()
        trace["case_id"] = '[[[[[[[[[ brackets "quotes" slash \\ {{'
        self.path.write_text(json.dumps(trace), encoding="utf-8")
        self.assertEqual(load_trace(self.path), trace)

    def test_file_byte_limit_includes_whitespace(self):
        payload = json.dumps(clean()).encode()
        allowed = payload.ljust(256 * 1024, b" ")
        self.path.write_bytes(allowed)
        self.assertEqual(load_trace(self.path), clean())
        self.assert_invalid(allowed + b" ", "INPUT_LIMIT")

    def test_event_limit_for_both_encodings(self):
        trace = clean()
        trace["events"] = [event(trace, "attempt_started")] * 512
        for suffix, encode in ((".json", json.dumps), (".jsonl", jsonl)):
            with self.subTest(suffix=suffix):
                path = self.directory / ("case" + suffix)
                path.write_text(encode(trace), encoding="utf-8")
                self.assertEqual(len(load_trace(path)["events"]), 512)
                enlarged = {**trace, "events": [*trace["events"], trace["events"][0]]}
                self.assert_invalid(encode(enlarged).encode(), "INPUT_LIMIT", path)

    def test_jsonl_blank_event_record_rejected(self):
        path = self.directory / "case.jsonl"
        self.assert_invalid((jsonl(clean()) + "\n").encode(), "INVALID_JSON", path)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "requires POSIX FIFOs")
    def test_nonregular_input_rejected_without_waiting_for_writer(self):
        os.mkfifo(self.path)
        result = cli("verify", self.path, "--json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)["error"], "INPUT_IO")


class ReportText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.text = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)

    def handle_data(self, data):
        self.text.append(data)


class CommandTests(unittest.TestCase):
    def test_fixed_cases_exit_contract(self):
        expected = [
            ("note-revision-pair", []),
            ("missing-artifact", ["ARTIFACT_ABSENT"]),
            ("note-revision-pair", ["CHECK_REVISION_MISMATCH"]),
            ("duplicate-effect", ["EFFECT_COUNT_MISMATCH", "SUBMISSION_UNKNOWN"]),
            ("cancelled-handoff", ["STALE_COMPLETION", "TURN_END_MISSING"]),
        ]
        fixtures = sorted(CASES.glob("*.json"))
        self.assertEqual(len(fixtures), len(expected))
        for path, (case_id, reasons) in zip(fixtures, expected):
            with self.subTest(file=path.name):
                result = cli("verify", path, "--json")
                self.assertEqual(result.returncode, 1 if reasons else 0, result.stderr)
                data = json.loads(result.stdout)
                self.assertEqual(data["case_id"], case_id)
                self.assertEqual(data["schema_version"], 1)
                self.assertEqual(data["origin"], "synthetic")
                self.assertEqual(data["naive"], "PASS")
                self.assertEqual(data["evidence"], "FAIL" if reasons else "PASS")
                self.assertEqual(data["reasons"], reasons)

    def test_demo_is_reproducible_and_labels_cases(self):
        first = cli("demo")
        second = cli("demo")
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertEqual(second.returncode, 0, second.stderr)
        self.assertEqual(first.stdout, second.stdout)
        self.assertIn("synthetic", first.stdout.lower())
        for path in CASES.glob("*.json"):
            self.assertIn(path.name, first.stdout)
            self.assertIn(json.loads(path.read_text(encoding="utf-8"))["case_id"], first.stdout)

    def test_jsonl_verdict_is_identical_to_json(self):
        trace = clean()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "clean.jsonl"
            path.write_text(jsonl(trace), encoding="utf-8")
            a = cli("verify", path, "--json")
            b = cli("verify", CLEAN, "--json")
        self.assertEqual(a.returncode, 0, a.stderr)
        self.assertEqual(b.returncode, 0, b.stderr)
        self.assertEqual(a.stdout, b.stdout)

    def test_malformed_cli_input_has_machine_readable_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "broken.json"
            path.write_text("{", encoding="utf-8")
            result = cli("verify", path, "--json")
        self.assertEqual(result.returncode, 2, result.stderr)
        self.assertEqual(json.loads(result.stdout)["error"], "INVALID_JSON")

    def test_pair_report_identifies_artifact_digest_and_missing_check_receipt(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "pair.html"
            result = cli("report", CLEAN, STALE, "-o", output)
            self.assertEqual(result.returncode, 0, result.stderr)
            parser = ReportText()
            parser.feed(output.read_text(encoding="utf-8"))
            parser.close()
        visible = " ".join("".join(parser.text).split())
        trace = load_trace(CLEAN)
        target = trace["target"]
        self.assertIn(CLEAN.name, visible)
        self.assertIn(STALE.name, visible)
        self.assertIn(event(trace, "artifact")["sha256"], visible)
        self.assertIn("CHECK_REVISION_MISMATCH", visible)
        self.assertRegex(visible, rf"(?i)rerun[^.]*{target['check']}[^.]*{target['revision']}")

    def test_failed_report_preserves_existing_output_and_input(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "input.json"
            original = CLEAN.read_bytes()
            source.write_bytes(original)
            conflict = cli("report", source, "-o", source)
            self.assertEqual(conflict.returncode, 2, conflict.stderr)
            self.assertEqual(source.read_bytes(), original)
            report = Path(directory) / "old.html"
            report.write_text("previous content", encoding="utf-8")
            missing = Path(directory) / "missing.json"
            partial = cli("report", source, missing, "-o", report)
            self.assertEqual(partial.returncode, 2, partial.stderr)
            self.assertEqual(report.read_text(encoding="utf-8"), "previous content")

    def test_report_displays_external_labels_as_text(self):
        trace = clean()
        label = '<lab-label title="R&D">中文</lab-label>'
        trace["case_id"] = label
        # This string names a display item; there is no such local artifact.
        opaque = "never-created/example.note"
        trace["target"]["artifact"] = opaque
        event(trace, "artifact")["name"] = opaque
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "text.json"
            path.write_text(json.dumps(trace), encoding="utf-8")
            report = Path(directory) / "replay.html"
            verify = cli("verify", path, "--json")
            rendered = cli("report", path, "-o", report)
            self.assertEqual(verify.returncode, 0, verify.stderr)
            self.assertEqual(rendered.returncode, 0, rendered.stderr)
            parser = ReportText()
            parser.feed(report.read_text(encoding="utf-8"))
            parser.close()
            visible = "".join(parser.text)
        self.assertIn(label, visible)
        self.assertIn(opaque, visible)
        self.assertIn(trace["target"]["revision"], visible)
        self.assertNotIn("lab-label", parser.tags)
        self.assertNotIn("script", parser.tags)


if __name__ == "__main__":
    unittest.main()
