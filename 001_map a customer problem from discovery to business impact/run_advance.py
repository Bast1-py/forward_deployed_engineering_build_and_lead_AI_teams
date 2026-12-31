# run lab 1: validate the customer-to-impact and evaluate pilot evidence

from __future__ import annotations
from pathlib import Path
from typing import Any
from dataclasses import dataclass, asdict
import json, html, argparse, os, sys, webbrowser, textwrap


STAGES = ('discover', 'design', 'build', 'run', 'impact')

REQUIRED_SECTIONS = (
    'customer_context', 'decision', 'scope',
    'baseline', 'lifecycle', 'outcomes'
)

STAGES_FIELDS = ('owner', 'deliverable', 'evidence', 'exit_criterion')

OUTCOME_KEYS = ('technical_output', 'customer_outcome', 'business_impact')

WIDTH = 72

DECISIONS = {
    'scale': ('✔', 'green', 'SCALE', 'All targets and guardrails were met.'),
    'repair_and_retest': ('⚠', 'yellow', 'REPAIR & RETEST', 'Fix the issues, then re-run the pilot.'),
    'continue_pilot': ('...', 'blue', 'CONTINUE PILOT', 'Sample too small; continue the pilot.')
}



# stage 1: Model data
@dataclass
class Check:
    name: str
    passed: bool
    detail: str = ""



@dataclass
class Metric:
    label: str
    actual: float
    op: str
    threshold: float
    unit: str = ""

    @property
    def ok(self) -> bool:
        return self.actual <= self.threshold if self.op == "<=" else self.actual >= self.threshold



@dataclass
class Evaluation:
    decision: str
    reasons: list[str]
    metrics: list[Metric]




# stage 2: Loading
def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except FileNotFoundError:
        raise SystemExit(f'File Tidak Ditemukan: {path}')
    except json.JSONDecodeError as exc:
        raise SystemExit(f'JSON Tidak Valid di {path.name} (baris {exc.lineno}): {exc.msg}')

def is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)




# stage 3: validasi
def validate(data: dict[str, Any], scenario: dict[str, Any]) -> list[Check]:
    checks: list[Check] = []

    missing = [s for s in REQUIRED_SECTIONS if s not in data]
    checks.append(Check("Required Sections Present", not missing,
                        f"Missing: {', '.join(missing)}" if missing else ""))
    lifecycle = data.get('lifecycle', {})

    for stage in STAGES:
        details = lifecycle.get(stage, {})
        gaps = [f for f in STAGES_FIELDS if not details.get(f)]
        checks.append(Check(f'Lifecycle · {stage}', not gaps,
                            f"Missing: {', '.join(gaps)}" if gaps else ""))

    baseline = data.get('baseline', {})
    current, target = baseline.get('current_value'), baseline.get('target_value')
    expected = scenario.get('targets', {}).get('average_handling_time_minutes')
    thresholds = ('minimum_pilot_sample_size', 'current_value', 'target_value')
    bad = [k for k in thresholds if not is_number(baseline.get(k))]
    checks.append(Check('Baseline values are numeric', not bad,
                        f"Invalid: {', '.join(bad)}" if bad else ""))

    if is_number(current) and is_number(target) and baseline.get('direction') == 'decrease':
        checks.append(Check('Target is lower than current', target < current,
                            f"{target} ≥ {current}" if target >= current else ""))

    checks.append(Check('Target matches customer evidence', target == expected,
                        f"Expected {expected}, got {target}" if target != expected else ""))

    out_of_scope = " ".join(data.get('scope', {}).get('out_of_scope', [])).lower()
    unsafe = [t for t in ('deny claims', 'payments') if t not in out_of_scope]
    checks.append(Check('Scope blocks autonomous denial & payment', not unsafe,
                        f"Not mentioned: {', '.join(unsafe)}" if unsafe else ""))
    outcomes = data.get('outcomes', {})
    values = [str(outcomes.get(k, "")).strip() for k in OUTCOME_KEYS]
    distinct = all(values) and len({v.lower() for v in values}) == len(values)
    checks.append(Check('Output / Outcome / Impact are Distinct', distinct))
    guardrail = outcomes.get('guardrail', {})
    checks.append(Check('Guardrail has a maximum value', is_number(guardrail.get('maximum_value'))))
    return checks


