"""Replay the v1 policies on records already validated by the trace reader."""


def _is_target(event: dict, target: dict) -> bool:
    return event["task"] == target["task"] and event["attempt"] == target["attempt"]


def _has_late_foreign_end(events: list[dict], target: dict) -> bool:
    cancelled = set()
    for event in events:
        if _is_target(event, target):
            continue
        pair = (event["task"], event["attempt"])
        if event["type"] == "cancelled":
            cancelled.add(pair)
        elif event["type"] == "turn_ended" and pair in cancelled:
            return True
    return False


def _target_turn(events: list[dict], target: dict, reasons: set[str]) -> int | None:
    starts = []
    ends = []
    current_attempt = None
    for index, event in enumerate(events):
        if event["task"] != target["task"]:
            continue
        if event["type"] == "attempt_started":
            current_attempt = event["attempt"]
        if event["attempt"] != target["attempt"]:
            continue
        if event["type"] == "attempt_started":
            starts.append(index)
        elif event["type"] == "turn_ended":
            ends.append(index)
        elif event["type"] == "cancelled":
            reasons.add("ATTEMPT_CANCELLED")

    if not starts:
        reasons.add("ATTEMPT_NOT_STARTED")
    elif current_attempt != target["attempt"]:
        reasons.add("ATTEMPT_SUPERSEDED")
    if len(starts) > 1:
        reasons.add("AMBIGUOUS_ATTEMPT_START")

    if not ends:
        reasons.add("TURN_END_MISSING")
        if _has_late_foreign_end(events, target):
            reasons.add("STALE_COMPLETION")
    elif starts and ends[-1] < starts[-1]:
        reasons.add("TURN_END_MISSING")
    elif events[ends[-1]]["revision"] != target["revision"]:
        reasons.add("TURN_REVISION_MISMATCH")

    return None if reasons else ends[-1]


def _observation(events: list[dict], target: dict, kind: str, name: str,
                 reasons: set[str]) -> dict | None:
    """Return the latest named observation at this revision within the window."""
    candidates = [
        event for event in events
        if event["type"] == kind and _is_target(event, target) and event["name"] == name
    ]
    for event in reversed(candidates):
        if event["revision"] == target["revision"]:
            return event
    if candidates:
        prefix = "EFFECT" if kind == "effect_count" else kind.upper()
        reasons.add(prefix + "_REVISION_MISMATCH")
    else:
        reasons.add(kind.upper() + "_MISSING")
    return None


def evaluate(trace: dict) -> dict:
    """Compare both completion rules on a validated v1 trace, in file order."""
    target = trace["target"]
    # The reader enforces the source for every event type. Agent claims may
    # have any event type and can never substitute for an independent record.
    events = [event for event in trace["events"] if event["source"] != "agent"]
    reasons = set()
    naive_pass = any(event["type"] == "turn_ended" for event in events)
    turn = _target_turn(events, target, reasons)

    # Submission outcomes and the observed ledger cover the entire task. A
    # retry under a fresh attempt cannot reset either one.
    operations = {}
    last_submission = -1
    for index, event in enumerate(events):
        if event["type"] == "submission" and event["task"] == target["task"]:
            operations[event["operation"]] = event["state"]
            last_submission = index
    if "unknown" in operations.values():
        reasons.add("SUBMISSION_UNKNOWN")

    if turn is not None:
        post_turn = events[turn + 1:]
        artifact = _observation(post_turn, target, "artifact", target["artifact"], reasons)
        if artifact is not None and not artifact["present"]:
            reasons.add("ARTIFACT_ABSENT")
        check = _observation(post_turn, target, "check", target["check"], reasons)
        if check is not None and not check["passed"]:
            reasons.add("CHECK_FAILED")
        ledger_window = events[max(turn, last_submission) + 1:]
        ledger = _observation(ledger_window, target, "effect_count", target["effect"], reasons)
        # The named ledger is cumulative across attempts and revisions. A
        # smaller later reading cannot erase an observed excess.
        excess_seen = any(
            event["type"] == "effect_count" and event["task"] == target["task"]
            and event["name"] == target["effect"] and event["count"] > target["expected_count"]
            for event in events
        )
        if excess_seen or (ledger is not None and ledger["count"] != target["expected_count"]):
            reasons.add("EFFECT_COUNT_MISMATCH")

    return {
        "schema_version": 1,
        "case_id": trace["case_id"],
        "origin": trace["origin"],
        "naive": "PASS" if naive_pass else "FAIL",
        "evidence": "FAIL" if reasons else "PASS",
        "reasons": sorted(reasons),
    }
