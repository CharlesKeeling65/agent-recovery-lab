# Trace and verdict format v1

A trace describes one repository, one target contract and an ordered stream of records. Each attempt belongs to a logical task. Switching attempts preserves that task's operation history. File order represents the order that records reached the verifier. A revision is a full Git object ID supplied by the producer. The clean example uses a repeated hexadecimal digit so its invented revision is recognizable.

## Encodings and bounds

A `.json` file holds one object. A `.jsonl` file starts with the same object minus `events`, followed by one event object per line in file order. Use UTF-8, no BOM. LF and CRLF are supported. An optional final newline is allowed. Blank lines, duplicate keys, unknown fields and unknown enum values are errors. Empty event lists are valid and cannot pass.

The reader accepts regular files up to 262,144 bytes and up to 512 events. JSON nesting is capped at eight containers before decoding. Text labels are 1–128 printable Unicode characters as defined by Python's `str.isprintable()`. Revisions are 40 or 64 lowercase hexadecimal characters. Counts are JSON integers from 0 to 1,000,000,000 inclusive. Boolean fields require JSON `true` or `false`. The report accepts up to 32 input traces.

| Header field | Meaning |
| --- | --- |
| `schema_version` | Integer `1`. |
| `case_id` | Producer's case label. Paired traces can share it. The demo and HTML report also display input filenames. |
| `origin` | Producer-declared `synthetic`, `local-git` or `adapter`. |
| `target` | Required keys are `task`, `attempt`, `revision`, `artifact`, `check`, `effect` and `expected_count`. The last two specify a named ledger and its expected task-wide total. |
| `events` | JSON array. Omit this field from the JSONL header. |

All events require `type`, `task`, `attempt`, `revision` and `source`. Use an observer's checked-out or measured revision for a verification observation. Copying a *desired* revision onto an observation destroys the distinction the experiment measures.

| Type | Independent source | Additional fields | Meaning |
| --- | --- | --- | --- |
| `attempt_started` | `coordinator` | none | Start the identified attempt for its task. |
| `cancelled` | `coordinator` | none | Cancel that task/attempt pair. |
| `turn_ended` | `transport` | none | The identified turn ended at the recorded revision. |
| `submission` | `transport` | `operation`, `state` | Task-scoped operation label and last known outcome, `unknown` or `confirmed`. Each separately issued write has a distinct label. A later observation for the same write reuses its original label. |
| `artifact` | `observer` | `name`, `present`; optional `sha256` when present | Independent inspection of a named artifact. The name is an opaque label. A digest is 64 lowercase hexadecimal characters for the reported bytes. |
| `check` | `observer` | `name`, `passed` | Result of a named check at its measured revision. |
| `effect_count` | `observer` | `name`, `count` | The measuring attempt reports the cumulative count for this named effect across the whole task and all its attempts. |

Any type can instead carry `source: "agent"` to represent self-report. Neither policy counts such a record. An adapter must preserve the source distinction. An agent's claim that tests passed still has source `agent`, even if a coordinator forwards the claim.

## Replay rules

1. Naive returns PASS for any transport `turn_ended` in the file. It ignores logical task, attempt and revision.
2. Evidence requires exactly one coordinator start for the target attempt, and the latest start of its task must name that attempt. Cancellation blocks its result. The last transport end for that attempt must follow its start and reference the target revision.
3. For each operation in the target task, consider its most recent submission state regardless of attempt. An unknown blocks acceptance until the original operation's outcome is resolved. Confirmation for a different operation leaves the first unknown intact. A task can have zero submissions.
4. For an eligible turn, require three independent observations after its end, matching task, attempt, revision and the named contract item. The latest observation in each matching group wins. A check on a different revision cannot replace an observation on the requested revision. The effect count must additionally follow the task's last submission observation, across **all** attempts. Even an expected count of zero needs an observed zero. Because this ledger counts occurrences cumulatively, any independent snapshot for the same task and effect name that already exceeded the expected total blocks PASS. This holds across attempts and revisions, including snapshots delivered late. Later lower counts cannot retract an occurrence.
5. A missing or ineligible target turn stops artifact/check/count evaluation. A cancelled foreign attempt's late end may explain a missing target end. Once the target has its own valid evidence, foreign completions have no effect.

An end at a new revision is allowed after an attempt starts at a different one. Cancel and start identity is the task/attempt pair. Treat attempt IDs within a task as unique. The format models a single observed completion boundary per target, using the last end as the boundary if several are recorded.

## Machine output

`verify TRACE --json` writes one object to stdout. A well-formed trace returns the version, case ID, declared origin, two verdicts and unique reason codes sorted alphabetically. Exit 0 means evidence PASS. Exit 1 means evidence FAIL. For example, the built-in stale-revision trace produces this data:

```json
{"case_id":"note-revision-pair","evidence":"FAIL","naive":"PASS","origin":"synthetic","reasons":["CHECK_REVISION_MISMATCH"],"schema_version":1}
```

Input errors exit 2 and return `{"error":"<code>","message":"<detail>"}` in JSON mode. Branch on the code. The human-readable message may change. Invalid CLI usage also exits 2 and prints usage on stderr. `demo` exits 0 when it successfully displays the experiment, including intended failures. `report` exits 0 when it writes the document.

| Verdict codes | Interpretation |
| --- | --- |
| `ATTEMPT_NOT_STARTED`, `AMBIGUOUS_ATTEMPT_START` | Missing or repeated target start. |
| `ATTEMPT_SUPERSEDED`, `ATTEMPT_CANCELLED` | A newer attempt owns the task or the target was cancelled. |
| `TURN_END_MISSING`, `TURN_REVISION_MISMATCH` | No usable end after start, or last end has the wrong revision. |
| `STALE_COMPLETION` | The target end is missing and a foreign attempt ended after its cancellation. |
| `SUBMISSION_UNKNOWN` | At least one target-task operation is still unresolved. |
| `ARTIFACT_MISSING`, `ARTIFACT_ABSENT`, `ARTIFACT_REVISION_MISMATCH` | No eligible named observation, an explicit observation of absence, or only wrong-revision observations. |
| `CHECK_MISSING`, `CHECK_FAILED`, `CHECK_REVISION_MISMATCH` | No eligible named check, an explicit failure, or only wrong-revision observations. |
| `EFFECT_COUNT_MISSING`, `EFFECT_COUNT_MISMATCH`, `EFFECT_REVISION_MISMATCH` | No eligible ledger snapshot, an unexpected current count or a task-wide excess, or only wrong-revision counts. |

Input error codes are `INPUT_IO`, `INPUT_LIMIT`, `INVALID_JSON`, `INVALID_SCHEMA` and `UNSUPPORTED_VERSION`. Report output errors also include `OUTPUT_IO` and `OUTPUT_CONFLICT`.

## Trust boundary

The optional artifact digest lets a reader compare two recorded observations. The producer measures it. Replay checks its syntax and displays it without opening a file or using it to authorize a stale test result. A matching digest for one artifact says nothing about other files, dependencies or whether a named check ran on the required revision.

The verifier reads only the trace selected by the caller. It never executes a command, opens a referenced path, looks up a Git revision, or contacts a system named in a record. Origin, source, order, identity and observations are declarations. The lab can detect contradictions and omissions relative to a contract. Fabricated or incomplete telemetry can still yield PASS. A passing check says only what that particular check measured. The format offers no authentication, causal clock, repository identity across multiple repos, or guarantee of code correctness.