# stage 4: evaluasi pilot
def evaluate(data: dict[str, Any], pilot: dict[str, Any]) -> Evaluation:
    baseline = data['baseline']
    guardrail = data['outcomes']['guardrail']
    metrics = [
        Metric('Sample size', pilot['sample_size'], ">=", baseline['minimum_pilot_sample_size']),
        Metric('Avg handling time', pilot['average_handling_time_minutes'], "<=", baseline['target_value'], " min"),
        Metric('Incorrect fast-track rate', pilot['incorrect_fast_track_rate'], "<=", guardrail['maximum_value']),
    ]

    sample, handling, guard = metrics

    if not sample.ok:
        return Evaluation('continue_pilot', ['Pilot sample is too small'], metrics)

    reasons = []
    if not handling.ok:
        reasons.append('Handling-time target was not met')
    if not guard.ok:
        reasons.append('Incorrect fast-track guardrail was breached')
    return Evaluation('repair_and_retest' if reasons else 'scale', reasons, metrics)


# stage 5: tampilan terminal
class Style:
    CODES = {
        'green': '32', 'red': '31',
        'yellow': '33', 'blue': '34',
        'dim': '2', 'bold': '1'
    }

    def __init__(self, enabled: bool):
        self.enabled = enabled

    def __call__(self, text: str, *styles: str) -> str:
        if not self.enabled or not styles:
            return text
        codes = ";".join(self.CODES[s] for s in styles)
        return f"\033[{codes}m{text}\033[0m"


def fmt(value: float, unit: str = "") -> str:
    return f"{value:g}{unit}"


def section(title: str, s: Style) -> str:
    return "\n" + s(f" {title} ", 'bold') + s("─" * (WIDTH - len(title) - 2), "dim")


def progress_bar(ratio: float, width: int = 30) -> str:
    ratio = max(0.0, min(1.0, ratio))
    filled = round(ratio * width)
    return "█" * filled + "░" * (width - filled)


def render(checks: list[Check], data: dict[str, Any], ev: Evaluation | None,
           pilot: dict[str, Any] | None, s: Style) -> str:

    out: list[str] = []
    passed = sum(c.passed for c in checks)
    ok = passed == len(checks)
    inner = WIDTH - 2

    out += [s("╔" + "═" * inner + "╗", "dim"),
            s("║", "dim") + s("LAB 01 · Customer-to-Impact Check".center(inner), "bold") + s("║", "dim"),
            s("╚" + "═" * inner + "╝", "dim")]
    badge = s("✔ PASSED", "green", "bold") if ok else s("✘ FAILED", "red", "bold")
    out.append(f" Status  {badge}   {s(f'{passed}/{len(checks)} checks', 'dim')}")

    out.append(section('VALIDATION', s))
    for c in checks:
        mark = s("✔", 'green') if c.passed else s('✘', 'red')
        line = f"  {mark} {c.name}"
        if c.detail:
            line += s(f"  — {c.detail}", "red" if not c.passed else 'dim')
        out.append(line)

    if not ok:
        return "\n".join(out)

    out.append(section('CUSTOMER PROBLEM', s))
    problem = data['customer_context'].get('problem_statement', "-")
    out += [textwrap.fill(problem, WIDTH - 4, initial_indent="  ", subsequent_indent="  ")]
    out.append(section('LIFECYCLE', s))
    out.append(" " + s(" → ", "dim").join(STAGES))
    base = data['baseline']
    out.append(section('TARGET', s))
    out.append(f"  {fmt(base['current_value'])} min {s('──▶', 'dim')}  "
               f"{s(fmt(base['target_value']) + ' min', 'bold')}")


    assert ev is not None and pilot is not None
    out.append(section('PILOT EVIDENCE', s))
    header = f"  {'Metric':<27}{'Actual':>10}{'Threshold':>14}  Status"
    out.append(s(header, 'dim'))


    for m in ev.metrics:
        thr = f"{m.op} {fmt(m.threshold, m.unit)}"
        status = s("✔ OK", 'green') if m.ok else s("✘ MISS", 'red')
        out.append(f"  {m.label:<27}{fmt(m.actual, m.unit):>10}{thr:>14}   {status}")


    span = base['current_value'] - base['target_value']
    if span:
        achieved = (base['current_value'] - pilot['average_handling_time_minutes']) / span
        color = 'green' if achieved >= 1 else 'yellow'
        out.append(f"\n   Improvement  {s(progress_bar(achieved), color)} "
                   f"{achieved:.0%} of target")

    icon, color, label, hint = DECISIONS[ev.decision]
    out.append(section('DECISION', s))
    out.append(f"  {s(f'{icon} {label}', color, 'bold')}  {s(hint, 'dim')}")
    for reason in ev.reasons:
        out.append(f"    {s('•', color)} {reason}")
    out.append("")
    return "\n".join(out)





