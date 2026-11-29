"""Render a portable HTML comparison of the two replay policies."""

from html import escape

from .policy import evaluate


_REASON_TEXT = {
    "ATTEMPT_NOT_STARTED": "The coordinator recorded no start for attempt “{attempt}” of task “{task}”.",
    "ATTEMPT_SUPERSEDED": "A later attempt became current for task “{task}”.",
    "ATTEMPT_CANCELLED": "The coordinator cancelled attempt “{attempt}” of task “{task}”.",
    "AMBIGUOUS_ATTEMPT_START": "The coordinator reused attempt “{attempt}” in multiple start records.",
    "TURN_END_MISSING": "The trace has no transport turn end after the start of the target attempt.",
    "TURN_REVISION_MISMATCH": "The last turn end for the target attempt records a different revision.",
    "STALE_COMPLETION": "Another attempt emitted a turn end after its cancellation. The naive policy counts that event.",
    "SUBMISSION_UNKNOWN": "At least one operation for this task still has an unknown transport outcome.",
    "ARTIFACT_MISSING": "The trace lacks a post-turn observation of “{artifact}” for the target attempt.",
    "ARTIFACT_REVISION_MISMATCH": "The observer checked “{artifact}” only at other revisions after this turn.",
    "ARTIFACT_ABSENT": "The observer checked “{artifact}” at the target revision and recorded it as absent.",
    "CHECK_MISSING": "The trace lacks a post-turn result for check “{check}” on the target attempt.",
    "CHECK_REVISION_MISMATCH": (
        "The recorded post-turn results for “{check}” belong to other revisions. "
        "Rerun “{check}” on the target revision {revision} and record a fresh independent check receipt "
        "for this task and attempt."
    ),
    "CHECK_FAILED": "The latest result for “{check}” at the target revision reports a failure.",
    "EFFECT_COUNT_MISSING": "The trace lacks a count of “{effect}” for this attempt after its turn end and all task submissions.",
    "EFFECT_REVISION_MISMATCH": "The available final counts for “{effect}” belong to other revisions.",
    "EFFECT_COUNT_MISMATCH": "The observed cumulative count differs from the required task-wide total.",
}


_STYLE = """
:root {
  color-scheme: light;
  --ink: #162e35; --muted: #435c62; --line: #cbd5d3;
  --ocean: #105d60; --pale: #e6eeee; --paper: #fffefb;
}
* { box-sizing: border-box; }
body { margin: 0; background: #f3f5ef; color: var(--ink);
  font: 1rem/1.5 "Source Sans 3", system-ui, sans-serif; }
main, .mast { max-width: 73rem; margin: auto; padding: 0 clamp(1rem,4vw,3rem); }
header { padding: 2.8rem 0 2.5rem; color: #fff; background: #183b40; }
h1, h2, h3, p, dl { margin: 0; }
h1, h2 { line-height: 1.18; letter-spacing: -.025em; }
h1 { font: 600 clamp(2.1rem,5vw,3.6rem)/1.12 "STIX Two Text", Georgia, serif; }
h2 { font-size: clamp(1.45rem,3vw,2rem); overflow-wrap: anywhere; }
h3 { font-size: 1.05rem; margin: 1.4rem 0 .45rem; }
header p { margin-top: .8rem; color: #d4e9e6; font-size: 1.1rem; }
main { padding-bottom: 2.5rem; }
section, article { margin-top: 2rem; scroll-margin-top: 1rem; }
a { color: var(--ocean); text-underline-offset: .18em; }
a:focus-visible { outline: 3px solid #c25716; outline-offset: 3px; }
p + p { margin-top: .55rem; }
.intro { margin: .6rem 0 1rem; }
.rules, .contract { display: grid; gap: 1px; background: var(--line);
  border: 1px solid var(--line); margin-top: .8rem; }
.rules { grid-template-columns: repeat(2,minmax(0,1fr)); }
.rules div, .contract div { padding: .75rem 1rem; background: var(--paper); }
.rules dd, .contract dd { margin: .18rem 0 0; }
dt, th { font-weight: 650; }
.trust { color: var(--muted); font-size: .95rem; margin-top: .8rem; }
.scroll { overflow-x: auto; margin: .6rem 0; }
table { border-collapse: collapse; width: 100%; background: var(--paper); }
th, td { padding: .6rem .7rem; text-align: left; vertical-align: top;
  border-bottom: 1px solid var(--line); overflow-wrap: anywhere; }
thead th { background: var(--pale); font-size: .86rem; }
caption { text-align: left; color: var(--muted); padding-bottom: .4rem; }
code { font: .9em/1.4 ui-monospace, monospace; overflow-wrap: anywhere; }
.verdict, .origin { display: inline-block; border: 1px solid currentColor;
  border-radius: .25rem; padding: .05rem .42rem; font-size: .8rem; font-weight: 700; }
.pass { color: #145144; background: #e2f3e9; }
.fail { color: #83251e; background: #ffebe5; }
.synthetic { color: #694400; background: #fff0c8; }
.external { color: #344574; background: #edf1ff; }
article { background: var(--paper); border: 1px solid var(--line);
  border-top: .28rem solid var(--ocean); padding: clamp(1rem,3vw,1.8rem); }
.case-head { display: flex; flex-wrap: wrap; gap: .5rem 1rem;
  align-items: baseline; justify-content: space-between; }
.case-head a { font-size: .9rem; }
.filename { display: block; font-size: .86rem; font-weight: 400; color: var(--muted);
  letter-spacing: normal; margin-top: .18rem; overflow-wrap: anywhere; }
.result { margin: .8rem 0 .45rem; display: flex; flex-wrap: wrap; gap: .4rem 1.2rem; }
.reasons { overflow-wrap: anywhere; }
.reasons code { margin-right: .45rem; }
.contract { grid-template-columns: repeat(3,minmax(0,1fr)); }
.contract dt, .field { font-size: .84rem; color: var(--muted); }
.wide { grid-column: 1/-1; }
.binding div + div { margin-top: .16rem; }
.timeline { table-layout: fixed; }
.timeline .seq { width: 7%; }
.timeline .event { width: 33%; }
.timeline .source { width: 16%; }
.note { display: block; color: #793915; font-size: .85rem; }
@media (max-width: 42rem) {
  .rules, .contract { grid-template-columns: 1fr; }
  .summary { min-width: 32rem; }
  .timeline { min-width: 35rem; }
  .contract div { padding: .4rem .65rem; }
}
@media print {
  body, header { color: #000; background: white; font-size: 10pt; }
  header { padding: 0; } header p { color: #222; }
  .mast, main { max-width: none; padding: 0; }
  .case-head a { display: none; } article { border: 0; padding: 0; break-before: page; }
  .scroll { overflow: visible; } .timeline, .summary { min-width: 0; }
  thead { display: table-header-group; } tr, .contract div { break-inside: avoid; }
}
"""


