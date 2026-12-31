from __future__ import annotations
import csv, json, math
from html import escape
from pathlib import Path
from typing import Any


SOURCE_FILE = 'problem_value.json'
OWNED_SECTIONS = {
    'customer_problem',
    'discovery_and_value'
}

BASELINE_KEYS = {
    'average_handling_minutes',
    'rework_rate_percent',
    'quality_score_percent'
}


# step 1: shared toolkit: loading and calculation
def load_json(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Cannot load {path.name}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f'{path.name} must contain a JSON object')
    return data


def load_csv(path: Path) -> list[dict[str, str]]:
    try:
        with path.open(encoding='utf-8', newline='') as handle:
            return list(csv.DictReader(handle))
    except OSError as exc:
        raise ValueError(f"Cannot load {path.name}: {exc}") from exc

def percent(numerator: float, denominator: float) -> float:
    return round(100 * numerator / denominator, 2) if denominator else 0.0

def target_passed(target: dict[str, Any], actual: float) -> bool:
    threshold = float(target['threshold'])
    if target['operator'] == 'min':
        return actual >= threshold
    if target['operator'] == 'max':
        return actual <= threshold
    raise ValueError(f"Unsupported operator for {target['metric']}: {target['operator']}")

def evaluate_gates(targets: list[dict[str, Any]], actuals: dict[str, Any]) -> list[dict[str, Any]]:
    gates = []
    for target in targets:
        actual = float(actuals[target['metric']])
        gates.append(
            {
                **target, 'actual': actual,
                'passed': target_passed(target, actual)
            }
        )

    return gates


def label(metric: str) -> str:
    text = (metric.replace("_percent", " (%)").replace("_seconds", " (s)")
            .replace("_usd", " (USD)").replace("_", " "))
    return text[:1].upper() + text[1:]

def claim_sections(doc: dict[str, Any], filename: str, owned: set[str],
                   ctx: dict[str, Any], errors: list[str]) -> None:

    # check metadata consistency, owned sections and duplicate section keys.
    if doc.get('metadata') != ctx.get('metadata'):
        errors.append(f"{filename} metadata does not match workshop 1")

    claimed = ctx.setdefault('claimed_sections', {})

    for key in doc:
        if key == 'metadata':
            continue
        if key in claimed:
            errors.append(f"Duplicate capstone section {key} in {filename}")
        claimed[key] = filename
    missing = owned - set(doc)
    if missing:
        errors.append(f"{filename} is missing capstone sections: " + ", ".join(sorted(missing)))



# step 2: shared toolkit: markdown and HTML rendering
class Raw(str):
    """trusted HTML fragment; esc() leaves it untouched"""

def esc(value: Any) -> str:
    return str(value) if isinstance(value, Raw) else escape(str(value), quote=True)

def md_cell(value: Any) -> str:
    return str(value).replace("|", "\\|").replace("\n", " ")

def md_table(headers: list[str], rows: list[list[Any]], right: tuple[int, ...] = ()) -> str:
    sep = ["---:" if i in right else "---" for i in range(len(headers))]
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join(sep) +  " |"]
    lines += ["| " + " | ".join(md_cell(cell) for cell in row) + " |" for row in rows]
    return "\n".join(lines)

def md_bullets(items: list[Any]) -> str:
    return "\n".join(f"- {item}" for item in items)

def html_table(headers: list[str], rows: list[list[Any]], right: tuple[int, ...] = (),
               cls: str = "") -> str:

    head = "".join(
        f'<th class="{"num" if i in right else ""}">{esc(h)}</th>' for i, h in enumerate(headers)
    )

    body = "".join(
        "<tr>" + "".join(
            f'<td class="{"num" if i in right else ""}">{esc(cell)}</td>'
            for i, cell in enumerate(row)
        ) + "</tr>"
    for row in rows)

    return (f'<div class="table-wrap"><table class="{cls}"><thead><tr>{head}</tr></thead>'
            f"<tbody>{body}</tbody></table></div>")


def html_list(items: list[Any], cls: str = "") -> str:
    return f'<ul class="{cls}">' + "".join(f"<li>{esc(i)}</li>" for i in items) + "</ul>"

def badge(ok: bool, yes: str = "PASS", no: str = "FAIL") -> Raw:
    return Raw(f'<span class="badge {"ok" if ok else "bad"}">{yes if ok else no}</span>')