# stage 6: laporan HTML
CSS = """
:root{
  --bg:#ffffff;--surface:#f5f7fa;--ink:#0b1f33;--mute:#5b6b7b;--line:#dde3e9;
  --navy:#051c2c;--acc:#2251ff;--acc-soft:#e8edff;--bar:#a9b6c3;
  --bad:#c0362c;--ok:#0d7a4f;--warn:#b45309;--info:#2251ff;--track:#e8ecf0;
  --serif:Georgia,'Times New Roman',serif;
  --sans:-apple-system,BlinkMacSystemFont,'Segoe UI',Inter,Roboto,Arial,sans-serif;
  box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)
}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --bg:#0a121a;--surface:#111c27;--ink:#e8eef4;--mute:#93a3b3;--line:#22313f;
  --navy:#e8eef4;--acc:#7a9bff;--acc-soft:#16223f;--bar:#4a5b6b;
  --bad:#f97066;--ok:#47cd89;--warn:#fdb022;--info:#84adff;--track:#1f2c39}}
:root[data-theme="dark"]{
  --bg:#0a121a;--surface:#111c27;--ink:#e8eef4;--mute:#93a3b3;--line:#22313f;
  --navy:#e8eef4;--acc:#7a9bff;--acc-soft:#16223f;--bar:#4a5b6b;
  --bad:#f97066;--ok:#47cd89;--warn:#fdb022;--info:#84adff;--track:#1f2c39}
*{box-sizing:border-box}
html{scroll-padding-top:env(safe-area-inset-top,0px);-webkit-text-size-adjust:100%}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 var(--sans);-webkit-font-smoothing:antialiased}
main{max-width:960px;margin:0 auto;padding:0 24px 72px}
b{font-weight:650}

/* top bar */
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:16px 0;
  border-bottom:1px solid var(--line);font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--mute)}
.top .brand{color:var(--navy);font-weight:700}
.top .brand i{display:inline-block;width:8px;height:8px;background:var(--acc);margin-right:8px}

/* title block */
.hero{padding:44px 0 26px}
.k{font-size:11px;font-weight:650;letter-spacing:.16em;text-transform:uppercase;color:var(--acc)}
h1{font:400 clamp(26px,4.2vw,38px)/1.18 var(--serif);letter-spacing:-.01em;margin:14px 0 18px;color:var(--navy);max-width:22em}
.meta{display:flex;flex-wrap:wrap;gap:8px 22px;font-size:13px;color:var(--mute)}
.meta b{color:var(--ink)}
.pill{display:inline-block;padding:3px 10px;font-size:11px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;
  border:1px solid currentColor}

/* sections */
section{margin-top:56px;break-inside:avoid}
.sec{display:flex;align-items:baseline;gap:12px;border-top:2px solid var(--navy);padding-top:10px;
  font-size:11px;font-weight:650;letter-spacing:.14em;text-transform:uppercase;color:var(--mute)}
.sec .n{font:400 15px var(--serif);letter-spacing:0;color:var(--acc)}
h2{font:400 clamp(20px,2.6vw,25px)/1.3 var(--serif);margin:12px 0 18px;color:var(--navy);max-width:30em}
p{margin:12px 0;max-width:46em}

/* colors */
.bad{color:var(--bad)}.ok{color:var(--ok)}.warn{color:var(--warn)}.info{color:var(--info)}

/* KPI cards */
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:1px;background:var(--line);
  border:1px solid var(--line);margin:8px 0 24px}
.kpi{background:var(--bg);padding:18px 18px 16px}
.kpi .l{font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);font-weight:600}
.kpi .v{font:400 38px/1.1 var(--serif);margin:10px 0 6px;letter-spacing:-.02em}
.kpi .d{font-size:12px;color:var(--mute)}
.chip{display:inline-block;padding:1px 8px;margin-right:6px;font-size:11px;font-weight:700;
  background:color-mix(in srgb,currentColor 12%,transparent)}

/* exec summary */
ul.es{list-style:none;padding:0;margin:0;border-top:1px solid var(--line)}
ul.es li{padding:12px 0 12px 18px;border-bottom:1px solid var(--line);position:relative;max-width:none}
ul.es li::before{content:"";position:absolute;left:0;top:21px;width:7px;height:7px;background:var(--acc)}

/* lifecycle stepper */
.steps{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:0;margin:8px 0}
.step{padding:14px 14px 14px 0;border-top:3px solid var(--line);position:relative}
.step:first-child{border-top-color:var(--acc)}
.step .s{font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--acc);font-weight:700}
.step .t{font:400 16px var(--serif);margin:4px 0;text-transform:capitalize}
.step .o{font-size:12px;color:var(--mute)}
.pair{display:grid;grid-template-columns:repeat(auto-fit,minmax(260px,1fr));gap:24px;margin-top:22px}
.pair > div{background:var(--surface);padding:16px 18px;border-left:3px solid var(--acc)}
.pair .l{font-size:11px;letter-spacing:.1em;text-transform:uppercase;color:var(--mute);font-weight:600}
.pair .big{font:400 28px var(--serif);margin-top:6px}

/* charts */
.chart{background:var(--surface);padding:20px 22px 14px;margin:8px 0 6px}
.chart h3{font-size:13px;font-weight:650;margin:0 0 4px}
.chart .sub{font-size:12px;color:var(--mute);margin-bottom:26px}
.row{display:grid;grid-template-columns:120px 1fr 56px;align-items:center;gap:12px;margin:16px 0;font-size:13px}
.row b{text-align:right;font-variant-numeric:tabular-nums}
.trk{position:relative;height:22px;background:var(--track)}
.bar{position:absolute;inset:0 auto 0 0}
.line{position:absolute;top:-8px;bottom:-8px;width:0;border-left:2px dashed var(--ink)}
.line i{position:absolute;top:-17px;left:0;transform:translateX(-50%);font:600 10px var(--sans);white-space:nowrap;font-style:normal}
.src{font-size:11px;color:var(--mute);margin-top:14px;border-top:1px solid var(--line);padding-top:8px}

/* so-what callout */
.sowhat{display:grid;grid-template-columns:auto 1fr;gap:16px;align-items:start;background:var(--acc-soft);
  border-left:4px solid var(--acc);padding:14px 18px;margin:18px 0}
.sowhat .h{font-size:11px;letter-spacing:.14em;text-transform:uppercase;font-weight:700;color:var(--acc);padding-top:3px;white-space:nowrap}
.sowhat div:last-child{max-width:none}

/* tables */
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px;min-width:560px}
th{text-align:left;border-bottom:2px solid var(--navy);padding:8px;font-size:11px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute)}
td{border-bottom:1px solid var(--line);padding:11px 8px;vertical-align:top}
td:first-child{color:var(--mute);font-variant-numeric:tabular-nums}

/* decision */
.dec{border-left:6px solid currentColor;background:var(--surface);padding:16px 20px;margin:20px 0}
.dec b{font-size:17px;letter-spacing:.04em}
.dec ul{color:var(--ink);margin:8px 0 0;padding-left:18px}

details{margin-top:44px;font-size:13px}
summary{cursor:pointer;color:var(--mute);font-weight:600}
.foot{margin-top:56px;border-top:1px solid var(--line);padding-top:14px;font-size:11px;color:var(--mute);max-width:52em}

@media(max-width:560px){
  main{padding:0 18px 56px}
  .row{grid-template-columns:84px 1fr 48px;gap:8px}
  .sowhat{grid-template-columns:1fr;gap:4px}
}
@media print{
  :root{--bg:#fff;--surface:#f5f7fa}
  body{font-size:12px}main{max-width:none;padding:0}
  section{margin-top:28px}details{display:none}
  .dec,.chart,.kpi,.sowhat{break-inside:avoid}
}
"""



