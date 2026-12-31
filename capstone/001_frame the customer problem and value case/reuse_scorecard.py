from __future__ import annotations
from pathlib import Path
from typing import Any
from problem_value import (Raw, callout, claim_sections, esc, evaluate_gates, gates_md, gates_html, html_table, line_chart, load_csv, load_json, md_table, percent, stat_tile)

SOURCE_FILE = 'reuse_scorecard.json'
PILOT_FILE = 'pilot_results.csv'
OWNED_SECTIONS = {'reusable_capabilities', 'adoption_and_outcome_scorecard'}
REUSE_DECISIONS = {'PRODUCT', 'PLATFORM', 'CONFIGURATION', 'CUSTOM_EXTENSION', 'RETIRE'}
PILOT_COLUMNS = {
    'week', 'eligible_adjusters', 'active_adjusters', 'eligible_claims',
    'assisted_claims', 'recommendations_shown', 'recommendations_accepted',
    'average_handling_minutes', 'rework_rate_percent', 'quality_score_percent',
    'citation_completeness_percent', 'p95_latency_seconds', 'model_cost_usd',
    'unauthorized_protected_actions', 'audit_completeness_percent'
}

METRIC_NAMES = {
    'active_adoption_percent', 'assisted_claim_rate_percent', 'recommendation_acceptance_percent',
    'handling_time_reduction_percent', 'rework_reduction_percent', 'quality_score_percent',
    'citation_completeness_percent', 'p95_latency_seconds', 'gross_benefit_usd',
    'benefit_cost_ratio', 'unauthorized_protected_actions', 'audit_completeness_percent'
}