def _text(value: object) -> str:
    return escape(str(value), quote=True)


def _verdict(value: str) -> str:
    color = "pass" if value == "PASS" else "fail"
    return f'<span class="verdict {color}">{_text(value)}</span>'


def _origin(value: str) -> str:
    labels = {
        "synthetic": "Synthetic fixture",
        "local-git": "Declared local-git trace",
        "adapter": "Declared adapter trace",
    }
    color = "synthetic" if value == "synthetic" else "external"
    return f'<span class="origin {color}">{_text(labels[value])}</span>'


def _reasons(result: dict) -> str:
    codes = " ".join(f"<code>{_text(code)}</code>" for code in result["reasons"])
    return codes or "All contract conditions satisfied."


def _count_mismatch(trace: dict) -> str:
    target = trace["target"]
    expected = target["expected_count"]
    summary = _REASON_TEXT["EFFECT_COUNT_MISMATCH"]
    for step, event in enumerate(trace["events"], 1):
        if (event["type"] != "effect_count" or event["source"] != "observer"
                or event["task"] != target["task"] or event["name"] != target["effect"]):
            continue
        observed = event["count"]
        if observed > expected:
            return (
                f'At step {step}, the observer recorded a task-wide total of {observed} for '
                f'“{target["effect"]}” on attempt “{event["attempt"]}”. The contract requires '
                f'{expected}. This cumulative excess applies across attempts and revisions.'
            )
        if event["attempt"] == target["attempt"] and event["revision"] == target["revision"]:
            # Without a task-wide excess, the policy emits this reason only for
            # a fresh matching ledger. The last matching observation is that ledger.
            summary = (
                f'At step {step}, the observer recorded a final task-wide total of {observed} '
                f'for “{target["effect"]}” on the target attempt and revision. The contract requires {expected}.'
            )
    return summary


def _explain(trace: dict, result: dict) -> str:
    if not result["reasons"]:
        return "<p>The target turn ended. The observed artifact, passing check and effect count match its contract.</p>"
    target = trace["target"]
    reasons = []
    for code in result["reasons"]:
        sentence = _REASON_TEXT[code].format_map(target)
        if code == "EFFECT_COUNT_MISMATCH":
            sentence = _count_mismatch(trace)
        if code == "ARTIFACT_ABSENT" and any(
            event["type"] == "artifact" and event["source"] == "agent"
            and event["name"] == target["artifact"] and event["present"]
            and all(event[key] == target[key] for key in ("task", "attempt", "revision"))
            for event in trace["events"]
        ):
            sentence += " An agent self-report in this trace marked the same artifact present."
        reasons.append(f'<p class="reasons"><code>{_text(code)}</code> {_text(sentence)}</p>')
    return "".join(reasons)


def _contract(target: dict) -> str:
    fields = (
        ("Logical task", "task"), ("Attempt", "attempt"),
        ("Expected effect count", "expected_count"), ("Required artifact", "artifact"),
        ("Required check", "check"), ("Task-wide effect", "effect"),
        ("Required revision", "revision"),
    )
    cells = []
    for label, key in fields:
        style = ' class="wide"' if key == "revision" else ""
        cells.append(f"<div{style}><dt>{label}</dt><dd><code>{_text(target[key])}</code></dd></div>")
    return '<dl class="contract">' + "".join(cells) + "</dl>"


