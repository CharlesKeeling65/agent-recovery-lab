"""Only the check receipt's revision changes between the two replay inputs."""

import hashlib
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
            (repo / "note.txt").write_bytes(b"Release note\n")
            ledger = repo / "receipts.txt"
            ledger.write_bytes(b"")
            git("add", "--", "note.txt", "receipts.txt")
            git("commit", "--quiet", "--no-gpg-sign", "-m", "Create note and empty ledger")
            old = git("rev-parse", "HEAD").decode("ascii").strip()

            ledger.write_bytes(b"publish-note\n")
            git("add", "--", "receipts.txt")
            git("commit", "--quiet", "--no-gpg-sign", "-m", "Record one local receipt")
            current = git("rev-parse", "HEAD").decode("ascii").strip()

            self.assertNotEqual(old, current)
            self.assertEqual(git("diff", "--name-only", old, current), b"receipts.txt\n")
            old_bytes = git("show", f"{old}:note.txt")
            current_bytes = git("show", f"{current}:note.txt")
            self.assertEqual(old_bytes, b"Release note\n")
            self.assertEqual(current_bytes, old_bytes)
            digest = hashlib.sha256(current_bytes).hexdigest()
            self.assertEqual(digest, hashlib.sha256(old_bytes).hexdigest())
            artifact_present = git(
                "ls-tree", "--name-only", current, "--", "note.txt"
            ).splitlines() == [b"note.txt"]
            self.assertEqual(git("show", f"{old}:receipts.txt"), b"")
            receipt_count = git("show", f"{current}:receipts.txt").splitlines().count(
                b"publish-note"
            )
            self.assertTrue(artifact_present)
            self.assertEqual(receipt_count, 1)

            # The revisions, bytes, format checks and receipt count come from Git.
            # The task, source roles, agent claim and transport lifecycle are simulated.
            scope = {"task": "record-note", "attempt": "attempt-one", "revision": current}
            target = dict(
                scope, artifact="note.txt", check="note-format",
                effect="publish-note", expected_count=1,
            )
            def check_receipt(revision):
                contents = git("show", f"{revision}:note.txt")
                passed = contents.startswith(b"Release ") and contents.endswith(b"\n")
                return dict(scope, type="check", source="observer",
                            name="note-format", passed=passed, revision=revision)

            current_check = check_receipt(current)
            old_check = check_receipt(old)
            self.assertTrue(current_check["passed"])
            self.assertEqual({**old_check, "revision": current}, current_check)
            lifecycle_and_artifact = [
                dict(scope, type="attempt_started", source="coordinator"),
                dict(scope, type="turn_ended", source="agent"),
                dict(scope, type="turn_ended", source="transport"),
                dict(scope, type="artifact", source="observer",
                     name="note.txt", present=artifact_present, sha256=digest),
            ]
            count = dict(scope, type="effect_count", source="observer",
                         name="publish-note", count=receipt_count)
            trace_path = Path(temp) / "git-trace.json"
            for check, expected_exit in ((current_check, 0), (old_check, 1)):
                with self.subTest(checked_revision=check["revision"]):
                    trace = {
                        "schema_version": 1, "case_id": "git-smoke", "origin": "local-git",
                        "target": target, "events": [*lifecycle_and_artifact, check, count],
                    }
                    trace_path.write_text(json.dumps(trace), encoding="utf-8")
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