def esc(value: Any) -> str:
    return html.escape(str(value))


def num(value: float) -> str:
    return f"{value:g}"


def pct(ratio: float, digits: int = 1) -> str:
    return f"{ratio * 100:.{digits}f}%"


def chart_html(title: str, subtitle: str, rows: list[tuple[str, float, str, str]], top: float,
               marker: float, marker_label: str, note: str) -> str:

    pos = lambda v: max(0.0, min(100.0, v / top * 100))

    body = "".join(
        f'<div class="row"><span>{esc(label)}</span><div class="trk">'
        f'<div class="bar" style="width:{pos(v):.1f}%;background:var(--{color})"></div>'
        + (f'<div class="line" style="left:{pos(marker):.1f}%"><i>{esc(marker_label)}</i></div>' if i == 0 else '')
        + f'</div><b>{esc(shown)}</b></div>'
        for i, (label, v, color, shown) in enumerate(rows)
    )

    return (f'<div class="chart"><h3>{esc(title)}</h3><div class="sub">{esc(subtitle)}</div>'
            f'{body}<div class="src">{esc(note)}</div></div>')



def table_html(headers: list[str], rows: list[list[str]]) -> str:
    head = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="scroll"><table><tr>{head}</tr>{body}</table></div>'


def section_html(n: int, kicker: str, title: str, body: str) -> str:
    return (f'<section><div class="sec"><span class="n">{n:02d}</span>{esc(kicker)}</div>'
            f'<h2>{title}</h2>{body}</section>')


