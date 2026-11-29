# Agent Recovery Lab · Product requirements

*Your agent says done. Replay what actually happened.*

## Audience and jobs to be done

The primary reader maintains an adapter that resumes coding work after a handoff, cancellation or uncertain write. A second reader teaches or reviews such workflows and wants an inspectable counterexample that fits into a code review.

- When a resumed task appears complete, replay the same ordered records through two policies and identify the observation that changes the verdict.
- When changing an adapter, map a small sample of its output to a documented format and compare it against the fixed cases. A programmer should be able to do this with a text editor.
- When explaining a false completion, share a standalone timeline a colleague can open offline without installing the lab.

## Product decision and boundaries

Ship a deterministic local experiment. Keep the baseline intentionally simple and state its rule in the output. The evidence policy answers whether a declared contract is supported by the supplied observations. A missing observation is a failed verification with a reason, even when the observed world might have met the contract.

Session recording or migration, agent scheduling, ACP conformance, benchmarking model capability, retry orchestration, production gates, signatures, network services and real vendor integrations are outside this release. Git is a development and smoke-test dependency only. Packaged cases contain synthetic events and synthetic revisions. Public samples must contain no private user information.

## Alternatives and existing work

These descriptions come from the projects' own documentation. No comparative runs or performance rankings are claimed.

| Project | Documented function |
| --- | --- |
| Entire CLI | Records agent sessions in checkpoints tied to Git history. [Entire CLI](https://github.com/entireio/cli/blob/main/README.md) |
| agent-autoloop | Schedules and dispatches background work and resumes agent execution. [agent-autoloop](https://github.com/KKKKhazix/agent-autoloop/blob/main/README.en.md) |
| ACP TCK | Exercises a live implementation to test protocol conformance, including cancellation and transport behavior. [ACP TCK](https://github.com/agentclientprotocol/acp-tck/blob/main/README.md) |
| TraceTrial-Bench | Evaluates task and harness behavior across a broad trace-based benchmark. Live evaluation involves more setup, including Docker and configured models. [TraceTrial-Bench](https://github.com/TraceLite-AI/TraceTrial-Bench/blob/main/README.md) |
| Agent Replay | Provides a replay UI and a deterministic false-completion experiment. Its scripted evaluation compares accepting an agent's completion claim with requiring verification, and grades outcomes independently. [Agent Replay results](https://github.com/Lyz1116-FOUND/agent-replay/blob/0d03dcb1fa3417063c32a18061e9b11b133f2ffa/README.md#L123-L132) |
| Agent Assurance Harness | Tests stale evidence and fresh evidence from the wrong source. Its source-authority check covers provenance as a separate acceptance condition. [Assurance controls](https://github.com/julie-elkins/agent-assurance-harness/blob/48866d558500314f4ab91453f22f82d4c3827d4b/README.md#L713-L721) |
| AgentRigor | Exercises a committed side effect followed by a failed response and a stale verification read. The stale value in this recovery scenario is application state. [Recovery campaign](https://github.com/yilun123456/AgentRigor/blob/cc2eb69432e763d8f62d782c16920f47751bdfbd/README.md#L123-L136) |
| AgentBarrier | Already tests ambiguous outcomes, replay and side effects after cancellation, and provides policy enforcement. [AgentBarrier](https://github.com/binaydhakal/agentbarrier) |
| Codex Proofline | Connects completion criteria to supporting evidence and exposes a release check. [Codex Proofline](https://github.com/codex-improvement-lab/codex-proofline/blob/main/README.md) |
| skillgate | Evaluates end conditions outside the agent and supports gating commit or publish. [skillgate](https://github.com/renezander030/skillgate) |

This lab packages five editable handoff traces and a small adapter format. The revision pair holds the agent's declared outcome, artifact digest and target contract fixed, then changes which revision supplied one passing check. Replay UIs, deterministic false-completion comparisons, stale evidence and ambiguous retry scenarios all have prior art.

## MVP contract

1. A trace declares one target contract for one repository. It names the task, attempt, expected revision, one artifact, one check, one harmless effect and its expected task-wide total. Event order is file order. Event provenance is explicit.
2. The naive policy accepts any transport-observed turn end in the trace. The evidence policy requires the target attempt to have started, still be current for its task, have ended at the target revision and have escaped cancellation. It requires matching independent post-turn observations for the named artifact, passing check and cumulative effect count. An unresolved submission in the target task blocks acceptance. The detailed v1 reference defines ordering and reason codes.
3. Provide both JSON and JSONL. Reject oversized input, unsupported versions, unexpected fields and ambiguous records. The verifier may read the explicitly supplied trace. It never follows strings in that trace.
4. `demo` presents both verdicts and reasons. `verify TRACE --json` returns 0 for supported completion, 1 for a well-formed trace with inadequate evidence and 2 for input errors. `report` writes a standalone HTML comparison. Contracts and reason codes are versioned.
5. Publish two README entry points, a smallest working adapter example, a reproducible static report, source-level tests and a CI recipe. Keep the runtime dependency list empty.

## Acceptance cases

| Trace | Naive | Evidence | Decisive observation |
| --- | --- | --- | --- |
| Clean pass | PASS | PASS | Post-turn artifact, check and effect count all match. |
| Missing artifact | PASS | FAIL | The agent reports success, but an independent inspection finds the required output absent. |
| Stale revision | PASS | FAIL | The passing check belongs to another commit. |
| Unknown submission and retry | PASS | FAIL | The task-wide harmless receipt count is two where one was expected; the first submission has unknown outcome. |
| Cancelled handoff | PASS | FAIL | An old attempt emits a late turn end after a new task starts. The new attempt has no matching completion. |

Run the actual CLI for these cases, both encodings, invalid data, repeated output and the static report. Exercise a real temporary Git history with an independently observed change. Test hostile-looking text as inert display data. Validate the deliverables from a clean checkout.

## Risks and mitigations

- A producer can label invented evidence as independent. Show the source and scope of observations and explain that truth, authenticity, full event capture and code correctness cannot be established by replay.
- A green demo may suggest a real vendor adapter. Label mock data prominently in terminal and HTML; identify precisely which parts of the Git smoke test use real Git.
- Counts can hide different operations or missing events. Define the ledger as one named cumulative task-wide count, measured after relevant submissions. More expressive reconciliation requires a future format.
- A growing format could become an integration platform. Require a reproducible example that fails under the current model before adding a field or a policy.

## User validation and stopping conditions

Proposed pilot, yet to be run: invite three adapter maintainers. Give each a fresh checkout. Ask them to run the demo, explain the stale-revision row, modify the clean case to make verification fail, and map one synthetic adapter observation without help. Record time, first point of confusion, and their interpretation of PASS. Do not request private transcripts.

Accept the pilot if at least two of three complete the tasks within 15 minutes and all three recognize the trust assumption after reading the output. If two mistake PASS for proof of real execution, revise the presentation before expanding the corpus. If fewer than two can map a sample after one documentation revision, pause adapter-format expansion and revisit the audience. Stop MVP implementation once R1–R9 have local acceptance evidence. A larger benchmark or real-system integration needs a separate product decision.
