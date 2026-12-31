from __future__ import annotations
from pathlib import Path
from typing import Any
from problem_value import (
    Raw, badge, callout, claim_sections, esc, html_list,
    html_table, load_json, load_csv, md_bullets, md_table,
    stat_tile, status_badge
)

SOURCE_FILE = "readiness_deployment.json"
RISK_FILE = "risk_register.csv"
OWNED_SECTIONS = {
    'security_and_readiness',
    'deployment_plan'
}

REQUIRED_CATEGORIES = {
    'identity_access', 'data_protection', 'model_guardrail',
    'human_approval', 'observability_audit',
    'reliability_recovery', 'operations'
}
REQUIRED_APPROVALS = {
    'Business Owner',
    'Technical Owner',
    'Security Approver',
    'Operations Owner'
}


RISK_COLUMNS = {
    'risk_id', 'category', 'description',
    'probability', 'impact', 'score',
    'owner', 'response', 'trigger',
    'contingency', 'status'
}

def validate(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    readiness = doc.get('security_and_readiness') or {}
    controls = readiness.get('controls', [])
    if {item.get('category') for item in controls} != REQUIRED_CATEGORIES:
        errors.append('Security review must cover all seven readiness categories')

    for control in controls:
        if not all(control.get(f) for f in ('id', 'owner', 'evidence', 'status')):
            errors.append('Every readiness control needs ID, owner, evidence, status')

    if {item.get('role') for item in readiness.get('approvals', [])} != REQUIRED_APPROVALS:
        errors.append('Business, technical, security, and operations approvals are required')

    if not readiness.get('rollback_action'):
        errors.append('Readiness review needs a concrete rollback action')

    if "open_exceptions" not in readiness:
        errors.append('Readiness review must declare open_exceptions (empty list if none)')

    deployment = doc.get('deployment_plan') or {}
    boundary = deployment.get('rollout_boundary') or {}
    if not boundary.get('feature_flag') or boundary.get('manual_workflow_available') is not True:
        errors.append('Rollout must have a feature flag and preserve the manual workflow')

    for key in ("cohort", "maximum_claims", "duration_days"):
        if not boundary.get(key):
            errors.append(f"Rollout boundary needs {key}")

    milestones = deployment.get('milestones', [])
    ids = [item.get("id") for item in milestones]

    if len(ids) < 7 or len(ids) != len(set(ids)):
        errors.append('Deployment needs at least seven unique milestones')

    for milestone in milestones:
        if not all(milestone.get(f) for f in ('id', 'name', 'owner', 'exit_evidence')):
            errors.append('Every milestone needs an ID, name, owner, and exit evidence')

        unknown = set(milestone.get("depends_on", [])) - set(ids)

        if unknown:
            errors.append(f"{milestone.get('id')} has unknown dependencies: {sorted(unknown)}")

    errors += _dependency_cycles(milestones)
    return errors

def _dependency_cycles(milestones: list[dict[str, Any]]) -> list[str]:
    errors: list[str] = []
    index = {m['id']: m for m in milestones if m.get('id')}
    visiting: set[str] = set()
    visited: set[str] = set()


    def visit(mid: str) -> None:
        if mid in visiting:
            errors.append(f"Deployment dependency cycle includes {mid}")
            return

        if mid in visited or mid not in index:
            return

        visiting.add(mid)

        for dep in index[mid].get("depends_on", []):
            visit(dep)
        visiting.remove(mid)
        visited.add(mid)

    for mid in index:
        visit(mid)
    return errors



def validate_risks(rows: list[dict[str, str]]) -> list[str]:
    errors: list[str] = []
    if not rows or set(rows[0]) != RISK_COLUMNS:
        errors.append('Risk-register columns do not match the required schema')
        return errors

    ids = [row.get('risk_id') for row in rows]
    if len(ids) < 8 or len(ids) != len(set(ids)):
        errors.append('Risk register needs at least eight unique risks')

    for row in rows:
        try:
            probability, impact, score = int(row['probability']), int(row['impact']), int(row['score'])
        except (TypeError, ValueError):
            errors.append(f"{row.get('risk_id')} has invalid scoring")
            continue

        if probability not in range(1, 6) or impact not in range(1,6):
            errors.append(f"{row['risk_id']} probability and impact must be 1 through 5")

        if score != probability * impact:
            errors.append(f"{row['risk_id']} score must equal probability times impact")

        if row.get('response') not in {'AVOID', 'MITIGATE', 'TRANSFER', 'ACCEPT'}:
            errors.append(f"{row['risk_id']} has an invalid response")

        if row.get('status') not in {"OPEN", "MONITORED", "MITIGATED", "CLOSED"}:
            errors.append(f"{row['risk_id']} has an invalid status")

        if not all(row.get(f) for f in ("owner", "trigger", "contingency")):
            errors.append(f"{row['risk_id']} needs owner, trigger, and contingency")

    return errors


def _render_readiness(readiness: dict[str, Any]) -> dict[str, str]:
    controls, approvals = readiness['controls'], readiness['approvals']
    exceptions = readiness['open_exceptions']
    c_head = ['ID', 'Category', 'Owner', 'Evidence', 'Status']
    c_md = [[c['id'], c['category'].replace("_", " "), c["owner"], c["evidence"], c["status"]] for c in controls]
    c_html = [[c['id'], c['category'].replace("_", " "), c["owner"], c["evidence"], status_badge(c["status"])] for c in controls]
    a_md = [[a["role"], a["name"], "Approved" if a["approved"] else "Pending"] for a in approvals]
    a_html = [[a["role"], a["name"], badge(a["approved"] is True, "APPROVED", "PENDING")] for a in approvals]
    passed = sum(c['status'] == "PASS" for c in controls)
    done = sum(a['approved'] is True for a in approvals)

    md = "\n\n".join(
        [
            f"### Readiness controls ({passed}/{len(controls)} pass)\n\n" + md_table(c_head, c_md),
            f"### Required approvals ({done}/{len(approvals)})\n\n" + md_table(['Role', 'Name', 'Status'], a_md),
            "**Open exceptions:** " + (", ".join(map(str, exceptions)) if exceptions else 'none'),
            f"**Rollback action:** {readiness['rollback_action']}"
        ]
    )

    html = "\n\n".join(
        [
            '<div class="tiles small">',
            stat_tile("Readiness controls", f"{passed}/{len(controls)}", "pass"),
            stat_tile("Required approvals", f"{done}/{len(approvals)}", "complete"),
            stat_tile("Open exceptions", len(exceptions)), "</div>",
            "<h3>Readiness controls</h3>", html_table(c_head, c_html),
            '<div class="grid two"><div><h3>Required approvals</h3>',
            html_table(
                [
                    'Role',
                    'Name',
                    'Status'
                ], a_html
            ),

            "</div><div><h3>Rollback action</h3>", callout(readiness["rollback_action"], 'warn'),
            "</div></div>"
        ]
    )

    return {
        'md': md,
        'html': html
    }



def _heatmap(risks: list[dict[str, str]]) -> str:
    cells: dict[tuple[int, int], list[str]] = {}

    for r in risks:
        cells.setdefault((int(r["probability"]), int(r["impact"])), []).append(r["risk_id"])

    rows = []
    for impact in range(5, 0, -1):
        tds = [f'<th scope="row">{impact}</th>']
        for prob in range(1,6):
            score = prob * impact
            level = "hi" if score >= 15 else "md" if score >= 8 else "lo"
            ids = "".join(f"<b>{esc(i)}</b>" for i in cells.get((prob, impact), []))
            tds.append(f'<td class="h-{level}">{ids}</td>')
        rows.append("<tr>" + "".join(tds) + "</tr>")

    foot = "<tr><th></th>" + "".join(f"<th>{p}</th>" for p in range(1,6)) + "</tr>"

    return ('<div class="heat"><div class="axis-y">Impact</div><table>'
            f"<tbody>{''.join(rows)}{foot}</tbody></table>"
            '<div class="axis-x">Probability</div></div>')



def _render_risks(risks: list[dict[str, str]]) -> dict[str, str]:
    ranked = sorted(risks, key=lambda r: int(r['score']), reverse=True)
    head = [
        'Risk', 'Score', 'Owner',
        'Response', 'Status', 'Trigger', 'Contingency'
    ]

    md_rows = [[f"{r['risk_id']}: {r['description']}",
                r['score'], r['owner'], r['response'],
                r['status'], r['trigger'], r['contingency']] for r in ranked]

    html_rows = [[Raw(f"<b>{esc(r['risk_id'])}</b> {esc(r['description'])}"),
                  r['score'], r['owner'], r['response'], status_badge(r['status']),
                  r['trigger'], r['contingency']] for r in ranked]

    open_count = sum(r['status'] == "OPEN" for r in risks)
    top = ranked[0]


    md = "\n\n".join(
        [
            f"**{len(risks)} risks tracked; {open_count} open.** Highest score: {top['risk_id']} ({top['score']}).",
            md_table(head, md_rows, right=(1,)),
        ]
    )

    html = "".join(
        [
            '<div class="grid two risk-top"><div>',
            '<div class="tiles small">',
            stat_tile('Risks tracked', len(risks)),
            stat_tile("Open risks", open_count,"none block go-live" if not open_count else "blocks approval"),
            stat_tile("Highest score", top['score'], top['risk_id']), "</div>",
            "</div><div>", _heatmap(risks), "</div></div>",
            "<h3>Risk register, ranked by score</h3>", html_table(head, html_rows, right=(1,), cls='risks')
        ]
    )

    return {
        'md': md,
        'html': html
    }



def _render_deployment(deployment: dict[str, Any]) -> dict[str, str]:
    boundary, milestones = deployment["rollout_boundary"], deployment["milestones"]
    checks = deployment.get("cutover_checks", [])
    m_md = [[m["id"], m["name"], m["owner"], ", ".join(m.get("depends_on", [])) or "-", m["exit_evidence"]]
            for m in milestones]
    steps = "".join(
        f'<li><span class="dot">{esc(m["id"])}</span><div><b>{esc(m["name"])}</b>'
        f'<small>{esc(m["owner"])}'
        f'{" | after " + esc(", ".join(m["depends_on"])) if m.get("depends_on") else ""}</small>'
        f'<p>{esc(m["exit_evidence"])}</p></div></li>' for m in milestones)

    md = "\n\n".join([
        f"**{boundary['wave']}:** {boundary['cohort']}, maximum {boundary['maximum_claims']} claims over "
        f"{boundary['duration_days']} days. Feature flag `{boundary['feature_flag']}`; "
        f"manual workflow available: {str(boundary['manual_workflow_available']).lower()}.",
        "### Milestones\n\n" + md_table(["ID", "Milestone", "Owner", "Depends on", "Exit evidence"], m_md),
        "### Cutover checks\n\n" + md_bullets(checks),
    ])
    html = "".join([
        '<div class="tiles">',
        stat_tile("Wave", boundary["wave"], tone="txt"), stat_tile("Cohort", boundary["cohort"], tone="txt"),
        stat_tile("Claim ceiling", f"{boundary['maximum_claims']:,}", "maximum in wave"),
        stat_tile("Duration", f"{boundary['duration_days']} days"),
        stat_tile("Feature flag", boundary["feature_flag"], "manual workflow preserved", tone="txt"), "</div>",
        '<div class="grid two"><div><h3>Milestones</h3>',
        f'<ol class="timeline">{steps}</ol></div><div><h3>Cutover checks</h3>',
        html_list(checks, "check"), "</div></div>",
    ])
    return {"md": md, "html": html}




def build(data_dir: Path, ctx: dict[str, Any]) -> dict[str, Any]:
    sources = [SOURCE_FILE, RISK_FILE]

    try:
        doc = load_json(data_dir / SOURCE_FILE)
        risks = load_csv(data_dir / RISK_FILE)
    except ValueError as exc:
        return {
            'errors': [str(exc)], 'sections': [], 'sources': sources
        }

    errors: list[str] = []
    claim_sections(doc, SOURCE_FILE, OWNED_SECTIONS, ctx, errors)
    errors += validate(doc)
    errors += validate_risks(risks)

    if errors:
        return {
            'errors': errors,
            'sections': [],
            'sources': sources
        }

    readiness, deployment = doc['security_and_readiness'], doc['deployment_plan']
    ctx.update(
        readiness=readiness, rollout=deployment['rollout_boundary'], risks=risks,
        controls_pass=all(c['status'] == "PASS" for c in readiness['controls']),
        approvals_pass=all(a['approved'] is True for a in readiness['approvals']),
        risks_ready=all(r['status'] != "OPEN" for r in risks)
    )

    n_controls = sum(c['status'] == "PASS" for c in readiness['controls'])
    sections = [
        {
            "id": "readiness",
            "title": "Security and operational readiness",
            "headline": f"All {len(readiness['controls'])} blocking controls and "
                        f"{len(readiness['approvals'])} executive approvals are in place"
                        if ctx["controls_pass"] and ctx["approvals_pass"]
                        else f"{n_controls}/{len(readiness['controls'])} controls pass; readiness is incomplete",
            **_render_readiness(readiness)
        },

        {
            "id": "risks",
            "title": "Risk register",
            "headline": f"No risk is open: {sum(r['status'] in ('MITIGATED', 'CLOSED') for r in risks)} of "
                        f"{len(risks)} are mitigated and the rest are monitored against defined triggers"
                        if ctx["risks_ready"] else "Open risks remain and block approval",
            **_render_risks(risks)
        },

        {
            "id": "deployment",
            "title": "Deployment plan and rollout boundary",
            "headline": "Wave 1 is bounded by cohort, claim ceiling, duration and a feature flag "
                        "that falls back to the manual workflow",

            **_render_deployment(deployment)
        }
    ]

    return {
        'errors': [], 'sections': sections, 'sources': sources
    }