def sowhat(text: str) -> str:
    return f'<div class="sowhat"><div class="h">So what</div><div>{text}</div></div>'


def kpi(label: str, value: str, tone: str, detail: str, chip: str = "") -> str:
    chip_html = f'<span class="chip {tone}">{esc(chip)}</span>' if chip else ""
    return (f'<div class="kpi"><div class="l">{esc(label)}</div>'
            f'<div class="v {tone}">{esc(value)}</div><div class="d">{chip_html}{esc(detail)}</div></div>')


def action_title(ev: Evaluation, reduction: float) -> str:

    sample, handling, guard = ev.metrics

    if ev.decision == 'continue_pilot':
        return "Pilot evidence is not yet sufficient to decide: extend the sample before judging results"

    if ev.decision == 'scale':
        return "The pilot met both the handling-time target and the quality guardrail: ready to scale"

    if not handling.ok and not guard.ok:
        gain = f" ({pct(reduction, 0)} faster)" if reduction > 0 else ""
        return f"The pilot shows efficiency gains{gain} but is not yet safe to scale: repair, then retest"

    if not guard.ok:
        return "Handling-time target met, but the quality guardrail was breached: repair before scaling"
    return "Quality guardrail held, but the handling-time target was missed: optimize, then retest"

def recommendations(ev: Evaluation, data: dict[str, Any], pilot: dict[str, Any]) -> list[list[str]]:
    sample, handling, guard = ev.metrics
    lc, base = data['lifecycle'], data['baseline']
    failure = pilot.get('most_common_failure')
    rows: list[list[str]] = []

    if ev.decision == 'continue_pilot':
        rows.append(["Continue the pilot until the sample reaches the minimum, without changing the configuration.",
                     esc(lc['run']['owner']),
                     esc(f"≥ {num(base['minimum_pilot_sample_size'])} eligible claims measured")])
        return rows

    if ev.decision == 'scale':
        rows.append(["Draft a phased scale-up plan and keep guardrail telemetry running.",
                     esc(lc['impact']['owner']),
                     esc("Guardrail stays at or below the limit throughout scale-up")])
        return rows


    if not guard.ok:
        cause = f"Fix the root cause: {failure}. " if failure else ""
        rows.append([esc(cause + "Make missing or conflicting evidence a mandatory gate to manual review."),
                     esc(lc['build']['owner']),
                     esc("0 fast-track recommendations without a cited policy source on representative test claims")])

    if pilot.get('affected_claims') is not None:
        rows.append(["Analyze the affected claims and reconcile them with the incorrect fast-track rate; "
                     "identify which evidence sources are not connected.",
                     esc(lc['run']['owner']),
                     esc("Root cause documented and metric definition agreed")])

    criteria = f"Handling time ≤ {num(handling.threshold)} min and incorrect fast-track ≤ {pct(guard.threshold)}"

    rows.append([esc(f"Re-run the pilot with ≥ {num(base['minimum_pilot_sample_size'])} claims "
                     f"({base.get('measurement_window', 'same measurement window')}); "
                     "also track the manual-review rate so handling time does not rise."),
                 esc(lc['impact']['owner']),
                 esc(criteria)])
    return rows


