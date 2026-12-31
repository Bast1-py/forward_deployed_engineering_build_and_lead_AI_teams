from __future__ import annotations
from pathlib import Path
from typing import Any
from problem_value import (
    Raw, callout, claim_sections, esc, evaluate_gates, gates_html, gates_md, html_list, html_table,
    load_json, md_bullets, md_table, stat_tile
)

SOURCE_FILE = "architecture_approval.json"
OWNED_SECTIONS = {"architecture", "evaluation_and_human_approval"}
REQUIRED_COMPONENT_TYPES = {
    "human_interface",
    "probabilistic_ai",
    "deterministic_control",
    "protected_action"
}

TYPE_LABELS = {
    'human_interface': 'Human interface', 'probabilistic_ai': 'Probabilistic AI',
    'deterministic_control': 'Deterministic control', 'protected_action': 'Protected action'
}


def validate(doc: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    architecture = doc.get('architecture') or {}
    components = architecture.get('components', [])
    if not REQUIRED_COMPONENT_TYPES <= {item.get('type') for item in components}:
        errors.append("Architecture must separate human, probabilistic, deterministic, and protected-action components")


    if len(architecture.get("trust_boundaries", [])) < 4:
        errors.append("Architecture needs at least four explicit trust boundaries")
    workflow = architecture.get('workflow', [])

    try:
        approval = next(i for i, s in enumerate(workflow) if 'explicit licensed-adjuster approval' in s)
        execution = next(i for i, s in enumerate(workflow) if s.startswith('Execute'))
        audit = next(i for i, s in enumerate(workflow) if s.startswith('Write identity'))

        if not approval < execution < audit:
            errors.append('Workflow must approve before execution and audit the result')

    except StopIteration:
        errors.append('Workflow is missing approval, execution, or audit ordering')

    evaluation = doc.get('evaluation_and_human_approval') or {}
    gates = evaluation.get('release_gates', [])
    results = evaluation.get('latest_results', {})

    if len(evaluation.get('required_segments', [])) < 9:
        errors.append('Evaluation must cover representative and adversarial segments')

    if {item.get('metric') for item in gates} != set(results):
        errors.append('Every release gate needs a latest result and no ungoverned result')

    approval = evaluation.get('human_approval') or {}
    if approval.get('required') is not True or approval.get('role') != 'Licensed Claims Adjuster':
        errors.append('Licensed-adjuster approval must be mandatory')
    if len(approval.get('protected_actions', [])) < 3 or len(approval.get('approval_evidence', [])) < 5:
        errors.append('Protected actions and approval evidence are incomplete')
    return errors


def _render_architecture(arch: dict[str, Any]) -> dict[str, str]:
    components = arch['components']
    rows = [
        [
            c['name'], TYPE_LABELS.get(c['type'], c['type']),
            c['owner']
        ] for c in components
    ]

    flow = "".join(
        f'<div class="node n-{esc(c["type"])}"><em>{esc(TYPE_LABELS.get(c["type"], c["type"]))}</em>'
        f'<b>{esc(c["name"])}</b><small>{esc(c["owner"])}</small></div>' for c in components
    )

    legend = "".join(f'<span class="lg n-{t}">{esc(n)}</span>' for t, n in TYPE_LABELS.items())
    steps = "".join(
        f'<li class="{"gate" if "explicit licensed-adjuster approval" in s else ""}"><span>{i}</span><p>{esc(s)}</p></li>'
        for i, s in enumerate(arch['workflow'], 1)
    )


    md = "\n\n".join(
        [
            f"> {arch['principle']}",
            "### Components\n\n" + md_table(["Component", "Type", "Owner"], rows),
            "### Trust boundaries\n\n" + md_bullets(arch["trust_boundaries"]),
            "### Control workflow\n\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(arch["workflow"], 1))
        ]
    )

    html = "".join([
        callout(arch["principle"]),
        "<h3>Request path through the control layers</h3>", f'<div class="legend">{legend}</div>',
        f'<div class="flow">{flow}</div>',
        '<div class="grid two"><div><h3>Trust boundaries</h3>', html_list(arch["trust_boundaries"], "check"),
        f'</div><div><h3>Control workflow</h3><ol class="steps">{steps}</ol></div></div>',
    ])
    return {"md": md, "html": html}




def _render_evaluation(evaluation: dict[str, Any], gates: list[dict[str, Any]]) -> dict[str, str]:
    approval = evaluation['human_approval']
    passed = sum(g['passed'] for g in gates)
    chips = "".join(f'<span class="chip">{esc(s.replace("_", " "))}</span>' for s in evaluation['required_segments'])
    md = "\n\n".join(
        [
            f"**Evaluation dataset:** `{evaluation['evaluation_dataset']}` - {len(evaluation['required_segments'])} segments: "
            + ", ".join(evaluation['required_segments']),
            f"### Release gates ({passed} / {len(gates)} passed)\n\n" + gates_md(gates),
            f"### Human approval ({approval['role']})\n\n"
            "**Allowed recommendations:** " + ", ".join(approval['allowed_recommendations']) +
            "\n\n**Protected actions requiring approval:**\n\n" + md_bullets(approval['protected_actions']) +
            "\n\n**Approval evidence captured:**\n\n" + md_bullets(approval['approval_evidence'])
        ]
    )

    html = "".join(
        [
            '<div class="tiles small">',
            stat_tile("Release gates passed", f"{passed}/{len(gates)}"),
            stat_tile("Evaluation segments", len(evaluation['required_segments']), evaluation['evaluation_dataset']),
            stat_tile("Approver", approval['role']), "</div>",
            f'<div class="chips">{chips}</div>',
            "<h3>Release gates</h3>", gates_html(gates),
            '<div class="grid three"><div><h3>Allowed recommendations</h3>',
            html_list(approval['allowed_recommendations'], "check"),
            "</div><div><h3>Protected actions (human approval required)</h3>",
            html_list(approval["protected_actions"], 'guard'),
            "</div><div><h3>Approval evidence captured</h3>",
            html_list(approval['approval_evidence'], "check"), "</div></div>"
        ]
    )

    return {
        'md': md, 'html': html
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
            'errors': errors, 'sections': [], 'sources': [SOURCE_FILE]
        }

    evaluation = doc['evaluation_and_human_approval']
    try:
        gates = evaluate_gates(evaluation['release_gates'], evaluation['latest_results'])
    except (KeyError, TypeError, ValueError) as exc:
        return {'errors': [f"Release gate evaluation failed: {exc}"], "sections": [], 'sources': [SOURCE_FILE]}
    ctx['release_gates'] = gates

    passed = sum(g['passed'] for g in gates)
    sections = [
        {
            'id': 'evaluation', 'title': 'Evaluation and human approval',
            'headline': f"{passed} of {len(gates)} release gates pass, and every protected action "
                        "requires a licensed adjuster",
            **_render_evaluation(evaluation, gates)
        },

        {
            'id': 'architecture', 'title': 'Architecture and trust boundaries',
            'headline': 'Probabilistic AI only prepares the recommendation; deterministic services '
                        'enforce identity, approval, execution and audit',
            **_render_architecture(doc['architecture'])
        }
    ]

    return {
        'errors': [],
        'sections': sections,
        'sources': [SOURCE_FILE]
    }