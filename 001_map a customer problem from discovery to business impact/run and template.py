# run lab 1: validate the customer-to-impact and evaluate pilot evidence

from __future__ import annotations
from pathlib import Path
from typing import Any
from dataclasses import dataclass, asdict

import json, html, argparse, os, sys, webbrowser, textwrap


STAGES = (
    'discover', 'design',
    'build', 'run', 'impact'
)
REQUIRED_SECTIONS = (
    'customer_context',
    'decision', 'scope',
    'baseline', 'lifecycle',
    'outcomes'
)
STAGES_FIELDS = (
    'owner', 'deliverable',
    'evidence', 'exit_criterion'
)

OUTCOME_KEYS = (
    'technical_output',
    'customer_outcome',
    'business_impact'
)

WIDTH = 72

DECISIONS = {
    'scale': ('✔', 'green', 'SCALE', 'Semua target & guardrail terpenuhi.'),
    'repair_and_retest': ('⚠', 'yellow', 'REPAIR & RETEST', 'Perbaiki kemudian uji ulang pilot,'),
    'continue_pilot': ('...', 'blue', 'CONTINUE PILOT', 'Sample belum cukup, lanjutkan pilot.')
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
    checks.append(Check('Baseline value are numeric', not bad,
                        f"Invalid: {', '.join(bad)}" if bad else ""))

    if is_number(current) and is_number(target) and baseline.get('direction') == 'decrease':
        checks.append(Check('Target is lower than current', target < current,
                            f"{target} ≥ {current}" if target >= current else ""))

    checks.append(Check('Target matches customer evidence', target == expected,
                        f"Expected {expected}, got{target}" if target != expected else ""))

    out_of_scope = " ".join(data.get('scope', {}).get('out_of_scope', [])).lower()
    unsafe = [t for t in ('deny claims', 'payments') if t not in out_of_scope]
    checks.append(Check('Scope blocks autonomous denail & payment', not unsafe,
                        f"Not Mentioned: {', '.join(unsafe)}" if unsafe else ""))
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

    # Header
    out += [s("╔" + "═" * inner + "╗", "dim"),
            s("║", "dim") + s("LAB 01 · Customer-to-Impact Check".center(inner), "bold") + s("║", "dim"),
            s("╚" + "═" * inner + "╝", "dim")]
    badge = s("✔ PASSED", "green", "bold") if ok else s("✘ FAILED", "red", "bold")
    out.append(f" Status  {badge}   {s(f'{passed}/{len(checks)} checks', 'dim')}")

    # validasi
    out.append(section('VALIDATION', s))
    for c in checks:
        mark = s("✔", 'green') if c.passed else s('✘', 'red')
        line = f"  {mark} {c.name}"
        if c.detail:
            line += s(f"  — {c.detail}", "red" if not c.passed else 'dim')
        out.append(line)

    if not ok:
        return "\n".join(out)


    # konteks
    out.append(section('CUSTOMER PROBLEM', s))
    problem = data['customer_context'].get('problem_statement', "-")
    out += [textwrap.fill(problem, WIDTH - 4, initial_indent="  ", subsequent_indent="  ")]
    out.append(section('LIFECYCLE', s))
    out.append(" " + s(" → ", "dim").join(STAGES))
    base = data['baseline']
    out.append(section('TARGET', s))
    out.append(f"  {fmt(base['current_value'])} min {s('──▶', 'dim')}  "
               f"{s(fmt(base['target_value']) + ' min', 'bold')}")


    # pilot
    assert ev is not None and pilot is not None
    out.append(section('PILOT EVIDENCE', s))
    header = f"  {'Metric':<27}{'Actual':>10}{'Treshold':>14}  Status"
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


    # keputusan
    icon, color, label, hint = DECISIONS[ev.decision]
    out.append(section('DECISION', s))
    out.append(f"  {s(f'{icon} {label}', color, 'bold')}  {s(hint, 'dim')}")

    for reason in ev.reasons:
        out.append(f"    {s('•', color)} {reason}")
    out.append("")
    return "\n".join(out)


# dashboard HTML
CSS = """
:root{--bg:#f4f6fa;--card:#fff;--ink:#1b2333;--mute:#6b778c;--line:#e3e8f0;--ok:#16a34a;--bad:#dc2626;--warn:#d97706;--info:#2563eb;--track:#e8edf4}
@media(prefers-color-scheme:dark){:root{--bg:#0f1520;--card:#182131;--ink:#e8edf6;--mute:#93a0b5;--line:#26324a;--track:#26324a;--ok:#4ade80;--bad:#f87171;--warn:#fbbf24;--info:#60a5fa}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 system-ui,Segoe UI,Roboto,sans-serif}
main{max-width:1080px;margin:0 auto;padding:28px 20px 60px}
h1{font-size:22px;margin:0}h2{font-size:12px;letter-spacing:.08em;text-transform:uppercase;color:var(--mute);margin:30px 0 10px}
.top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}
.pill{padding:4px 12px;border-radius:999px;font-weight:600;font-size:13px;border:1px solid currentColor}
.ok{color:var(--ok)}.bad{color:var(--bad)}.warn{color:var(--warn)}.info{color:var(--info)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:16px 18px}
.grid{display:grid;gap:14px}.g3{grid-template-columns:repeat(auto-fit,minmax(260px,1fr))}.g5{grid-template-columns:repeat(auto-fit,minmax(190px,1fr))}
.hero{border-left:6px solid currentColor;display:grid;gap:10px}.hero .t{font-size:26px;font-weight:700}
.lbl{color:var(--mute);font-size:13px}.big{font-size:30px;font-weight:700;margin:2px 0 26px}.sub{font-size:13px;margin-top:22px;font-weight:600}
.track{position:relative;height:12px;background:var(--track);border-radius:99px}
.fill{position:absolute;inset:0 auto 0 0;border-radius:99px;background:currentColor}
.tick{position:absolute;top:-6px;bottom:-6px;width:2px;background:var(--ink)}
.tick b{position:absolute;top:-20px;left:50%;transform:translateX(-50%);font:600 11px system-ui;white-space:nowrap}
.tick.base{background:var(--mute)}.tick.base b{top:20px;color:var(--mute)}
.problem{font-size:17px}.flow{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.flow .card{flex:1;min-width:200px}.arrow{color:var(--mute);font-size:22px}
.step .n{width:26px;height:26px;border-radius:50%;background:var(--info);color:#fff;display:grid;place-items:center;font-weight:700;font-size:13px}
.step h3{margin:8px 0 6px;text-transform:capitalize}.step dl{margin:0;font-size:13px}.step dt{color:var(--mute);margin-top:6px}.step dd{margin:0}
.checks{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr));gap:8px}.chk{display:flex;gap:8px;font-size:14px}
.foot{margin-top:30px;color:var(--mute);font-size:12px;text-align:center}
"""



def esc(value: Any) -> str:
    return html.escape(str(value))

def metric_card(m: Metric, baseline: float | None = None) -> str:
    top = (max(m.actual, m.threshold, baseline or 0) * 1.2) or 1
    pos = lambda v: min(100.0, v / top * 100)
    cls = "ok" if m.ok else 'bad'
    base = (f'<i class="tick base" style="left:{pos(baseline):.2f}%"><b>baseline {fmt(baseline)}</b></i>' if baseline else "")

    return (f'<div class="card"><div class="lbl">{esc(m.label)}</div>'
            f'<div class="big {cls}">{esc(fmt(m.actual, m.unit))}</div>'
            f'<div class="track {cls}"><span class="fill" style="width:{pos(m.actual):.1f}%"></span>'
            f'<i class="tick" style="left:{pos(m.threshold):.1f}%"><b>{m.op} {esc(fmt(m.threshold, m.unit))}</b></i>{base}</div>'
            f'<div class="sub {cls}">{"✔ Target met" if m.ok else "✘ Target not met"}</div></div>')

def render_html(checks: list[Check], data: dict[str, Any], ev: Evaluation | None, pilot: dict[str, Any] | None) -> str:
    passed  = sum(c.passed for c in checks)
    ok = passed == len(checks)
    pill = f'<span class="pill {"ok" if ok else "bad"}">{"✔ PASSED" if ok else "✘ FAILED"} · {passed}/{len(checks)} checks</span>'
    body: list[str] = [f'<div class="top"><h1>Lab 01 · Customer-to-Impact Dashboard</h1>{pill}</div>']


    if ok and ev and pilot:
        icon, color, label, hint = DECISIONS[ev.decision]
        cls = {
            'green': 'ok',
            'yellow': 'warn',
            'blue': 'info'
        }[color]
        base = data['baseline']
        span = base['current_value'] - base['target_value']
        achieved = max(0.0, min(1.0, (base['current_value'] - pilot['average_handling_time_minutes']) / span)) if span else 0
        reasons = "".join(f"<li>{esc(r)}</li>" for r in ev.reasons)
        body.append(
            f'<h2>Pilot decision</h2><div class="card hero {cls}"><div class="t">{icon} {esc(label)}</div>'
            f'<div style="color:var(--ink)">{esc(hint)}</div>'
            f'<div class="lbl">Progress toward handling-time target: <b>{achieved:.0%}</b> '
            f'({fmt(base["current_value"])} → {fmt(pilot["average_handling_time_minutes"])} of {fmt(base["target_value"])} min)</div>'
            f'<div class="track"><span class="fill" style="width:{achieved * 100:.0f}%"></span></div>'
            f'{"<ul style=color:var(--ink)>" + reasons + "</ul>" if reasons else ""}</div>'
        )

        sample, handling, guard = ev.metrics
        body.append('<h2>Pilot evidence</h2><div class="grid g3">'
                    + metric_card(handling, base['current_value']) + metric_card(guard) + metric_card(sample) + "</div>")


        problem = data['customer_context'].get('problem_statement', "-")
        body.append(f'<h2>Customer problem</h2><div class="card problem">{esc(problem)}</div>')
        out = data['outcomes']
        names = ('Technical Output', 'Customer Outcome', 'Business Impact')
        cards = [f'<div class="card"><div class="lbl">{n}</div>{esc(out[k])}</div>' for n, k in zip(names, OUTCOME_KEYS)]
        body.append('<h2>From output to impact</h2><div class="flow">' + '<span class="arrow">→</span>'.join(cards) + "</div>")


        steps = []
        for i, st in enumerate(STAGES, 1):
            d = data['lifecycle'][st]
            rows = "".join(f"<dt>{esc(k.replace('_', '').title())}</dt><dd>{esc(d[k])}</dd>" for k in STAGES_FIELDS)
            steps.append(f'<div class="card step"><div class="n">{i}</div><h3>{st}</h3><dl>{rows}</dl></div>')
        body.append('<h2>Lifecycle</h2><div class="grid g5">' + "".join(steps) + "</div>")


    rows = "".join(
        f'<div class="chk"><span class="{"ok" if c.passed else "bad"}">{"✔" if c.passed else "✘"}</span>'
        f'<span>{esc(c.name)}{f" <span class=bad>— {esc(c.detail)}</span>" if c.detail else ""}</span></div>'
        for c in checks
    )

    body.append(f'<h2>Validation checks</h2><div class="card checks">{rows}</div>')
    body.append('<div class="foot">Generated by run_.py</div>')
    return (
        f'<!doctype html><html lang="en"><head><meta charset="utf-8">'
        f'<meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Lab 01 Dashboard</title><style>{CSS}</style></head><body><main>'
        + "".join(body) + "</main></body></html>"
    )


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--data-dir", type=Path, default=Path(__file__).resolve().parent,
                   help="folder berisi file JSON (default: folder script)")
    p.add_argument("--json", action="store_true", help="cetak hasil sebagai JSON")
    p.add_argument("--no-color", action="store_true", help="matikan warna ANSI")
    p.add_argument("--no-html", action="store_true", help="jangan buat dashboard HTML")
    p.add_argument("--no-open", action="store_true", help="buat HTML tapi jangan buka browser")
    p.add_argument("--html-out", type=Path, default=None,
                   help="lokasi file dashboard (default: <data-dir>/run_advance_dashboard.html)")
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
        out = args.html_out or args.data_dir / 'lab01_dashboard.html'
        out.write_text(render_html(checks, lifecycle_map, ev, pilot), encoding='utf-8')
        print(f"\nDashboard: {out}")

        if not args.no_open:
            webbrowser.open(out.resolve().as_uri())

    return 0 if passed else 1

if __name__ == '__main__':
    raise SystemExit(main())