def lifecycle_html(data: dict[str, Any]) -> str:
    lc = data['lifecycle']
    steps = "".join(
        f'<div class="step"><div class="s">0{i}</div><div class="t">{esc(st)}</div>'
        f'<div class="o">{esc(lc.get(st, {}).get("owner", ""))}</div></div>'
        for i, st in enumerate(STAGES, 1))
    return f'<div class="steps">{steps}</div>'

def render_html(checks: list[Check], data: dict[str, Any], ev: Evaluation | None,
                pilot: dict[str, Any] | None, scenario: dict[str, Any]) -> str:
    passed = sum(c.passed for c in checks)
    ok = passed == len(checks)

    check_rows = "".join(
        f'<tr><td class="{"ok" if c.passed else "bad"}">{"✔" if c.passed else "✘"}</td>'
        f'<td>{esc(c.name)}</td><td>{esc(c.detail)}</td></tr>' for c in checks)


    appendix = (f'<details{" open" if not ok else ""}><summary>Appendix: data validation ({passed}/{len(checks)} passed)</summary>'
                f'<div class="scroll"><table>{check_rows}</table></div></details>')


    def page(inner: str) -> str:
        top = ('<div class="top"><span class="brand"><i></i>Lab 01</span>'
               '<span>Customer-to-Impact · Pilot Review</span></div>')
        return ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">'
                f'<title>Lab 01 · Pilot Review</title><style>{CSS}</style></head><body><main>'
                f'{top}{inner}</main></body></html>')

    if not (ok and ev and pilot):
        return page('<div class="hero"><div class="k">Lab 01</div>'
                    '<h1>Data validation failed: fix the inputs before evaluating the pilot</h1></div>'
                    + appendix)

    org = data['customer_context'].get('organization', '')
    base = data['baseline']
    sample, handling, guard = ev.metrics
    cur, tgt, actual = base['current_value'], base['target_value'], pilot['average_handling_time_minutes']
    span = cur - tgt
    reduction = (cur - actual) / cur
    achieved = (cur - actual) / span if span else 0.0
    weekly = base.get('weekly_volume', 0)
    hours_saved = weekly * (cur - actual) / 60
    hours_target = weekly * span / 60
    base_rate = scenario.get('observations', {}).get('incorrect_fast_track_rate')
    rate, limit = pilot['incorrect_fast_track_rate'], guard.threshold
    icon, color, label, hint = DECISIONS[ev.decision]
    tone = {'green': 'ok', 'yellow': 'warn', 'blue': 'info'}[color]



    # KPI
    kpis = (
        kpi("Avg handling time", f"{num(actual)} min", "ok" if handling.ok else "warn",
            f"baseline {num(cur)} · target ≤ {num(tgt)}", f"−{pct(reduction, 0)}")
        + kpi("Incorrect fast-track", pct(rate), "ok" if guard.ok else "bad",
              f"max {pct(limit)}" + (f" · baseline {pct(base_rate)}" if base_rate is not None else ""),
              "within limit" if guard.ok else f"+{(rate - limit) * 100:.1f} pp")
        + kpi("Pilot sample", num(sample.actual), "ok" if sample.ok else "bad",
              f"minimum {num(sample.threshold)}", "sufficient" if sample.ok else "too small")
    )

    if 'availability' in pilot:
        kpis += kpi("System availability", pct(pilot["availability"]), "", "pilot window")



    # Executive summary
    summary = [
        f"<b>Efficiency:</b> handling time fell {pct(reduction, 0)} ({num(cur)} → {num(actual)} minutes), "
        f"or {pct(achieved, 0)} of the targeted reduction."
        + ("" if handling.ok else f" A gap of {num(round(actual - tgt, 2))} minutes per claim remains."),
        f"<b>Quality:</b> incorrect fast-track rate is {pct(rate)} "
        + (f"({pct(abs(rate / limit - 1), 0)} {'above' if rate > limit else 'below'} the {pct(limit)} limit)"
           if limit else "")
        + (f"; manual baseline was {pct(base_rate)}." if base_rate is not None else ".")
        + (" The sample is large enough, so this is not statistical noise." if sample.ok and not guard.ok else ""),
    ]

    if pilot.get('most_common_failure') and not guard.ok:
        summary.append(f"<b>Primary cause:</b> {esc(pilot['most_common_failure'])}.")
    summary.append(f"<b>Decision:</b> {esc(label.title())}. {esc(hint)}")
    summary_html = "".join(f"<li>{s}</li>" for s in summary)



    # Context
    problem = data['customer_context'].get('problem_statement', '')
    context = (f'<p>{esc(problem)}</p>' if problem else '') + lifecycle_html(data) + (
        f'<div class="pair"><div><div class="l">Baseline → target</div>'
        f'<div class="big">{num(cur)} → {num(tgt)} min</div></div>'
        f'<div><div class="l">Weekly volume</div><div class="big">{weekly:,} claims</div></div></div>')



    # Handling-time chart
    top_t = max(cur, actual, tgt) * 1.1

    c1 = chart_html("Average handling time per claim", "Minutes; dashed line = target",
                    [("Baseline", cur, "bar", num(cur)),
                     ("Pilot", actual, "ok" if handling.ok else "warn", num(actual)),
                     ("Target", tgt, "acc", num(tgt))],
                    top_t, tgt, f"target {num(tgt)}",
                    f"Scale 0–{num(round(top_t))} minutes. Source: lifecycle_map.json, pilot_results.json.")

    savings = (f"At {weekly:,} claims per week, saving {num(round(cur - actual, 2))} minutes per claim equals roughly "
               f"{hours_saved:,.0f} adjuster hours per week, versus about {hours_target:,.0f} hours if the target were met. "
               "These figures are calculated from volume and the average difference, not directly measured.")

    sw1 = sowhat(
        ("The efficiency case is proven: the target is met." if handling.ok else
         f"The efficiency case is directionally proven, but {num(round(actual - tgt, 2))} minutes per claim "
         "still separates the pilot from its target.") + f" Value at stake: ~{hours_saved:,.0f} hours per week.")



    # Guardrail chart
    top_r = max(rate, limit, base_rate or 0) * 1.25
    rows_r = ([("Manual baseline", base_rate, "bar", pct(base_rate))] if base_rate is not None else [])
    rows_r.append(("Pilot", rate, "ok" if guard.ok else "bad", pct(rate)))
    c2 = chart_html("Incorrect fast-track rate", "Share of claims; dashed line = guardrail limit", rows_r, top_r,
                    limit, f"limit {pct(limit)}",
                    f"Scale 0–{pct(top_r, 1)}. Source: customer_scenario.json, pilot_results.json.")

    recon = ""
    if pilot.get('affected_claims') is not None:
        expected_wrong = rate * sample.actual
        affected = pilot['affected_claims']
        if abs(affected - expected_wrong) >= 1:
            recon = (f"<p>The pilot logged <b>{affected} affected claims</b>, while {pct(rate)} × {num(sample.actual)} "
                     f"≈ {expected_wrong:.0f} misrouted claims. The definition of “affected” should be reconciled before the retest.</p>")

    accept = (f"<p>A recommendation acceptance rate of {pct(pilot['recommendation_acceptance_rate'], 0)} means "
              f"adjusters still reject about {pct(1 - pilot['recommendation_acceptance_rate'], 0)} of recommendations. "
              "Human oversight is working, but trust is not yet complete.</p>"
              if 'recommendation_acceptance_rate' in pilot else "")

    sw2 = sowhat("The guardrail holds; speed did not come at the expense of quality." if guard.ok else
                 "Speed gains are not bankable until quality is repaired: scaling now would multiply "
                 "incorrect fast-track decisions in proportion to volume.")


    # Decision table
    def status(m: Metric, bad_word: str) -> str:
        return '<b class="ok">Met</b>' if m.ok else f'<b class="bad">{bad_word}</b>'
    crit = table_html(
        ["Criterion", "Threshold", "Actual", "Status"],
        [["Sample size", f"≥ {num(sample.threshold)}", num(sample.actual), status(sample, "Not met")],
         ["Handling time", f"≤ {num(tgt)} min", f"{num(actual)} min",
          status(handling, f"Not met (gap {num(round(actual - tgt, 2))})")],
         ["Incorrect fast-track", f"≤ {pct(limit)}", pct(rate),
          status(guard, f"Breached (+{(rate - limit) * 100:.1f} pp)")]])
    reasons = "".join(f"<li>{esc(r)}</li>" for r in ev.reasons)
    dec_box = (f'<div class="dec {tone}"><b>{icon} {esc(label)}</b>'
               + (f'<ul>{reasons}</ul>' if reasons else '') + '</div>')

    risks = ["Every claim routed to manual review raises average handling time; "
             "tightening the guardrail may widen the time gap."]
    for a in data.get('assumptions', []):
        risks.append(f"Assumption not yet re-validated in the pilot: {esc(a)}")
    for t in data.get('trade_offs', []):
        risks.append(esc(t))
    risks_html = '<ul class="es">' + "".join(f"<li>{r}</li>" for r in risks) + '</ul>'

    recs = table_html(["#", "Action (proposed)", "Owner", "Success evidence"],
                      [[str(i), a, o, e] for i, (a, o, e) in enumerate(recommendations(ev, data, pilot), 1)])


    hero = (
        f'<div class="hero"><div class="k">{esc(org)} · {esc(pilot.get("pilot_name", "Pilot"))}</div>'
        f'<h1>{esc(action_title(ev, reduction))}</h1>'
        f'<div class="meta"><span>Prepared for <b>{esc(data["customer_context"].get("business_owner", "leadership"))}</b></span>'
        f'<span><b>{num(sample.actual)}</b> eligible claims</span>'
        f'<span class="pill {tone}">{esc(label)}</span></div></div>'
    )


    inner = (
        hero
        + section_html(1, "Executive summary", "Pilot results against targets and guardrail",
                       f'<div class="kpis">{kpis}</div><ul class="es">{summary_html}</ul>')
        + section_html(2, "Context", "The customer problem and the path to impact", context)
        + section_html(3, "Finding 1", f"Efficiency: {pct(achieved, 0)} of the handling-time target achieved",
                       f'{c1}<p>{savings}</p>{sw1}')
        + section_html(4, "Finding 2", f'Quality: guardrail {"met" if guard.ok else "breached"}',
                       f'{c2}{recon}{accept}{sw2}')
        + section_html(5, "Decision", f"{esc(label.title())}: {esc(hint)}", crit + dec_box)
        + section_html(6, "Next steps", "Actions, owners, and success evidence", recs)
        + section_html(7, "Risks", "Risks and trade-offs: what to watch", risks_html)
        + appendix
        + '<div class="foot">Sources: customer_scenario.json, lifecycle_map.json, pilot_results.json. '
          'Progress percentages, weekly hours, and estimated misrouted claims are derived calculations. '
          'The recommendations section is proposed, not derived from pilot data. Generated by run_lab01.py.</div>'
    )
    return page(inner)



