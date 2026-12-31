from __future__ import annotations

import argparse, csv, html, json, logging, sys
from datetime import datetime, timezone
from typing import Any
from pathlib import Path
from dataclasses import dataclass, field


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger('lab03_validator')
ROOT = Path(__file__).resolve().parent

REQUIRED_SECTIONS: tuple[str, ...] = (
    'engagement', 'problem', 'decision_contract', 'ai_fit',
    'data_readiness', 'pilot', 'governance', 'risks',
    'discovery_exit_criteria', 'recommendation'
)

REQUIRED_OWNER_ROLES: frozenset[str] = frozenset(
    {
        'business_owner', 'user_representative',
        'data_owner', 'technical_owner',
        'security_approver'
    }
)

REQUIRED_METRICS: frozenset[str] = frozenset(
    {
        'median_intake_to_assignment_hours', 'intake_rework_rate_percent',
        'citation_completeness_percent', 'human_approval_rate_percent',
        'weekly_active_adjusters_percent'
    }
)

PLACEHOLDER_TOKENS: tuple[str, ...] = ('todo', 'tbd', 'placeholder', 'fixme')

@dataclass
class MetricSpec:
    """Validated specification for a value hypothesis KPI."""
    metric_id: str
    metric_name: str
    baseline: float
    target: float
    direction: str
    unit: str
    source: str
    owner: str
    decision_use: str

    @property
    def delta_display(self) -> str:
        diff = self.target - self.baseline

        if self.direction == 'equal':
            return "0 (Invariant)"

        sign = "+" if diff > 0 else ""
        if self.unit == 'percent':
            return f"{sign}{diff:g} pp"
        return f"{sign}{diff:g} {self.unit}"

    @property
    def baseline_display(self) -> str:
        return f"{self.baseline:g}%" if self.unit == "percent" else f"{self.baseline:g}{self.unit}"

    @property
    def target_display(self) -> str:
        return f"{self.target:g}%" if self.unit == "percent" else f"{self.target:g} {self.unit}"


@dataclass
class ValidationReport:
    """Encapsulates validation findings, parsed artifacts, and executive metadata."""
    brief: dict[str, Any]
    metrics: list[MetricSpec] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    timestamp: str = field(default_factory=lambda: datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))

    @property
    def passed(self) -> bool:
        return len(self.errors) == 0

def is_incomplete(value: Any) -> bool:
    """Recursively verify that strings, lists, and dicts contain substantive, no-placeholder data."""
    if value is None:
        return True
    if isinstance(value, str):
        cleaned = value.strip().lower()
        return not cleaned or any(token in cleaned for token in PLACEHOLDER_TOKENS)
    if isinstance(value, list):
        return len(value) == 0 or any(is_incomplete(item) for item in value)
    if isinstance(value, dict):
        return len(value) == 0 or any(is_incomplete(val) for val in value.values())
    return False