def _event_row(index: int, event: dict, target: dict) -> str:
    detail = []
    for key in ("operation", "state", "name", "present", "sha256", "passed", "count"):
        if key in event:
            value = event[key]
            if isinstance(value, bool):
                value = "true" if value else "false"
            detail.append(f'<div><span class="field">{key}</span> <code>{_text(value)}</code></div>')

    bindings = []
    for key in ("task", "attempt", "revision"):
        mismatch = ' <span class="note">Differs from target</span>' if event[key] != target[key] else ""
        bindings.append(
            f'<div><span class="field">{key}</span> <code>{_text(event[key])}</code>{mismatch}</div>'
        )
    provenance = "<span class=\"note\">Agent self-report</span>" if event["source"] == "agent" else ""
    return (
        f'<tr><th scope="row">{index}</th>'
        f'<td><strong><code>{_text(event["type"])}</code></strong>{"".join(detail)}</td>'
        f'<td><code>{_text(event["source"])}</code>{provenance}</td>'
        f'<td class="binding">{"".join(bindings)}</td></tr>'
    )


def _case(index: int, trace: dict, result: dict, title_html: str) -> str:
    target = trace["target"]
    rows = "".join(_event_row(n, event, target) for n, event in enumerate(trace["events"], 1))
    if not rows:
        rows = '<tr><td colspan="4">No events recorded.</td></tr>'
    return f"""
<article id="case-{index}" aria-labelledby="title-{index}">
  <div class="case-head"><h2 id="title-{index}">{title_html}</h2>
    <a href="#comparison">Back to comparison</a></div>
  <div class="result">{_origin(trace["origin"])}
    <span>Naive {_verdict(result["naive"])}</span>
    <span>Evidence {_verdict(result["evidence"])}</span></div>
  {_explain(trace, result)}
  <h3>Target contract</h3>{_contract(target)}
  <h3>Event timeline</h3>
  <div class="scroll" tabindex="0" role="region" aria-label="Event timeline">
    <table class="timeline"><caption>{len(trace["events"])} events in file order</caption>
    <thead><tr><th class="seq" scope="col">Step</th><th class="event" scope="col">Event and details</th>
    <th class="source" scope="col">Source</th><th scope="col">Recorded binding</th></tr></thead>
    <tbody>{rows}</tbody></table>
  </div>
</article>"""


def render_report(traces: list[dict], *, filenames: list[str] | None = None) -> str:
    """Render validated traces in input order with optional corresponding basenames."""
    if filenames is not None and len(filenames) != len(traces):
        raise ValueError("Provide exactly one filename per trace.")
    summary = []
    articles = []
    disagreements = 0
    for index, trace in enumerate(traces, 1):
        result = evaluate(trace)
        disagreements += result["naive"] != result["evidence"]
        title_html = _text(trace["case_id"])
        if filenames is not None:
            filename = filenames[index - 1]
            # POSIX filenames can contain bytes that are not valid UTF-8.
            display_name = filename if filename.isprintable() else repr(filename)
            title_html += f' <span class="filename">File <code>{_text(display_name)}</code></span>'
        summary.append(
            f'<tr><th scope="row"><a href="#case-{index}">{title_html}</a></th>'
            f'<td>{_origin(trace["origin"])}</td><td>{_verdict(result["naive"])}</td>'
            f'<td>{_verdict(result["evidence"])}</td><td class="reasons">{_reasons(result)}</td></tr>'
        )
        articles.append(_case(index, trace, result, title_html))
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>Completion replay · Agent Recovery Lab</title><style>{_STYLE}</style></head>
<body><header><div class="mast"><h1>Agent Recovery Lab</h1>
<p>Your agent says done. Replay what actually happened.</p></div></header>
<main><section id="comparison" aria-labelledby="comparison-title">
  <h2 id="comparison-title">Verdict comparison</h2>
  <p class="intro">The policies disagree on <strong>{disagreements} of {len(traces)}</strong> cases.</p>
  <div class="scroll" tabindex="0" role="region" aria-label="Verdict comparison">
    <table class="summary"><thead><tr><th scope="col">Case timeline</th><th scope="col">Declared origin</th>
    <th scope="col">Naive</th><th scope="col">Evidence</th><th scope="col">Evidence result</th></tr></thead>
    <tbody>{"".join(summary)}</tbody></table></div>
  <dl class="rules">
    <div><dt>Naive policy</dt><dd>Accept any transport turn end in the file, including one from another task.</dd></div>
    <div><dt>Evidence policy</dt><dd>Require a valid target turn, resolved submissions and independent
    post-turn observations of the artifact, check and effect count at the required revision.</dd></div>
  </dl>
  <p class="trust">Replay trusts the producer’s source labels and event order. Agent self-reports carry no
  independent evidence. A passing trace supports its declared contract. Event authenticity, completeness
  and code correctness require separate verification.</p>
</section>{"".join(articles)}
</main></body></html>
"""
