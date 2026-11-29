# Agent Recovery Lab

*Your agent says done. Replay what actually happened.*

[中文说明](README.zh-CN.md) · [Static replay to open locally](examples/replay.html) · [Trace format v1](docs/TRACE.md)

A coding agent finishes a turn. The expected file is absent, a green check belongs to yesterday's commit, or a cancelled attempt has just answered for another task. This offline lab puts the same ordered events through two completion rules so you can see exactly where they disagree.

## Run the experiment

Unzip the source or clone the Git bundle. From the directory containing this README, run with Python 3.11 or newer:

```sh
python -m agent_recovery_lab demo
```

The checkout is ready to run. No installation, model, API key, account, service or network connection is required. All five demo traces are **synthetic**.

| Case | Naive | Evidence | What the trace records |
| --- | --- | --- | --- |
| clean | PASS | PASS | The required file, passing check and one receipt were independently observed at the target revision. |
| missing-artifact | PASS | FAIL | The agent claims the file exists. A subsequent inspection finds it absent. |
| stale-revision | PASS | FAIL | The check passed against a different commit. |
| duplicate-effect | PASS | FAIL | A retry produces a second harmless receipt. The first submission still has unknown status. |
| cancelled-handoff | PASS | FAIL | The end event belongs to the cancelled attempt. The new task is still waiting. |

The naive rule accepts any transport turn end. The evidence rule requires a valid end for the target task, attempt and revision, resolved submissions, and matching independent post-turn observations. A missing receipt count stays unknown even when the expected count is zero.

**A one-field experiment.** Compare `01-clean.json` and `03-stale-revision.json`. Both files use case ID `note-revision-pair`, the same current revision, the same agent claim and transport state, the same SHA-256 for the bytes `Release note\n` (one final LF), and the same grading contract. The *only* difference in the JSON is the revision on the observer's passing `note-format` check. The stale case exits 1. Its HTML timeline names the check and the target revision for a fresh independent run. The packaged hashes and events are declarations. The Git smoke test repeats the comparison with bytes read from two real commits.

## Verify one trace, or share a timeline

```sh
python -m agent_recovery_lab verify agent_recovery_lab/cases/01-clean.json --json
python -m agent_recovery_lab verify agent_recovery_lab/cases/03-stale-revision.json --json
python -m agent_recovery_lab report -o replay.html
```

The first command exits **0**. The second exits **1** with `CHECK_REVISION_MISMATCH`. Malformed or unreadable input exits **2**. The last command exits 0 after writing the five-case report, including its failing cases. Open `replay.html` in a browser. Its tables, full revision IDs and event timeline work offline with JavaScript disabled. You can also open the checked-in [example](examples/replay.html) directly after unpacking the source.

## Try a one-field edit

1. Copy [examples/minimal.jsonl](examples/minimal.jsonl) to `my-case.jsonl`. This synthetic trace has one header and five event records. It observes zero receipts.
2. Run `python -m agent_recovery_lab verify my-case.jsonl --json`. Both verdicts are PASS.
3. In the `"type":"check"` event, change `"source":"observer"` to `"source":"agent"`. The check still says it passed. Verify again. Evidence now fails with `CHECK_MISSING` because the only remaining result is self-reported.
4. Compare the two local files with `python -m agent_recovery_lab report examples/minimal.jsonl my-case.jsonl -o comparison.html`. The cases appear in argument order.

## Map an adapter

Pick a fixed case and retain its target contract. Give your version the same case ID and set its origin to `adapter`. Map the adapter's coordinator start, turn-end notification, and independent observations to v1 events in delivery order. For a test result, copy the revision measured by the test runner. For a check reported only in the assistant's reply, use source `agent`. Preserve unknown outcomes and leave unavailable observations missing. Use only deliberately prepared, shareable event labels.

A result for the built-in contract might map to this single event:

```json
{"type":"check","task":"write-note","attempt":"first","revision":"bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb","source":"observer","name":"note-format","passed":true}
```

You can put the fixed case and your adapter's replay next to one another. The origin column identifies each producer.

```sh
python -m agent_recovery_lab report agent_recovery_lab/cases/03-stale-revision.json adapter.jsonl -o adapter-comparison.html
```

Adapters supply files. Verification never executes recorded commands, reads referenced artifact paths, collects transcripts or connects to a system named in an event. The bytes, event count, string lengths and supported fields are bounded. [Encoding, binding rules and stable reason codes](docs/TRACE.md)

## What PASS tells you

PASS means the supplied records satisfy the supplied target contract under the source labels and order the producer declared. Replay cannot authenticate events, establish that telemetry is complete, or prove that code is correct. Duplicate effects here are synthetic receipt counts. The only real-system exercise is a local Git smoke test. It creates two commits with different content, measures a check against each, inspects an artifact and counts a local receipt. The task lifecycle in that test is simulated. No Claude, Codex or DSH adapter has been validated.

## Development

```sh
python -m unittest discover -s tests -v
```

The full suite requires a local Git executable. The command-line demo, verifier and report use only Python. To restore the full history from the delivery bundle, run `git clone agent-recovery-lab.bundle agent-recovery-lab`.

[Requirements](docs/REQUIREMENTS.md) · [PRD, prior art and proposed pilot](docs/PRD.md) · [Acceptance results](docs/ACCEPTANCE.md) · [Contributing](CONTRIBUTING.md) · [MIT license](LICENSE)