def status_badge(status: str) -> Raw:
    tone = {
        'PASS': 'ok',
        'MITIGATED': 'ok',
        'CLOSED': 'ok',
        'MONITORED': 'warn'
    }.get(status, 'bad')

    return Raw(f'<span class="badge {tone}">{esc(status)}</span>')

def stat_tile(caption: str, value: Any, note: str = "", tone: str = "") -> str:
    note_html = f"<small>{esc(note)}</small>" if note else ""
    return (f'<div class="tile {tone}"><span>{esc(caption)}</span>'
            f"<strong>{esc(value)}</strong>{note_html}</div>")

def callout(text: str, tone: str = "") -> str:
    return f'<div class="callout {tone}">{esc(text)}</div>'

def sparkline(values: list[float], width: int = 96, height: int = 34) -> str:
    # tiny trend line for KPI card.
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    n = len(values)
    pts = [
        (
            2 + (width -4) * i / max(n - 1, 1),
            height - 4 - (height - 8) *((v - lo) /span if hi != lo else 0.5)
        ) for i, v in enumerate(values)
    ]

    line = " ".join(f"{x:.2f},{y:.2f}" for x, y in pts)
    area = f"2,{height - 2} {line} {width - 2}, {height - 2}"
    return (f'<svg class="spark" viewBox="0 0 {width} {height}" aria-hidden="true">'
            f'<polygon points="{area}" fill="var(--blue)" fill-opacity=".10"/>'
            f'<polyline points="{line}" fill="none" stroke="var(--blue)" stroke-width="2"/>'
            f'<circle cx="{pts[-1][0]:.2f}" cy="{pts[-1][1]:.2f}" r="3" fill="var(--blue)"/></svg>')

def donut(passed: int, total: int, caption: str, size: int = 132) -> str:
    # ring showing how many gates passed.
    radius = 48
    circ = 2 * math.pi * radius
    frac = passed / total if total else 0
    tone = "var(--ok)" if passed == total else "var(--warn)"
    return (f'<svg viewBox="0 0 132 132" width="{size}" height="{size}" role="img" '
            f'aria-label="{passed} of {total} {esc(caption)}">'
            f'<circle cx="66" cy="66" r="{radius}" fill="none" stroke="var(--track)" stroke-width="12"/>'
            f'<circle cx="66" cy="66" r="{radius}" fill="none" stroke="{tone}" stroke-width="12" '
            f'stroke-linecap="round" stroke-dasharray="{circ * frac:.2f} {circ:.2f}" transform="rotate(-90 66 66)"/>'
            f'<text x="66" y="70" text-anchor="middle" class="donut-n">{passed}/{total}</text></svg>')


def gate_meter(gate: dict[str, Any]) -> Raw:
    # bar showing the actual value against its threshold marker.
    scale = max(gate['actual'], float(gate['threshold']), 1.0) * 1.15
    fill = 100 * gate['actual'] / scale
    mark = 100 * float(gate['threshold']) / scale
    tone = "ok" if gate['passed'] else 'bad'
    return Raw(f'<div class="meter" title="threshold marker"><span class="fill {tone}" '
               f'style="width:{fill:.2f}%"></span><i style="left:{mark:.2f}%"></i></div>')


def gates_md(gates: list[dict[str, Any]]) -> str:
    rows = [[label(g['metric']), (">= " if g['operator'] == "min" else "<= ") + f"{g['threshold']}",
             f"{g['actual']:.2f}", g["owner"], "PASS" if g["passed"] else "FAIL"] for g in gates]
    return md_table(
        [
            "Metric", "Rule", "Actual",
            "Owner", "Result"
        ], rows, right=(1,2)
    )

def gates_html(gates: list[dict[str, Any]]) -> str:
    rows = [
        [
            label(g["metric"]), (">= " if g['operator'] == 'min' else '<= ') + f"{g['threshold']}",
            f"{g['actual']:.2f}", gate_meter(g), g['owner'], badge(g['passed'])
        ] for g in gates
    ]

    return html_table(['Metric', 'Rule', 'Actual', 'Actual vs threshold', 'Owner', 'Result'], rows, right=(1,2), cls='gates')