def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent,
                   help="folder berisi file JSON (default: folder script)")
    p.add_argument("--json", action="store_true", help="cetak hasil sebagai JSON")
    p.add_argument("--no-color", action="store_true", help="matikan warna ANSI")
    p.add_argument("--no-html", action="store_true", help="jangan buat laporan HTML")
    p.add_argument("--no-open", action="store_true", help="buat HTML tapi jangan buka browser")
    p.add_argument("--html-out", type=Path, default=None,
                   help="lokasi file laporan (default: <data-dir>/lab01_report.html)")
    return p.parse_args()


def main() -> int:
    args = parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding='utf-8')
    scenario = load_json(args.data_dir / 'customer_scenario.json')
    lifecycle_map = load_json(args.data_dir / 'lifecycle_map.json')
    pilot = load_json(args.data_dir / 'pilot_results.json')

    checks = validate(lifecycle_map, scenario)
    passed = all(c.passed for c in checks)
    ev = evaluate(lifecycle_map, pilot) if passed else None

    if args.json:
        print(json.dumps(
            {
                'passed': passed,
                'checks': [asdict(c) for c in checks],
                'evaluation': ev and {
                    'decision': ev.decision,
                    'reasons': ev.reasons,
                    'metrics': [{**asdict(m), "ok": m.ok} for m in ev.metrics]
                },
            }, indent=2, ensure_ascii=False
        ))
    else:
        color = sys.stdout.isatty() and not args.no_color and "NO_COLOR" not in os.environ
        print(render(checks, lifecycle_map, ev, pilot, Style(color)))

    if not args.no_html:
        out = args.html_out or args.data_dir / 'lab01_report.html'
        out.write_text(render_html(checks, lifecycle_map, ev, pilot, scenario), encoding='utf-8')
        print(f"\nLaporan: {out}")
        if not args.no_open:
            webbrowser.open(out.resolve().as_uri())

    return 0 if passed else 1

if __name__ == '__main__':
    raise SystemExit(main())