# Agent Recovery Lab requirements

A maintainer investigating a coding-agent handoff needs to answer “what evidence supported done?” on a small example they can rerun and modify. A finished turn, a green check on another commit, and a confirmed observation about this task carry different information. Put those differences on screen.

| ID | Requirement | Evidence for acceptance |
| --- | --- | --- |
| R1 | Start locally from a checkout on Python 3.11+ with the standard library, without model access, login, dependency installation or a service. | Run `python -m agent_recovery_lab demo` offline. |
| R2 | Compare a deliberately naive global turn-ended detector with a policy that binds independent observations to the requested task, attempt and revision. | Each packaged trace has two verdicts. Only the clean trace satisfies both policies. |
| R3 | Ship fixed, clearly marked synthetic examples of clean completion, missing artifact, stale check revision, duplicate harmless effects following an uncertain submission, and a late completion after cancellation and handoff. | Repeated runs produce identical output. Every negative case has an explanatory reason code. |
| R4 | Accept bounded UTF-8 JSON and JSONL v1 traces from adapters. Distinguish task, attempt, revision, transport, cancellation, check, artifact and cumulative effect count. Reject malformed or unsupported input. | Both encodings agree. Invalid inputs fail closed within documented limits. |
| R5 | Expose one CI-friendly verification command and a stable JSON result, reason vocabulary and exit contract. | Exercise success, insufficient/contradictory evidence and invalid input through the command line. |
| R6 | Render a readable static HTML comparison and ordered timeline for packaged and custom traces; include a shareable prebuilt example. | Open the output as a local file with scripting disabled. External strings stay text. |
| R7 | Keep the reader passive. It only opens caller-selected trace files. Treat strings inside as data. Keep agent self-reports distinct from observations. | No recorded command execution, referenced-path access, network calls, transcript collection or external side effects. |
| R8 | Validate the revision binding on a real change in a disposable local Git repository. | A test creates two different commits, reads their content and runs the public verifier on records derived from actual observations. No agent is involved. |
| R9 | Provide English and Chinese entry points, adapter guidance, tests, CI configuration, contribution instructions, scope limits and a portable release. | Verify the documented commands in a clean checkout and deliver source plus commit history. |

Public fixtures, examples and Git history must contain only distributable material. Real transcripts, credentials, personal paths and personal author emails have no place in the release. Introducing third-party runtime dependencies, automatic retries, protocol adapters or production enforcement exceeds the scope of v1.