def line_chart(title: str, x_labels: list[str], series: list[tuple[str, list[float], str]], baseline: tuple[str, float] | None = None, width: int = 520, height: int = 250) -> str:
    # self-contained SVG line chart. series = [(name, values, css colour)].
    pad_l, pad_r, pad_t, pad_b = 44, 58, 46, 32
    values = [v for _, vs, _ in series for v in vs] + ([baseline[1]] if baseline else [])
    lo, hi = min(values), max(values)
    span = (hi - lo) or 1.0
    lo, hi = lo - span * 0.15, hi + span * 0.15
    plot_w, plot_h = width - pad_l - pad_r, height - pad_t - pad_b
    count = len(x_labels)


    def px(i: int) -> float:
        return pad_l + (plot_w * i / (count - 1) if count > 1 else plot_w / 2)

    def py(v: float) -> float:
        return pad_t + plot_h * (1 - (v - lo) / (hi - lo))

    fmt = "{:.0f}" if (hi - lo) > 8 else "{:.1f}"
    out = [f'<svg viewBox="0 0 {width} {height}" class="chart" role="img" aria-label="{esc(title)}">',
           f'<text x="{pad_l}" y="18" class="chart-title">{esc(title)}</text>']
    legend_x = pad_l

    for name, _, color in series:
        out.append(f'<rect x="{legend_x}" y="26" width="10" height="3" fill="{color}"/>'
                   f'<text x="{legend_x + 14}" y="31" class="axis">{esc(name)}</text>')
        legend_x += 24 + 6 * len(name)

    for k in range(5):
        v = lo + (hi - lo) * k / 4
        out.append(f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{py(v):.1f}" y2="{py(v):.1f}" class="grid"/>'
                   f'<text x="{pad_l - 6}" y="{py(v) + 4:.1f}" class="axis" text-anchor="end">{fmt.format(v)}</text>')

    for i, text in enumerate(x_labels):
        out.append(f'<text x="{px(i):.1f}" y="{height - 10}" class="axis" text-anchor="middle">{esc(text)}</text>')

    if baseline:
        y = py(baseline[1])
        out.append(f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{y:.1f}" y2="{y:.1f}" class="base"/>'
                    f'<text x="{width - pad_r}" y="{y - 5:.1f}" class="axis" text-anchor="end">{esc(baseline[0])}</text>')

    for s_index, (name, vs, color) in enumerate(series):
        points = " ".join(f"{px(i):.1f}, {py(v):.1f}" for i, v in enumerate(vs))
        area = f"{px(0):.1f}, {pad_t + plot_h:.1f} {points} {px(len(vs) - 1):.1f},{pad_t + plot_h:.1f}"

        if s_index == 0:
            out.append(f'<polygon points="{area}" fill="{color}" fill-opacity=".07"/>')

        out.append(f'<polyline points="{points}" fill="none" stroke="{color}" stroke-width="2.5" '
                    'stroke-linejoin="round"/>')
        out += [f'<circle cx="{px(i):.1f}" cy="{py(v):.1f}" r="4" fill="var(--card)" stroke="{color}" '
                f'stroke-width="2"><title>{esc(name)}, {esc(x_labels[i])}: {fmt.format(v)}</title></circle>'
                for i, v in enumerate(vs)]

        out.append(f'<text x="{px(len(vs) - 1) + 8:.1f}" y="{py(vs[-1]) - 8:.1f}" class="val" fill="{color}">'
                   f"{fmt.format(vs[-1])}</text>")

    out.append("</svg>")
    return "".join(out)



