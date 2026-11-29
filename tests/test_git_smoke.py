"""Replay observations of real local commits inside a synthetic task lifecycle."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class GitSmokeTest(unittest.TestCase):
    def test_real_revision_binding_through_cli(self):
        with tempfile.TemporaryDirectory() as temp:
            repo = Path(temp) / "repo"
            repo.mkdir()
            git_env = {
                key: value for key, value in os.environ.items()
                if not key.startswith("GIT_")
            }
            git_env.update(
                GIT_CONFIG_NOSYSTEM="1",
                GIT_CONFIG_GLOBAL=os.devnull,
                GIT_AUTHOR_DATE="2000-01-01T00:00:00Z",
                GIT_COMMITTER_DATE="2000-01-01T00:00:00Z",
                LC_ALL="C",
            )

            def git(*args):
                return subprocess.run(
                    ["git", *args], cwd=repo, env=git_env, capture_output=True,
                    check=True, timeout=15,
                ).stdout

            git("init", "--quiet", "--template=", "--initial-branch=main")
            git("config", "user.name", "Lab smoke")
            git("config", "user.email", "")
            note = repo / "note.txt"
            note.write_bytes(b"Release one\n")
            git("add", "--", "note.txt")
            git("commit", "--quiet", "--no-gpg-sign", "-m", "Create release note")
            old = git("rev-parse", "HEAD").decode("ascii").strip()

            note.write_bytes(b"Release two\n")
            (repo / "receipts.txt").write_bytes(b"publish-note\n")
            git("add", "--", "note.txt", "receipts.txt")
            git("commit", "--quiet", "--no-gpg-sign", "-m", "Revise note and add receipt")
            current = git("rev-parse", "HEAD").decode("ascii").strip()

            self.assertNotEqual(old, current)
            self.assertEqual(git("show", f"{old}:note.txt"), b"Release one\n")
            self.assertEqual(git("show", f"{current}:note.txt"), b"Release two\n")
            artifact_present = git(
                "ls-tree", "--name-only", current, "--", "note.txt"
            ).splitlines() == [b"note.txt"]
            receipt_count = git("show", f"{current}:receipts.txt").splitlines().count(
                b"publish-note"
            )
            self.assertTrue(artifact_present)
            self.assertEqual(receipt_count, 1)

            # Only the lifecycle and the task/attempt labels are simulated.
            scope = {"task": "edit-note", "attempt": "attempt-one", "revision": current}
            target = dict(
                scope, artifact="note.txt", check="note-format",
                effect="publish-note", expected_count=1,
            )
            trace_path = Path(temp) / "git-trace.json"
            for checked_revision, expected_exit in ((current, 0), (old, 1)):
                with self.subTest(checked_revision=checked_revision):
                    contents = git("show", f"{checked_revision}:note.txt")
                    check_passed = contents.startswith(b"Release ") and contents.endswith(b"\n")
                    self.assertTrue(check_passed)
                    events = [
                        dict(scope, type="attempt_started", source="coordinator"),
                        dict(scope, type="turn_ended", source="transport"),
                        dict(scope, type="artifact", source="observer",
                             name="note.txt", present=artifact_present),
                        dict(scope, type="check", source="observer", name="note-format",
                             passed=check_passed, revision=checked_revision),
                        dict(scope, type="effect_count", source="observer",
                             name="publish-note", count=receipt_count),
                    ]
                    trace_path.write_text(json.dumps({
                        "schema_version": 1, "case_id": "git-smoke", "origin": "local-git",
                        "target": target, "events": events,
                    }), encoding="utf-8")
                    result = subprocess.run(
                        [sys.executable, "-m", "agent_recovery_lab", "verify",
                         str(trace_path), "--json"],
                        cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=15,
                    )
                    self.assertEqual(result.returncode, expected_exit, result.stderr + result.stdout)
                    verdict = json.loads(result.stdout)
                    self.assertEqual(verdict["naive"], "PASS")
                    self.assertEqual(verdict["evidence"], "PASS" if expected_exit == 0 else "FAIL")
                    self.assertEqual(
                        verdict["reasons"], [] if expected_exit == 0 else ["CHECK_REVISION_MISMATCH"]
                    )
