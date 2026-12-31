from __future__ import annotations
from pathlib import Path
from typing import Any
from problem_value import (
    claim_sections, html_table, load_json, md_table, stat_tile
)


SOURCE_FILE = "team_decisions.json"
OWNED_SECTIONS = {'forward_deployed_team', 'decision_rights'}
REQUIRED_ROLES = {
    "Technical Deployment Lead", "Forward Deployed Engineer", "AI Engineer",
    "Platform Engineer", "Security Engineer", "Product Partner",
    "Claims Subject-Matter Expert"
}

REQUIRED_DECISIONS = {
    'Business outcome and rollout scope', 'Architecture and technical exceptions',
    'Security risk acceptance', 'Protected claim action',
    'Go-live or rollback', 'Productization investment'
}


def validate(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    team = doc.get('forward_deployed_team', [])
    roles = [item.get('role') for item in team]
    if set(roles) != REQUIRED_ROLES or len(roles) != len(set(roles)):
        errors.append("Forward deployed team must contain seven unique required roles")
    for member in team:
        if not member.get('name') or not member.get('accountability'):
            errors.append(f"{member.get('role')} needs a named person and accountability")
        try:
            if float(member.get("allocation_fte", 0)) <= 0:
                errors.append(f"{member.get('role')} needs a positive allocation")

        except (TypeError, ValueError):
            errors.append(f"{member.get('role')} has an invalid allocation")


    decisions = doc.get('decision_rights', [])
    names = [item.get('decision') for item in decisions]

    if set(names) != REQUIRED_DECISIONS or len(names) != len(set(names)):
        errors.append('Decision rights must cover six unique enterprise decisions')

    for decision in decisions:
        if not decision.get('responsible') or not decision.get('accountable'):
            errors.append(f"{decision.get('decision')} needs responsible and accountable ownership")
    return errors



def _render(doc: dict[str, Any]) -> dict[str, str]:
    team, decisions = doc['forward_deployed_team'], doc['decision_rights']
    total_fte = sum(float(m['allocation_fte']) for m in team)
    team_rows = [
        [
            m['role'], m['name'],
            m['accountability'],
            f"{float(m['allocation_fte']):.1f}"
        ] for m in team
    ]

    raci_rows = [
        [
            d['decision'], ", ".join(d['responsible']),
            d['accountable'], ", ".join(d.get("consulted", [])) or "-", ", ".join(d.get("informed", [])) or "-"
        ] for d in decisions
    ]

    team_head = [
        "Role",
        "Named owner",
        "Accountability",
        "FTE"
    ]

    raci_head = [
        "Decision",
        "Responsible",
        "Accountable",
        "Consulted",
        "Informed"
    ]

    md = "\n\n".join(
        [
            f"### Forward deployed team ({total_fte:.1f} FTE)\n\n" + md_table(team_head, team_rows, right=(3,)),
            "### Decision rights (RACI)\n\n" + md_table(raci_head, raci_rows),
        ]
    )

    html = "".join(
        [
            '<div class = "tiles small">',
            stat_tile("Team roles", len(team), "All with a named owner"),
            stat_tile("Total allocation", f"{total_fte:.2f} FTE"),
            stat_tile("Decision with one accountable owner", len(decisions)), "</div>",
            "<h3>Forward deployed team</h3>", html_table(team_head, team_rows, right=(3,)),
            "<h3>Decision rights (RACI)</h3>", html_table(raci_head, raci_rows, cls="raci")
        ]
    )

    return {
        "md": md, "html": html
    }


def build(data_dir: Path, ctx: dict[str, Any]) -> dict[str, Any]:
    try:
        doc = load_json(data_dir / SOURCE_FILE)
    except ValueError as exc:
        return {
            'errors': [str(exc)],
            'sections': [],
            'sources': [SOURCE_FILE]
        }

    errors: list[str] = []
    claim_sections(doc, SOURCE_FILE, OWNED_SECTIONS, ctx, errors)
    errors += validate(doc)

    if errors:
        return {
            'errors': errors,
            'sections': [],
            'sources': [SOURCE_FILE]
        }

    ctx['team'], ctx['decision_rights'] = doc['forward_deployed_team'], doc['decision_rights']
    section = {
        "id": "team", "title": "Forward deployed team and decisions rights",
        "headline": "Seven named roles and six single-accountable decision remove ambiguity "
                    "at gp-live and rollback",
        **_render(doc)
    }


    return {
        'errors': [], 'sections': [section], 'sources': [SOURCE_FILE]
    }