# step 3: validation
def validate(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    problem = doc.get("customer_problem") or {}
    baseline = problem.get("baseline") or {}

    if not problem.get('primary_user') or not problem.get('problem_statement'):
        errors.append('Customer problem needs a primary user and evidence-based statement')
    if set(baseline) != BASELINE_KEYS:
        errors.append('Customer baseline must define time, rework, and quality')
    if not problem.get('business_outcome') or not problem.get('scope'):
        errors.append('Customer problem needs a measurable outcome and bounded scope')
    if len(problem.get('non_goals', [])) < 3:
        errors.append('At least three protected non-goals are required')


    discovery = doc.get('discovery_and_value') or {}
    value = discovery.get('value_hypothesis') or {}

    if len(discovery.get('evidence', [])) < 4 or len(discovery.get('assumptions', [])) < 2:
        errors.append('Discovery must separate evidence from owned testable assumptions')

    for item in discovery.get('assumptions', []):
        if not item.get('owner') or not item.get('test'):
            errors.append('Every assumption needs an owner and a test')

    if not value.get('statement') or not value.get('benefit_formula'):
        errors.append('Value hypothesis needs a statement and calculation contract')

    for key in ('loaded_adjuster_hourly_cost_usd', 'avoided_rework_value_usd'):
        if not isinstance(value.get(key), (int, float)) or value[key] <= 0:
            errors.append(f'Value hypothesis needs a positive {key}')
    return errors


# step 4: rendering
def _render(doc: dict[str, Any]) -> dict[str, str]:
    problem, discovery = doc['customer_problem'], doc['discovery_and_value']
    base, value = problem['baseline'], discovery['value_hypothesis']
    assumptions = [[a['assumption'], a['owner'], a['test']] for a in discovery['assumptions']]

    md = "\n\n".join(
        [
            "### Problem statement\n\n" + problem['problem_statement'],
            f"**Primary user:** {problem['primary_user']}  \n**Business outcome:** {problem['business_outcome']}  \n"
            f"**Scope:** {problem['scope']}",

            "### Baseline before AI assistance\n\n" + md_table(
                [
                    'Metric',
                    'Baseline'
                ],

                [
                    [
                        'Average handling time (min)',
                        base['average_handling_minutes']
                    ],

                    [
                        'Rework rate (%)',
                        base['rework_rate_percent']
                    ],

                    [
                        'Quality score (%)',
                        base['quality_score_percent']
                    ]
                ], right=(1,)
            ),

            "### Protected non-goals\n\n" + md_bullets(problem['non_goals']),
            "### Evidence base\n\n" + md_bullets(discovery['evidence']),
            "### Assumptions under test\n\n" + md_table(['Assumption', 'Owner', 'Test'], assumptions),
            "### Value hypothesis\n\n" + value['statement'] +
            f"\n\n- **Benefit formula:** `{value['benefit_formula']}`\n"
            f"- **Loaded adjuster cost:** ${value['loaded_adjuster_hourly_cost_usd']}/hour\n"
            f"- **Avoided rework value:** ${value['avoided_rework_value_usd']} per case",
        ]
    )

    html = ''.join(
        [
            '<div class="grid two"><div>',
            "<h3>Problem statement</h3>", f'<p class="lead">{esc(problem["problem_statement"])}</p>',
            "<h3>Business outcome</h3>", f"<p>{esc(problem['business_outcome'])}</p>",
            "<h3>Scope</h3>", f"<p>{esc(problem['scope'])}</p>",
            f'<p class="muted">Primary user:  <b>{esc(problem["primary_user"])}</b></p>',
            "</div><div>",
            "<h3>Baseline before AI assistance</h3>", '<div class="tiles small">',
            stat_tile("Handling time", f"{base['average_handling_minutes']} min"),
            stat_tile("Rework rate", f"{base['rework_rate_percent']}%"),
            stat_tile("Quality score", f"{base['quality_score_percent']}%"), "</div>",
            "<h3>Protected non-goals</h3>", html_list(problem['non_goals'], "guard"),
            "</div></div>",
            "<h3>Evidence base</h3>", html_list(discovery['evidence'], "check"),
            "<h3>Assumptions under test</h3>", html_table(['Assumption', 'Owner', 'Test'], assumptions),
            "<h3>Value hypothesis</h3>", callout(value['statement']),
            f'<p class="formula"><code>{esc(value["benefit_formula"])}</code></p>',
            '<div class="tiles small">',
            stat_tile("Loaded adjuster cost", f"${value['loaded_adjuster_hourly_cost_usd']}/h"),
            stat_tile("Avoided rework value", f"${value['avoided_rework_value_usd']}/case"), "</div>",
        ]
    )

    return {"md": md, "html": html}



# step 5: entry point used by run.py
def build(data_dir: Path, ctx: dict[str, Any]) -> dict[str, Any]:
    try:
        doc = load_json(data_dir / SOURCE_FILE)
    except ValueError as exc:
        return {
            "errors": [str(exc)], "sections": [], "sources": [SOURCE_FILE],
        }

    ctx['metadata'] = doc.get('metadata')
    errors: list[str] = []


    if not ctx['metadata']:
        errors.append('Workshop 1 must define capstone metadata')
    claim_sections(doc, SOURCE_FILE, OWNED_SECTIONS, ctx, errors)
    errors += validate(doc)

    if errors:
        return {
            "errors": errors,
            "sections": [],
            "sources": [SOURCE_FILE]
        }

    problem, value = doc['customer_problem'], doc['discovery_and_value']['value_hypothesis']
    ctx.update(
        problem=problem,
        baseline=problem['baseline'],
        value=value
    )

    section = {
        "id": "problem", "title": "customer problem and value hypothesis",
        "headline": "Adjusters lose time assembling evidence across fragmented systems; "
                    "the assistant targets that effort without touching protected decisions",

        **_render(doc)
    }

    return {
        'errors': [],
        'sections': [section],
        'sources': [SOURCE_FILE]
    }