def validate(doc: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    capabilities = doc.get('reusable_capabilities', [])

    if len(capabilities) < 5:
        errors.append('At least five capabilities must be reviewed for reuse')
    for cap in capabilities:
        if cap.get('decision') not in REUSE_DECISIONS:
            errors.append(f"{cap.get('capability')} has an invalid reuse decision")
        if not cap.get("owner") or not cap.get("boundary"):
            errors.append(f"{cap.get('capability')} needs an owner and reuse boundary")

    scorecard = doc.get('adoption_and_outcome_scorecard') or {}
    targets = scorecard.get('targets', [])
    names = [t.get('metric') for t in targets]

    if len(names) != 11 or len(names) != len(set(names)):
        errors.append('Scorecard must contain eleven unique adoption, outcome, quality, safety, and operations gates')

    for target in targets:
        if target.get('metric') not in METRIC_NAMES:
            errors.append(f"Scorecard metric {target.get('metric')} is not a calculated metric")

        if target.get('operator') not in {'min', 'max'} or not isinstance(target.get('threshold'), (int, float)):
            errors.append(f"Scorecard metric {target.get('metric')} needs a min/max operator and numeric threshold")

        if not target.get('owner'):
            errors.append(f"Scorecard metric {target.get('metric')} needs an owner")

    if scorecard.get('baselines') != baseline:
        errors.append('Problem baseline and scorecard baseline must match exactly')

    policy = doc.get('decision_policy') or {}
    if not {'approve', 'hold', 'pause'} <= set(policy):
        errors.append('Decision policy must define approve, hold, and pause rules')

    return errors


def validate_pilot(rows: list[dict[str, str]]) -> list[str]:
    errors: list[str] = []
    if not rows or set(rows[0]) != PILOT_COLUMNS:
        return ["Pilot-results columns do not match the required schema"]

    try:
        weeks = [int(row["week"]) for row in rows]
    except ValueError:
        weeks = []
    if weeks != list(range(1, len(rows) + 1)):
        errors.append("Pilot weeks must be sequential starting at 1")
    for row in rows:
        week = row.get('week')
        try:
            eligible_users, active_users = int(row["eligible_adjusters"]), int(row["active_adjusters"])
            eligible_claims, assisted = int(row['eligible_claims']), int(row['assisted_claims'])
            shown, accepted = int(row['recommendations_shown']), int(row['recommendations_accepted'])
            percentages = [float(row[k]) for k in (
                "rework_rate_percent", "quality_score_percent", "citation_completeness_percent",
                "audit_completeness_percent"
            )]

            handling, latency = float(row["average_handling_minutes"]), float(row["p95_latency_seconds"])
            cost, unauthorized = float(row['model_cost_usd']), int(row['unauthorized_protected_actions'])

        except (TypeError, ValueError):
            errors.append(f"Week {week} contains invalid numeric data")
            continue

        if not 0 <= active_users <= eligible_users:
            errors.append(f"Week {week} has invalid user counts")
        if not 0 <= accepted <= shown <= assisted <= eligible_claims:
            errors.append(f"Week {week} has invalid claim or recommendation counts")
        if any(not 0 <= v <= 100 for v in percentages):
            errors.append(f"Week {week} has an invalid percentage")
        if min(handling, latency) <= 0 or cost < 0 or unauthorized < 0:
            errors.append(f"Week {week} has invalid time, cost, or incident data")

    return errors


def calculate_metrics(baseline: dict[str, Any], value: dict[str, Any], row: dict[str, str]) -> dict[str, float]:
    assisted = int(row['assisted_claims'])
    handling, rework = float(row['average_handling_minutes']), float(row['rework_rate_percent'])
    cost = float(row['model_cost_usd'])
    time_saved_hours = assisted * (baseline['average_handling_minutes'] - handling) / 60
    avoided_rework = assisted * (baseline['rework_rate_percent'] - rework) / 100
    gross_benefit = (time_saved_hours * value['loaded_adjuster_hourly_cost_usd'] + avoided_rework * value['avoided_rework_value_usd'])

    return {
        "active_adoption_percent": percent(int(row['active_adjusters']), int(row['eligible_adjusters'])),
        "assisted_claim_rate_percent":percent(assisted, int(row['eligible_claims'])),
        "recommendation_acceptance_percent": percent(
            int(row['recommendations_accepted']),
            int(row['recommendations_shown'])
        ),

        "handling_time_reduction_percent": percent(
            baseline['average_handling_minutes'] - handling,
            baseline['average_handling_minutes']
        ),

        "rework_reduction_percent": percent(
            baseline['rework_rate_percent'] - rework,
            baseline['rework_rate_percent']
        ),

        "quality_score_percent": float(row['quality_score_percent']),
        "citation_completeness_percent": float(row['citation_completeness_percent']),
        "p95_latency_seconds": float(row['p95_latency_seconds']),
        "gross_benefit_usd": round(gross_benefit, 2),
        "benefit_cost_ratio": round(gross_benefit / cost, 2) if cost else 0.0,
        "unauthorized_protected_actions": float(row['unauthorized_protected_actions']),
        "audit_completeness_percent": float(row['audit_completeness_percent']),
        "model_cost_usd": cost
    }


def _render_outcomes(doc: dict[str, Any], gates: list[dict[str, Any]], weekly: list[dict[str, float]],
                     rows: list[dict[str, str]], baseline: dict[str, Any]) -> dict[str, str]:

    scorecard = doc['adoption_and_outcome_scorecard']
    passed = sum(g['passed'] for g in gates)
    total_benefit = sum(m['gross_benefit_usd'] for m in weekly)
    total_cost = sum(m['model_cost_usd'] for m in weekly)
    last = weekly[-1]
    weeks = [f"Wk  {r['week']}" for r in rows]


    head = [
        'Week', 'Active adoption %', 'Assisted claims %',
        'Acceptance %', 'Handling min', 'Rework %', 'Quality %',
        'p95 s', 'Benefit USD', 'Cost USD'
    ]
    table = [
        [
            r['week'], f"{m['active_adoption_percent']:.2f}", f"{m['assisted_claim_rate_percent']:.2f}",
            f"{m['recommendation_acceptance_percent']:.2f}", r['average_handling_minutes'],
            r['rework_rate_percent'], r['quality_score_percent'], r['p95_latency_seconds'],
            f"{m['gross_benefit_usd']:,.0f}", f"{m['model_cost_usd']:,.0f}"
        ] for r, m in zip(rows, weekly)
    ]


    md = "\n\n".join(
        [
            f"### Latest-week scorecard ({passed} / {len(gates)} gates passed)\n\n" + gates_md(gates),
            "### Weekly pilot trend\n\n" + md_table(head, table, right=tuple(range(10))),
            f"**Four-week value:** ${total_benefit:,.0f} gross benefit against ${total_cost:,.0f} model cost "
            f"({total_benefit / total_cost:.2f}x). **Review cadence:** {scorecard['review_cadence']}."
        ]
    )

    charts = "".join([
        '<div class="grid two">',
        f'<div class="card">{line_chart("Adoption and acceptance (%)", weeks, [("Active adoption", [m["active_adoption_percent"] for m in weekly], "var(--blue)"), ("Assisted claims", [m["assisted_claim_rate_percent"] for m in weekly], "var(--cyan)"), ("Acceptance", [m["recommendation_acceptance_percent"] for m in weekly], "var(--navy)")])}</div>',
        f'<div class="card">{line_chart("Handling time (minutes)", weeks, [("Handling time", [float(r["average_handling_minutes"]) for r in rows], "var(--blue)")], baseline=("Baseline " + str(baseline["average_handling_minutes"]), float(baseline["average_handling_minutes"])))}</div>',
        f'<div class="card">{line_chart("Rework rate (%)", weeks, [("Rework", [float(r["rework_rate_percent"]) for r in rows], "var(--blue)")], baseline=("Baseline " + str(baseline["rework_rate_percent"]), float(baseline["rework_rate_percent"])))}</div>',
        f'<div class="card">{line_chart("Quality score (%)", weeks, [("Quality", [float(r["quality_score_percent"]) for r in rows], "var(--blue)"), ("Citations", [float(r["citation_completeness_percent"]) for r in rows], "var(--cyan)")], baseline=("Baseline " + str(baseline["quality_score_percent"]), float(baseline["quality_score_percent"])))}</div>',
        "</div>",
    ])
    html = "".join([
        '<div class="tiles small">',
        stat_tile("Gates passed", f"{passed}/{len(gates)}", "latest week"),
        stat_tile("Latest-week benefit", f"${last['gross_benefit_usd']:,.0f}",
                  f"{last['benefit_cost_ratio']:.1f}x model cost"),
        stat_tile("Four-week benefit", f"${total_benefit:,.0f}", f"{total_benefit / total_cost:.1f}x model cost"),
        "</div>", "<h3>Latest-week scorecard</h3>", gates_html(gates),
        "<h3>Weekly trend</h3>", charts,
        "<h3>Weekly pilot data</h3>", html_table(head, table, right=tuple(range(10))),
        f'<p class="muted">Review cadence: {esc(scorecard["review_cadence"])}</p>',
    ])
    return {"md": md, "html": html}



def _render_reuse(doc: dict[str, Any]) -> dict[str, str]:
    caps, policy = doc["reusable_capabilities"], doc["decision_policy"]
    head = ["Decision", "Capability", "Reuse boundary", "Owner"]
    md_rows = [[c["decision"], c["capability"], c["boundary"], c["owner"]] for c in caps]
    html_rows = [[Raw(f'<span class="tag d-{esc(c["decision"].lower())}">{esc(c["decision"].replace("_", " "))}</span>'),
                  c["capability"], c["boundary"], c["owner"]] for c in caps]
    policy_rows = [[k.upper(), v] for k, v in policy.items()]

    md = "\n\n".join([
        "### Reusable capability decisions\n\n" + md_table(head, md_rows),
        "### Decision policy\n\n" + md_table(["Outcome", "Rule"], policy_rows),
    ])
    html = "".join([
        "<h3>Reusable capability decisions</h3>", html_table(head, html_rows),
        "<h3>Decision policy applied to this review</h3>",
        '<div class="grid three">' + "".join(
            f'<div class="policy p-{esc(k)}"><b>{esc(k.upper())}</b><p>{esc(v)}</p></div>'
            for k, v in policy.items()) + "</div>",
    ])
    return {"md": md, "html": html}



def build(data_dir: Path, ctx: dict[str, Any]) -> dict[str, Any]:
    sources = [SOURCE_FILE, PILOT_FILE]
    if "baseline" not in ctx or "value" not in ctx:
        return {"errors": ["Workshop 1 must pass validation before the scorecard can be calculated"],
                "sections": [], "sources": sources}
    try:
        doc = load_json(data_dir / SOURCE_FILE)
        rows = load_csv(data_dir / PILOT_FILE)
    except ValueError as exc:
        return {"errors": [str(exc)], "sections": [], "sources": sources}

    errors: list[str] = []
    claim_sections(doc, SOURCE_FILE, OWNED_SECTIONS, ctx, errors)
    errors += validate(doc, ctx["baseline"])
    errors += validate_pilot(rows)
    if errors:
        return {"errors": errors, "sections": [], "sources": sources}

    weekly = [calculate_metrics(ctx["baseline"], ctx["value"], row) for row in rows]
    gates = evaluate_gates(doc["adoption_and_outcome_scorecard"]["targets"], weekly[-1])
    ctx.update(metrics=weekly[-1], weekly=weekly, pilot_rows=rows, scorecard_gates=gates,
               decision_policy=doc["decision_policy"],
               review_cadence=doc["adoption_and_outcome_scorecard"]["review_cadence"])

    passed = sum(g["passed"] for g in gates)
    sections = [
        {"id": "outcomes", "title": "Pilot outcomes and adoption scorecard",
         "headline": (f"Week 4 clears all {len(gates)} adoption, outcome, quality, safety and operations gates"
                      if passed == len(gates) else f"Week 4 clears {passed} of {len(gates)} gates; "
                                                   "the failing gates block approval"),
         **_render_outcomes(doc, gates, weekly, rows, ctx["baseline"])},
        {"id": "reuse", "title": "Reusable capabilities and productization",
         "headline": "Reuse is decided per capability: shared product and platform where it generalizes, "
                     "isolated extension where it is Northstar-only",
         **_render_reuse(doc)},
    ]
    return {"errors": [], "sections": sections, "sources": sources}