def load_inputs(brief_path: Path, csv_path: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Load and parse JSON discovery brief and CSV value hypothesis files safely."""
    if not brief_path.exists():
        raise FileNotFoundError(f"Discovery Brief Not Found: {brief_path}")
    if not csv_path.exists():
        raise FileNotFoundError(f'Value Hypothesis CSV Not Found: {csv_path}')


    with brief_path.open(encoding="utf-8") as f:
        brief = json.load(f)

    with csv_path.open(newline="", encoding='utf-8') as f:
        rows = list(csv.DictReader(f))
    return brief, rows

def validate_artifacts(brief: dict[str, Any], rows: list[dict[str, str]]) -> ValidationReport:
    """Run comprehensive structural, governance, and quantitative KPI checks."""
    report = ValidationReport(brief=brief)

    # 1. section completeness check
    for section in REQUIRED_SECTIONS:
        if section not in brief or is_incomplete(brief[section]):
            report.errors.append(f"Discovery Section is Incomplete or Missing: '{section}'")

    # 2. governance & human-in-the-loop controls
    governance = brief.get('governance', {})
    owners = governance.get('owners', {})
    missing_roles = REQUIRED_OWNER_ROLES - set(owners.keys())
    extra_roles = set(owners.keys()) - REQUIRED_OWNER_ROLES

    if missing_roles or extra_roles:
        report.errors.append(
            f"Governance Owners Mismatch. Missing: {sorted(missing_roles) or 'None'}, "
            f"Unexpected: {sorted(extra_roles) or 'None'}"
        )

    approval = governance.get('human_approval', {})

    if approval.get('required') is not True:
        report.errors.append(
            "Human Approval Must Remain Strictly Required (required: true)"
        )

    protected_text = " ".join(approval.get('protected_actions', [])).lower()
    if "approve or deny" not in protected_text or "payment" not in protected_text:
        report.errors.append(
            "Protected Claim Decisions ('approve or deny') and 'payment' must remain human-controlled"
        )


    # 3. KPI / Value Hypothesis Validation
    seen_ids: set[str] = set()

    for idx, row in enumerate(rows, start=1):
        m_id = row.get("metric_id", "").strip()

        if not m_id:
            report.errors.append(
                f"Row {idx}: Missing 'metric_id'"
            )
            continue
        if m_id in seen_ids:
            report.errors.append(
                f"Duplicate metric_id detected: '{m_id}'"
            )
        seen_ids.add(m_id)

        try:
            baseline = float(row['baseline'])
            target = float(row['target'])
        except (KeyError, ValueError, TypeError):
            report.errors.append(
                f"{m_id}: Baseline and Target Must be Valid Numeric Values"
            )
            continue

        direction = row.get("direction", "").strip().lower()

        if direction == 'lower' and target >= baseline:
            report.errors.append(
                f"{m_id}: target ({target}) Must be Strictly Higher Than Baseline ({baseline})"
            )
        elif direction == 'equal' and target != baseline:
            report.errors.append(
                f"{m_id}: target ({target}) Must Equal Baseline ({baseline})"
            )
        elif direction not in {'lower', 'higher', 'equal'}:
            report.errors.append(
                f"{m_id}: Invalid Direction '{direction}' (expected lower, higher, or equal)"
            )

        if m_id == "human_approval_rate_percent" and (baseline != 100.0 or target != 100.0):
            report.errors.append(
                'Human Approval Baseline and Target Both be Exactly 100 Percent'
            )

        report.metrics.append(
            MetricSpec(
                metric_id=m_id, metric_name=row.get('metric_name', m_id).strip(),
                baseline=baseline, target=target, direction=direction,
                unit=row.get("unit", "").strip(),
                source=row.get("source", "").strip(),
                owner=row.get("owner", "").strip(),
                decision_use=row.get('decision_use', "").strip()
            )
        )


    if seen_ids != REQUIRED_METRICS:
        missing_m = sorted(REQUIRED_METRICS - seen_ids)
        report.errors.append(
            f"Value Hypothesis Must Contain All Five Required Metrics (missing: {missing_m})"
        )

    return report

def render_markdown_report(report: ValidationReport) -> str:
    b = report.brief
    eng = b['engagement']
    prob = b['problem']
    dc = b['decision_contract']
    ai_fit = b['ai_fit']
    dr = b['data_readiness']
    pilot = b['pilot']
    gov = b['governance']
    rec = b['recommendation']

    status_badge = "PASSED - READY FOR GATED PILOT" if report.passed else f"FAILED - {len(report.errors)} ISSUE(S)"
    met_criteria = sum(1 for c in b["discovery_exit_criteria"] if c.get("status") == "met")
    total_criteria = len(b['discovery_exit_criteria'])
    lines: list[str] = [
        f"# {eng['customer']}: {eng['initiative']}",
        f"**Executive Discovery & AI Value Hypothesis Validation Memo** | `{eng['lab_id'].upper()}` | Decision Date: **{eng['decision_date']}** | Prepared By: ** {eng['prepared_by']}**",
        "",
        "---",
        "",
        "## 1. Executive Summary & Governing Recommendation",
        "",
        f"> **Governing Thesis (`{rec['decision'].upper()}` | Validation Status: `{status_badge}`):** {rec['rationale']}",
        "",
        "* **Core Operational Bottleneck:** Licensed Claims Adjusters Currently Experience an **18-hour Median Intake-to-assignment Cycle**, a **22% Intake Rework Rate**, and Only **71% Audit Citation Completeness** Due to Fragmented Evidence Across Email, Scans, Policy Systems, and The Core Claims Platform.",
        f"* **Bounded Pilot Architecture:** Deploy a Human-in-the-loop Intake Assistant Across ** {pilot['teams']} teams** for **{pilot['duration_weeks']} weeks** (capped at ** {pilot['maximum_claims']:,} claims**), Restricted Strictly to Recommending *request evidence*, *continue review*, ot *escalate*.",
        f"* **Hard Governance & Safety Guardrails:** **100% human approval** is enforced for all protected actions (claim approval/denial, payment/reserve changes, external communications, and system-of-record updates). Currently, **{met_criteria} of {total_criteria}** discovery exit criteria are met; **3 pre-pilot prerequisites** must close prior to launch.",
        "",
        "---",
        "",
        "## 2. Value Hypothesis & Target KPI Impact",
        "",
        "The Pilot is Governed by Five Quantitative Metrics Linked Directly to Scale-gate and Safety-stop Decisions:",
        "",
        "| KPI Metric | Baseline | Pilot Target | Net Shift | Governance Gate | Measurement Source | Accountable Owner |",
        "| :--- | :---: | :---: | :---: | :---: |:---: | :--- |",
    ]

    for m in report.metrics:
        lines.append(
            f"| **{m.metric_name}** | {m.baseline_display} | **{m.target_display}** | `{m.delta_display}` | {m.decision_use} | {m.source} | {m.owner} |"
        )

    lines.extend(
        [
            "",
            "---",
            "",
            "## 3. Problem Diagnosis, AI Fit & Decision Contract",
            "",
            "### Current_State Friction vs. Target Decision Contract",
            f"* **Problem Statement:** {prob['problem_statement']}",
            f"* **Primary User & Business Owner:** {prob['primary_user']} (User) | {prob['business_owner']} (Sponsor)",
            f"* **Assistant Action:** {dc['assistant_action']}",
            f"* **Human Authority:** {dc['human_authority']}",
            "",
            "### Why GenAI Is Fit-For-Purpose (and Where Deterministic Rules Apply)",
            "* **AI-Appropriate Scope:**",
        ]
    )

    for r in ai_fit["reasons"]:
        lines.append(
            f"  * {r}"
        )

    lines.append(
        "* **Deterministic Complements (Non-AI):**"
    )

    for d in ai_fit["deterministic_alternatives"]:
        lines.append(f"  * {d}")

    lines.extend(
        [
            "",
            "---",
            "",
            "## 4. Data Readiness & Pre-pilot Remediation",
            "",
            "| Data Source | Owner | Readiness Status | Required Remediation / Constraint |",
            "| :--- | :--- | :--- | :--- |",
        ]
    )

    for src in dr['sources']:
        status_label = src['readiness'].replace("_", " ").upper()
        lines.append(f"| **{src['name']}** | {src['owner']} | `{status_label}` | {src['constraint']} |")

    lines.extend(
        [
            "",
            "### Mandatory Pre-pilot Prerequisites (Gating Launch)",

        ]
    )

    for idx, pre in enumerate(rec['prerequisites'], start=1):
        lines.append(f"{idx}. **{pre}**")

    lines.extend(
        [
            "",
            "---",
            "## 5. Plot Operating Boundaries & Governance Matrix",
            "",
            "| Dimension | Include / Permitted in Pilot | Strictly Excluded / Human-Controlled |",
            "| :--- | :--- | :--- |",
            f"| **Workflow Actions** | {'  •  '.join(pilot['included_actions'])} | {'  •  '.join(pilot['excluded_actions'])} |",
            f"| **Scope & Guardrails** | {pilot['duration_weeks']} Weeks • {pilot['teams']} Teams • Max {pilot['maximum_claims']:,} Claims | Zero Autonomous Approvals, Payments, Reserves, or External Comms |",
            "",
            "### Five-Pillar Accountability Model",
            "",
            "| Governance Role | Designated Leader | Primary Mandate |",
            "| :--- | :--- | :--- |",
            f"| **Business Owner** | {gov['owners']['business_owner']} | Owns Problem Definition, Baseline KPIs, Pilot Scope, and Scale Gate |",
            f"| **User Representative** | {gov['owners']['user_representative']} | Validates Adjuster Workflow Fit, Rework Quality, and Override Telemetry |",
            f"| **Data Owner** | {gov['owners']['data_owner']} | Owns Source Readiness, Policy-version Normalization, and Eval Dataset |",
            f"| **Technical Owner** | {gov['owners']['technical_owner']} | Owns FDE Architecture, Stratified Sampling, and Retrieval Accuracy |",
            f"| **Security Approver** | {gov['owners']['security_approver']} | Enforces PII Boundary, Redaction Controls, and End-to-end Audit Logs |",
            "",
            "---",
            "",
            "## 6. Key Risks, Mitigations & Discovery Exit Gate",
            "",
            "## Risk Register & Control Mitigations",
            "",
            "| Risk Scenario | Owner | Mitigation Control |",
            "| :--- | :--- | :--- |",
        ]
    )

    for r in b['risks']:
        lines.append(
            f"| **{r['risk']}** | {r['owner']} | {r['mitigation']} |"
        )

    lines.extend(
        [
            "",
            "### Discovery Exit Criteria Scorecard",
            "",
            "| Exit Criterion | Owner | Status |",
            "| :--- | :--- | :--- |"
        ]
    )

    for c in b['discovery_exit_criteria']:
        c_stat = "MET" if c['status'] == "met" else "PENDING"
        lines.append(f"| {c['criterion']} | {c['owner']} | `{c_stat}` |")

    lines.extend(
        [
            "",
            "---",
            f"*Generated Automatically By Lab 03 Validation Engine • {report.timestamp}*",
        ]
    )

    return "\n".join(lines) + "\n"



def render_html_report(report: ValidationReport) -> str:
    b = report.brief
    eng = b['engagement']
    prob = b['problem']
    dc = b['decision_contract']
    ai_fit = b['ai_fit']
    dr = b['data_readiness']
    pilot = b['pilot']
    gov = b['governance']
    rec = b['recommendation']
    esc = html.escape
    met_criteria = sum(1 for c in b['discovery_exit_criteria'] if c.get('status') == "met")
    total_criteria = len(b['discovery_exit_criteria'])
    status_text = "VALIDATION PASSED" if report.passed else f"VALIDATION FAILED ({len(report.errors)})"
    status_class = 'badge-pass' if report.passed else "badge-fail"
    kpi_cards_html = ""

    for m in report.metrics:
        gate_class = "gate-safety" if "safety" in m.decision_use.lower() else ('gate-scale' if 'scale' in m.decision_use.lower() else 'gate-adopt')
        kpi_cards_html += f"""
        <div class="kpi-card">
            <div class="kpi-gate {gate_class}">{esc(m.decision_use)}</div>
            <div class="kpi-title">{esc(m.metric_name)}</div>
            <div class="kpi-numbers">
                <span class="kpi-base">{esc(m.baseline_display)}</span>
                <span class="kpi-arrow">&rarr;</span>
                <span class="kpi-target">{esc(m.target_display)}</span>
            </div>
            <div class="kpi-delta">{esc(m.delta_display)}</div>
            <div class="kpi-meta">{esc(m.source)} &bull; {esc(m.owner)}</div>
        </div>
        """

    data_rows_html = ""
    for src in dr['sources']:
        r_raw = src['readiness'].lower()
        r_class = "pill-red" if r_raw == "not_ready" else "pill-amber"
        r_label = r_raw.replace("_", " ").upper()
        data_rows_html += f"""
        <tr>
            <td><strong>{esc(src['name'])}</strong></td>
            <td>{esc(src['owner'])}</td>
            <td><span class="pill {r_class}">{esc(r_label)}</span></td>
            <td>{esc(src['constraint'])}</td>
        </tr>
        """

    risk_rows_html = ""
    for r in b['risks']:
        risk_rows_html += f"""
        <tr>
            <td><strong>{esc(r['risk'])}</strong></td>
            <td>{esc(r['owner'])}</td>
            <td>{esc(r['mitigation'])}</td>
        </tr>
        """


    exit_rows_html = ""
    for c in b['discovery_exit_criteria']:
        is_met = c['status'].lower() == "met"
        pill_cls = "pill-green" if is_met else "pill-amber"
        exit_rows_html += f"""
        <tr>
            <td>{esc(c['criterion'])}</td>
            <td>{esc(c['owner'])}</td>
            <td><span class='pill {pill_cls}'>{esc(c['status'].upper())}</span></td>
        </tr>
        """


    prereq_items = "".join(f'<li>{esc(p)}</li>' for p in rec['prerequisites'])
    ai_reasons = "".join(f'<li>{esc(r)}</li>' for r in ai_fit['reasons'])
    det_alts = "".join(f'<li>{esc(d)}</li>' for d in ai_fit['deterministic_alternatives'])
    inc_actions = "".join(f'<li>{esc(a)}</li>' for a in pilot['included_actions'])
    exc_actions = "".join(f'<li>{esc(a)}</li>' for a in pilot['excluded_actions'])
    sec_constraints = "".join(f'<li>{esc(s)}</li>' for s in dr['security_constraints'])


    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset='UTF-8'>
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(eng['customer'])} - {esc(eng['initiative'])} | Executive Discovery Brief</title>
<style>
    :root {{
    --navy-900: #051c2c;
    --navy-800: #0a2e46;
    --blue-600: #0070c0;
    --blue-100: #e6f1fa;
    --slate-900: #111827;
    --slate-700: #374151;
    --slate-500: #6b7280;
    --slate-200: #e5e7eb;
    --slate-50: #f8fafc;
    --green-700: #065f46;
    --green-100: #d1fae5;
    --amber-800: #92400e;
    --amber-100: #fef3c7;
    --red-800: #991b1b;
    --red-100: #fee2e2;}}
    
* {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: "Helvetica Neue", Helvetica, Arial, sans-serif;
    color: var(--slate-900);
    background: #f1f5f9;
    line-height: 1.5;
    padding: 28px 16px;
  }}
  .page {{
    max-width: 1120px;
    margin: 0 auto;
    background: #ffffff;
    box-shadow: 0 10px 30px rgba(5, 28, 44, 0.08);
    border-top: 6px solid var(--navy-900);
    padding: 40px 48px;
  }}
  header {{
    display: flex;
    justify-content: space-between;
    align-items: flex-start;
    border-bottom: 2px solid var(--navy-900);
    padding-bottom: 20px;
    margin-bottom: 24px;
    gap: 20px;
  }}
  .eyebrow {{
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 1.4px;
    text-transform: uppercase;
    color: var(--blue-600);
    margin-bottom: 6px;
  }}
  h1 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 28px;
    font-weight: 700;
    color: var(--navy-900);
    line-height: 1.2;
  }}
  .subtitle {{
    font-size: 14px;
    color: var(--slate-500);
    margin-top: 6px;
  }}
  .header-meta {{
    text-align: right;
    font-size: 12px;
    color: var(--slate-700);
    min-width: 220px;
  }}
  .badge {{
    display: inline-block;
    padding: 5px 10px;
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.8px;
    border-radius: 3px;
    margin-bottom: 8px;
  }}
  .badge-pass {{ background: var(--green-100); color: var(--green-700); border: 1px solid #a7f3d0; }}
  .badge-fail {{ background: var(--red-100); color: var(--red-800); border: 1px solid #fecaca; }}
  .action-title {{
    background: var(--navy-900);
    color: #ffffff;
    padding: 18px 24px;
    margin-bottom: 28px;
    border-left: 5px solid var(--blue-600);
  }}
  .action-title .label {{
    font-size: 11px;
    text-transform: uppercase;
    letter-spacing: 1.2px;
    color: #93c5fd;
    font-weight: 700;
    margin-bottom: 4px;
  }}
  .action-title p {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 16px;
    line-height: 1.45;
  }}
  h2 {{
    font-family: Georgia, "Times New Roman", serif;
    font-size: 18px;
    color: var(--navy-900);
    border-bottom: 1px solid var(--slate-200);
    padding-bottom: 6px;
    margin: 28px 0 14px 0;
  }}
  .kpi-grid {{
    display: grid;
    grid-template-columns: repeat(5, 1fr);
    gap: 12px;
    margin-bottom: 24px;
  }}
  .kpi-card {{
    background: var(--slate-50);
    border: 1px solid var(--slate-200);
    border-top: 3px solid var(--navy-800);
    padding: 14px 12px;
  }}
  .kpi-gate {{
    font-size: 10px;
    font-weight: 700;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    padding: 2px 6px;
    display: inline-block;
    border-radius: 2px;
    margin-bottom: 8px;
  }}
  .gate-scale {{ background: var(--blue-100); color: var(--navy-800); }}
  .gate-safety {{ background: var(--red-100); color: var(--red-800); }}
  .gate-adopt {{ background: var(--green-100); color: var(--green-700); }}
  .kpi-title {{
    font-size: 12px;
    font-weight: 700;
    color: var(--slate-900);
    min-height: 34px;
    margin-bottom: 8px;
  }}
  .kpi-numbers {{
    font-size: 18px;
    font-weight: 700;
    color: var(--navy-900);
  }}
  .kpi-base {{ color: var(--slate-500); font-weight: 400; font-size: 15px; }}
  .kpi-arrow {{ color: var(--blue-600); margin: 0 4px; }}
  .kpi-delta {{
    font-size: 12px;
    font-weight: 700;
    color: var(--blue-600);
    margin-top: 2px;
  }}
  .kpi-meta {{
    font-size: 11px;
    color: var(--slate-500);
    margin-top: 8px;
    border-top: 1px solid var(--slate-200);
    padding-top: 6px;
  }}
  .two-col {{
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 24px;
    margin-bottom: 16px;
  }}
  .panel {{
    background: var(--slate-50);
    border: 1px solid var(--slate-200);
    padding: 16px 20px;
  }}
  .panel h3 {{
    font-size: 13px;
    text-transform: uppercase;
    letter-spacing: 0.8px;
    color: var(--navy-800);
    margin-bottom: 10px;
  }}
  .panel ul, .panel ol {{
    padding-left: 18px;
    font-size: 13px;
    color: var(--slate-700);
  }}
  .panel li {{ margin-bottom: 6px; }}
  .contract-strip {{
    display: grid;
    grid-template-columns: repeat(4, 1fr);
    gap: 12px;
    background: var(--blue-100);
    border: 1px solid #bfdbfe;
    padding: 14px 16px;
    margin-bottom: 18px;
    font-size: 12.5px;
  }}
  .contract-strip strong {{
    display: block;
    font-size: 10.5px;
    text-transform: uppercase;
    letter-spacing: 0.7px;
    color: var(--navy-800);
    margin-bottom: 4px;
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    font-size: 13px;
    margin-bottom: 18px;
  }}
  th {{
    background: var(--navy-900);
    color: #ffffff;
    text-align: left;
    padding: 9px 12px;
    font-size: 11.5px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
  }}
  td {{
    padding: 9px 12px;
    border-bottom: 1px solid var(--slate-200);
    vertical-align: top;
    color: var(--slate-700);
  }}
  tr:nth-child(even) td {{ background: var(--slate-50); }}
  .pill {{
    display: inline-block;
    padding: 2px 8px;
    font-size: 10.5px;
    font-weight: 700;
    border-radius: 3px;
    white-space: nowrap;
  }}
  .pill-green {{ background: var(--green-100); color: var(--green-700); }}
  .pill-amber {{ background: var(--amber-100); color: var(--amber-800); }}
  .pill-red {{ background: var(--red-100); color: var(--red-800); }}
  footer {{
    margin-top: 32px;
    padding-top: 14px;
    border-top: 1px solid var(--slate-200);
    display: flex;
    justify-content: space-between;
    font-size: 11.5px;
    color: var(--slate-500);
  }}
  @media (max-width: 900px) {{
    .kpi-grid {{ grid-template-columns: repeat(2, 1fr); }}
    .two-col, .contract-strip {{ grid-template-columns: 1fr; }}
    .page {{ padding: 24px; }}
  }}
</style>
</head>
<body>
<div class="page">
  <header>
    <div>
      <div class="eyebrow">Executive Discovery &amp; Value Hypothesis Brief &bull; {esc(eng['lab_id'].upper())}</div>
      <h1>{esc(eng['customer'])}: {esc(eng['initiative'])}</h1>
      <div class="subtitle">{esc(prob['problem_statement'])}</div>
    </div>
    <div class="header-meta">
      <div class="badge {status_class}">{esc(status_text)}</div>
      <div><strong>Decision Date:</strong> {esc(eng['decision_date'])}</div>
      <div><strong>Prepared By:</strong> {esc(eng['prepared_by'])}</div>
      <div><strong>Exit Readiness:</strong> {met_criteria}/{total_criteria} Criteria Met</div>
    </div>
  </header>

  <div class="action-title">
    <div class="label">Governing Recommendation &mdash; {esc(rec['decision'].upper())}</div>
    <p>{esc(rec['rationale'])}</p>
  </div>

  <h2>1. Quantitative Value Hypothesis &amp; Gate Targets</h2>
  <div class="kpi-grid">
    {kpi_cards_html}
  </div>

  <h2>2. Decision Contract &amp; AI Fit-for-Purpose Assessment</h2>
  <div class="contract-strip">
    <div><strong>Primary User</strong>{esc(dc['user'])}</div>
    <div><strong>Target Decision</strong>{esc(dc['decision'])}</div>
    <div><strong>AI Assistant Action</strong>{esc(dc['assistant_action'])}</div>
    <div><strong>Human Authority</strong>{esc(dc['human_authority'])}</div>
  </div>
  <div class="two-col">
    <div class="panel">
      <h3>Why GenAI Is Appropriate</h3>
      <ul>{ai_reasons}</ul>
    </div>
    <div class="panel">
      <h3>Deterministic Complements (Rule-Based)</h3>
      <ul>{det_alts}</ul>
    </div>
  </div>

  <h2>3. Data Readiness &amp; Pre-Pilot Launch Prerequisites</h2>
  <table>
    <thead>
      <tr>
        <th style="width:20%;">Data Source</th>
        <th style="width:20%;">Accountable Owner</th>
        <th style="width:15%;">Readiness</th>
        <th style="width:45%;">Constraint &amp; Remediation Action</th>
      </tr>
    </thead>
    <tbody>
      {data_rows_html}
    </tbody>
  </table>
  <div class="two-col">
    <div class="panel">
      <h3>Mandatory Pre-Pilot Prerequisites</h3>
      <ol>{prereq_items}</ol>
    </div>
    <div class="panel">
      <h3>Security &amp; Data Boundary Controls</h3>
      <ul>{sec_constraints}</ul>
    </div>
  </div>

  <h2>4. Bounded Pilot Design &amp; Governance Accountability</h2>
  <div class="two-col">
    <div class="panel">
      <h3>Included Pilot Scope ({pilot['duration_weeks']} Weeks &bull; {pilot['teams']} Teams &bull; Max {pilot['maximum_claims']:,} Claims)</h3>
      <ul>{inc_actions}</ul>
    </div>
    <div class="panel">
      <h3>Strictly Excluded (100% Human-Controlled)</h3>
      <ul>{exc_actions}</ul>
    </div>
  </div>
  <table>
    <thead>
      <tr>
        <th style="width:22%;">Governance Role</th>
        <th style="width:28%;">Designated Owner</th>
        <th style="width:50%;">Core Oversight Responsibility</th>
      </tr>
    </thead>
    <tbody>
      <tr><td><strong>Business Owner</strong></td><td>{esc(gov['owners']['business_owner'])}</td><td>Problem definition, baseline KPIs, pilot scope, and scale gate sign-off</td></tr>
      <tr><td><strong>User Representative</strong></td><td>{esc(gov['owners']['user_representative'])}</td><td>Adjuster workflow alignment, rework audit, and override review</td></tr>
      <tr><td><strong>Data Owner</strong></td><td>{esc(gov['owners']['data_owner'])}</td><td>Source inventory, policy version normalization, and evaluation dataset</td></tr>
      <tr><td><strong>Technical Owner</strong></td><td>{esc(gov['owners']['technical_owner'])}</td><td>FDE system architecture, stratified sampling, and retrieval performance</td></tr>
      <tr><td><strong>Security Approver</strong></td><td>{esc(gov['owners']['security_approver'])}</td><td>Approved PII hosting boundary, redaction validation, and audit logs</td></tr>
    </tbody>
  </table>

  <h2>5. Risk Mitigation Matrix &amp; Discovery Exit Gate</h2>
  <div class="two-col">
    <div>
      <table>
        <thead>
          <tr>
            <th>Key Risk</th>
            <th>Owner</th>
            <th>Mitigation Control</th>
          </tr>
        </thead>
        <tbody>
          {risk_rows_html}
        </tbody>
      </table>
    </div>
    <div>
      <table>
        <thead>
          <tr>
            <th>Discovery Exit Criterion</th>
            <th>Owner</th>
            <th>Status</th>
          </tr>
        </thead>
        <tbody>
          {exit_rows_html}
        </tbody>
      </table>
    </div>
  </div>

  <footer>
    <span>{esc(eng['customer'])} &bull; Confidential Discovery Assessment</span>
    <span>Generated by Lab 03 Validation Engine &bull; {esc(report.timestamp)}</span>
  </footer>
</div>
</body>
</html>
"""


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Validate Lab 03 Discovery Brief and Generate Executive Reports.')
    parser.add_argument("--brief", type=Path, default=ROOT / "discovery_brief.json", help="Path to discovery_brief.json")
    parser.add_argument("--csv", type=Path, default=ROOT / "value_hypothesis.csv", help="Path to value_hypothesis.csv")
    parser.add_argument("--out-dir", type=Path, default=ROOT / "output", help='Discovery to write HTML and Markdown Reports')
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        brief, rows = load_inputs(args.brief, args.csv)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        logger.error('Failed to Load Input Artifacts: %s', exc)
        return 2

    report = validate_artifacts(brief, rows)

    if not report.passed:
        logger.error('Lab 03 FAILED - %d Issue(s) Identified:', len(report.errors))
        for err in report.errors:
            logger.error("   - %s", err)

        return 1

    args.out_dir.mkdir(parents=True, exist_ok=True)
    md_path = args.out_dir / "lab03_executive_report.md"
    html_path = args.out_dir / "lab03_executive_report.html"
    md_path.write_text(render_markdown_report(report), encoding='utf-8')
    html_path.write_text(render_html_report(report), encoding='utf-8')


    logger.info("LAB 03 PASSED")
    logger.info("- Recommendation: %s", brief['recommendation']['decision'].upper())
    logger.info("- Metrics Validate: %d", len(report.metrics))
    logger.info("- Risks Evaluated: %d", len(brief['risks']))
    logger.info(
        "- Pilot Scope: %d Weeks, %d Teams, %d Claims Max",
        brief['pilot']['duration_weeks'],
        brief['pilot']['teams'],
        brief['pilot']['maximum_claims']
    )

    logger.info("- Human Approval For Protected Actions: 100%%")
    logger.info("- Reports Written to: %s and %s", html_path.name, md_path.name)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())