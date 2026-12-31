from __future__ import annotations

import csv, argparse, html, json, os, sys, re
from collections import Counter
from datetime import datetime
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Any


CUSTOMER_NAME = 'Northstar Mutual'
DEPLOYMENT_NAME = 'Claims-Intake AI Deployment'

ROLES = (
    'fde_lead', 'ai_fde',
    'platform_fde', 'security_fde',
    'deployment_strategist', 'claims_owner',
    'adjuster_lead'
)

ROLE_LABELS = {
    'fde_lead': 'FDE Lead', 'ai_fde': 'AI FDE',
    'platform_fde': 'Platform FDE', 'security_fde': 'Security FDE',
    'deployment_strategist': 'Deployment Strategist',
    'claims_owner': 'Claims Owner', 'adjuster_lead': 'Adjuster Lead'
}

CUSTOMER_ROLES = {
    'claims_owner',
    'adjuster_lead'
}

RACI_CODES = (
    'R', 'A', 'C', 'I'
)

EXPECTED_WORK_ITEMS = 9

REQUIRED_CHAPTER_FIELDS = (
    'role_id', 'role_name', 'mission', 'primary_customer',
    'owned_outcomes', 'key_activities', 'decision_rights',
    'escalation_paths', 'success_metrics', 'out_of_scope'
)

PLACEHOLDER = re.compile(r"\b(todo|tbd|fixme|placeholder)\b", re.IGNORECASE)


# stage 1: data model
@dataclass
class Check:
    area: str
    name: str
    passed: bool
    detail: str = ""
    blocking: bool = True


@dataclass()
class Analysis:
    charter: dict[str, Any]
    headers: list[str]
    rows: list[dict[str, str]]
    checks: list[Check] = field(default_factory=list)

    # derived
    role_counts: dict[str, Counter] = field(default_factory=dict)
    accountable_by_item: dict[str, str] = field(default_factory=dict)
    responsible_by_item: dict[str, list[str]] = field(default_factory=dict)
    insights: list[dict[str, str]] = field(default_factory=list)

    @property
    def failed(self) -> list[Check]:
        return [c for c in self.checks if not c.passed]

    @property
    def blocking_failed(self) -> list[Check]:
        return [c for c in self.failed if c.blocking]


    @property
    def score(self) -> tuple[int, int]:
        return sum(c.passed for c in self.checks), len(self.checks)

    @property
    def verdict(self) -> str:
        if self.blocking_failed:
            return 'REPAIR'
        if self.failed:
            return 'PROCEED WITH CONDITIONS'
        return 'PROCEED'

# stage 2: loading and validation
def incomplete(value: Any) -> bool:
    """True if a value is empty or still contains a placeholder marker."""
    if isinstance(value, str):
        return not value.strip() or bool(PLACEHOLDER.search(value))
    if isinstance(value, list):
        return not value or any(incomplete(v) for v in value)
    if isinstance(value, dict):
        return not value or any(incomplete(v) for v in value.values())
    return value is None


def load_inputs(input_dir: Path) -> tuple[dict[str, Any], list[str], list[dict[str, str]]]:
    charter_path = input_dir / 'role_charter.json'
    raci_path = input_dir / 'raci_matrix.csv'

    for path in (charter_path, raci_path):
        if not path.is_file():
            raise FileNotFoundError(f"Required input not found: {path}")

    charter = json.loads(charter_path.read_text(encoding='utf-8'))

    with raci_path.open(newline="", encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        headers = [h.strip() for h in (reader.fieldnames or [])]

        rows = [
            {
                (k or "").strip(): (v or "").strip() for k, v in row.items()
            } for row in reader
        ]

    return charter, headers, rows


def validate(a: Analysis) -> None:
    c, rows, headers = a.charter, a.rows, a.headers
    add = a.checks.append

    # charter completeness
    for fld in REQUIRED_CHAPTER_FIELDS:
        ok = fld in c and not incomplete(c[fld])
        add(Check('Charter', f"Field complete: {fld}", ok, "" if ok else 'Missing, empty or contains a placeholder'))

    add(Check('Charter', 'role_id is fde_lead', c.get('role_id') == 'fde_lead', f"Found: {c.get('role_id')!r}"))
    n_rights = len(c.get('decision_rights', []))
    add(Check('Charter', 'At Least Four Decision Rights', n_rights >= 4, f'Found: {n_rights}'))
    boundaries = " ".join(c.get('out_of_scope', [])).lower()
    ok = 'claim denials' in boundaries and 'payments' in boundaries
    add(Check('Charter', 'Human Authority Over Claim Denials and Payment Preserved', ok, 'out_of_scope must exclude approving claim denials and payment'))


    metrics = c.get('success_metrics', [])
    ok = bool(metrics) and all(
        isinstance(m, dict) and all(m.get(k) for k in ('metric', 'target', 'measurement_source'))
        for m in metrics
    )

    add(Check('Charter', 'Every Success Metric Has Target and Measurement Source', ok))
    human = next((m for m in metrics if 'human approval' in str(m.get('metric', "")).lower()), None)
    add(Check('Charter', 'human-approval metric is set to 100%', bool(human) and str(human.get('target', "")).strip() == "100%",
              'Guardrail Metric For Denials and Payments'))

    paths = c.get('escalation_paths', [])
    ok = bool(paths) and all(isinstance(p, dict) and all(p.get(k) for k in ('trigger', 'escalate_to', 'evidence_required')) for p in paths)
    add(Check('Charter', 'Every Escalation Path Has Triger, Owner and Evidence', ok))


    # RACI STRUCTURE
    ok = bool(headers) and headers[0] == 'work_item' and set(headers[1:]) == set(ROLES)
    add(Check('RACI', 'Headers Match The Required Roles', ok, f'Expected work_item + {len(ROLES)} roles'))
    add(Check('RACI', f'Contains {EXPECTED_WORK_ITEMS} Delivery Decisions',
              len(rows) == EXPECTED_WORK_ITEMS, f'Found: {len(rows)}'))

    names = [r.get('work_item', "") for r in rows]
    dupes = [n for n, k in Counter(names).items() if k > 1]
    add(Check('RACI', 'Work Items are Unique', not dupes, ", ".join(dupes)))

    bad_a, bad_r, bad_code = [], [], []

    for row in rows:
        item = row.get('work_item', "?")
        values = [row.get(r, "").upper() for r in ROLES]

        if values.count('A') != 1:
            bad_a.append(item)
        if 'R' not in values:
            bad_r.append(item)
        if any(v not in RACI_CODES for v in values):
            bad_code.append(item)

        a.accountable_by_item[item] = next((r for r in ROLES if row.get(r, "").upper() == 'A'), "")
        a.responsible_by_item[item] = [r for r in ROLES if row.get(r, "").upper() == 'R']

    add(Check('RACI', 'Exactly one Accountable Role per Week Item', not bad_a, "; ".join(bad_a)))
    add(Check('RACI', 'At Least One Responsible Role per Work Item', not bad_r, "; ".join(bad_r)))
    add(Check('RACI', 'Only Valid RACI Codes (R, A, C, I)', not bad_code, '; '.join(bad_code)))

    go_live = next((r for r in rows if 'go-live' in r.get('work_item', "").lower()), {})
    add(Check('Governance', 'Claims Owner is Accountable For Production go-live',
              go_live.get('claims_owner', "").upper() == 'A',
              'Final Production Authorization Stays With The Customer'))
    add(Check('Governance', 'FDE Lead Recommends But is Not Accountable for go-live',
              go_live.get('fde_lead', "").upper() in {'R', 'C'},
              "Charter: 'Recommend go-live; Final Authorization Remains With The Claims Operations Owner'"))

    customer_a = sum(1 for i, r in a.accountable_by_item.items() if r in CUSTOMER_ROLES)
    add(Check('Governance', 'Customer Holds Accountable on Business-outcome Decisions',
              all(a.accountable_by_item.get(r.get('work_item', "")) == 'claims_owner'
                  for r in rows if 'adoption' in r.get('work_item', "").lower()
                  or 'business outcomes' in r.get('work_item', "").lower()),
              f'Customer Roles Are Accountable on {customer_a} of {len(rows)} items'))

    # advisory (non-blocking) checks
    all_roles_r = {r for rs in a.responsible_by_item.values() for r in rs}
    delivery_no_r = [ROLE_LABELS[r] for r in ROLES if r not in CUSTOMER_ROLES and r not in all_roles_r]
    add(Check('Governance', 'Every Delivery Role is Responsible Somewhere', not delivery_no_r,
              ", ".join(delivery_no_r), blocking=False))


# Stage 3: Analysis
def analyze(a: Analysis) -> None:
    for role in ROLES:
        a.role_counts[role] = Counter(r.get(role, "").upper() for r in a.rows)
    n = len(a.rows) or 1
    cnt = a.role_counts


    def top(code: str) -> tuple[str, int]:
        role = max(ROLES, key=lambda r: cnt[r][code])
        return role, cnt[role][code]



    # 1 governance integrity
    passed, total = a.score
    a.insights.append(
        {
            'title': f'Governance Design Passes {passed} of {total} checks; verdict is {a.verdict}',
            'body': ('Charter and RACI are Internally Consistent, With no Blocking Gaps.'
                     if not a.failed else
                     f"{len(a.failed)} check(s) Need Attention, "
                     f"{len(a.blocking_failed)} of Them Blocking")
        }
    )

    # 2 Customer Control
    customer_a = [i for i, r in a.accountable_by_item.items() if r in CUSTOMER_ROLES]
    a.insights.append(
        {
            'title': f"The Customer is Accountable for {len(customer_a)} of {len(a.rows)} Decisions, Including go-live",
            'body': ("Decision Rights Remain With Northstar Mutual on: " + "; ".join(customer_a) + ".")
        }
    )


    # 3 Accountability Concentration
    acc = Counter(a.accountable_by_item.values())
    lead_role, lead_n = acc.most_common(1)[0] if acc else ("", 0)
    a.insights.append(
        {
            'title': f"Accountability is Concentrated: {ROLE_LABELS.get(lead_role, lead_role)} holds {lead_n} of {len(a.rows)} 'A' Assignments",
            'body': (
                'FDE Lead and Claims Owner Share Most Accountability. This Keeps Decision Clear '
                'But Makes Both Roles Single Points of Failure; Name Deputies.'
                if cnt['fde_lead']['A'] >= 4 and cnt['claims_owner']['A'] >= 4 else 'Accountability is Spread Across Roles.'
            )
        }
    )


    # 4 Execution Load
    r_role, r_n = top('R')
    a.insights.append(
        {
            'title': f"{ROLE_LABELS[r_role]} Carries The Heaviest Execution Load ({r_n} of {len(a.rows)} items Responsible)",
            'body': 'Capacity on This Role is The Most Likely Delivery Constraint; Plan Backfill or Sequencing.'
        }
    )


    # 5 Responsible gaps on the customer side
    no_r = [ROLE_LABELS[r] for r in ROLES if cnt[r]['R'] == 0]
    a.insights.append(
        {
            'title': f"{len(no_r)} role(s) are Never Responsible: {', '.join(no_r) or 'none'}",
            'body': ("Customer-side Roles Hold Accountability Without Execution Ownership. "
                     "Confirm They Have Capacity to Review and Decide, Not Just to be Consulted."
                     if no_r else "Every Role Has At Least One Execution Assignment.")
        }
    )


# stage 4: Randering Helpers
def e(value: Any) -> str:
    return html.escape(str(value), quote=True)

def label(item: str) -> str:
    return item.replace("_", " ")





CSS = """
:root{--green:#0F4D3A;--green2:#197A56;--green3:#3FA77A;--green4:#CFE8DC;--green5:#EEF6F1;
--ink:#14201B;--muted:#5B6B64;--line:#D9E2DD;--bg:#F7F9F8;--card:#fff;--bad:#B3261E;--warn:#B26A00;
--bad-bg:#FBEAE8;--warn-bg:#FFF3DC;--ok-bg:#E3F3EA}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.5 "Segoe UI",system-ui,-apple-system,Arial,sans-serif}
h1,h2,h3{font-family:Georgia,"Times New Roman",serif;font-weight:600;margin:0}
header{background:var(--green);color:#fff;padding:28px 40px}
header .kicker{letter-spacing:.14em;text-transform:uppercase;font-size:12px;opacity:.75}
header h1{font-size:28px;margin:6px 0 4px}
header p{margin:0;opacity:.85;max-width:900px}
main{max-width:1180px;margin:0 auto;padding:28px 24px 56px}
section{margin-bottom:36px}
section>h2{font-size:21px;color:var(--green);border-bottom:2px solid var(--green2);padding-bottom:6px;margin-bottom:6px}
.lead{color:var(--muted);margin:0 0 16px}
.verdict{display:flex;gap:18px;align-items:center;background:var(--card);border:1px solid var(--line);
border-left:8px solid var(--green2);border-radius:6px;padding:18px 22px;margin-bottom:22px}
.verdict.warn{border-left-color:var(--warn)}.verdict.bad{border-left-color:var(--bad)}
.verdict .tag{font:700 13px/1 "Segoe UI",sans-serif;letter-spacing:.08em;padding:8px 12px;border-radius:4px;background:var(--ok-bg);color:var(--green)}
.verdict.warn .tag{background:var(--warn-bg);color:var(--warn)}.verdict.bad .tag{background:var(--bad-bg);color:var(--bad)}
.verdict p{margin:0}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px}
.kpi{background:var(--card);border:1px solid var(--line);border-radius:6px;padding:16px}
.kpi .v{font:600 32px/1.1 Georgia,serif;color:var(--green2)}
.kpi .l{color:var(--muted);font-size:13px;margin-top:4px}
table{border-collapse:collapse;width:100%;background:var(--card);border:1px solid var(--line);font-size:14px}
th,td{padding:9px 11px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{background:var(--green5);color:var(--green);font-weight:600}
.raci th.r,.raci td.c{text-align:center}
.raci td.c{font-weight:700;width:84px}
.cell-A{background:var(--green);color:#fff}.cell-R{background:var(--green3);color:#fff}
.cell-C{background:var(--green4);color:var(--green)}.cell-I{background:#F0F2F1;color:#7A8782}
.legend{display:flex;gap:16px;margin:10px 0 0;font-size:13px;color:var(--muted);flex-wrap:wrap}
.legend span::before{content:"";display:inline-block;width:12px;height:12px;border-radius:2px;margin-right:6px;vertical-align:-1px}
.legend .a::before{background:var(--green)}.legend .r::before{background:var(--green3)}
.legend .c::before{background:var(--green4)}.legend .i::before{background:#F0F2F1;border:1px solid var(--line)}
.bars .row{display:grid;grid-template-columns:170px 1fr 48px;gap:12px;align-items:center;margin:8px 0}
.bar{display:flex;height:22px;background:#EDF1EF;border-radius:3px;overflow:hidden}
.bar i{display:block;height:100%}
.bar .A{background:var(--green)}.bar .R{background:var(--green3)}.bar .C{background:var(--green4)}.bar .I{background:#DDE3E0}
.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:14px}
.card{background:var(--card);border:1px solid var(--line);border-top:4px solid var(--green2);border-radius:6px;padding:16px 18px}
.card h3{font-size:16px;margin-bottom:6px}.card p{margin:0;color:var(--muted)}
.pill{display:inline-block;font-size:12px;font-weight:700;padding:3px 9px;border-radius:99px}
.pill.ok{background:var(--ok-bg);color:var(--green)}.pill.bad{background:var(--bad-bg);color:var(--bad)}
.pill.warn{background:var(--warn-bg);color:var(--warn)}
.muted{color:var(--muted)}
footer{color:var(--muted);font-size:12px;text-align:center;padding:0 0 30px}
@media print{body{background:#fff}header{-webkit-print-color-adjust:exact;print-color-adjust:exact}
section{break-inside:avoid}.cell-A,.cell-R,.cell-C,.cell-I,.bar i{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""




def raci_table(a: Analysis) -> str:
    head = "".join(f'<th class="r">{e(ROLE_LABELS[r])}</th>' for r in ROLES)
    body = []
    for row in a.rows:
        cells = "".join(
            f'<td class="c cell-{e(row.get(r, "").upper() or "I")}">{e(row.get(r, "").upper())}</td>' for r in ROLES
        )

        body.append(f'<tr><td>{e(row.get("work_item", ""))}</td>{cells}</tr>')

    return (
        f'<table class="raci"><thead><tr><th>Delivery decision</th>{head}</tr></thead>'
        f'<tbody>{"".join(body)}</tbody></table>'
        '<div class="legend"><span class="a">Accountable</span><span class="r">Responsible</span>'
        '<span class="c">Consulted</span><span class="i">Informed</span></div>'
    )


def load_bars(a: Analysis) -> str:
    n = len(a.rows) or 1
    out = ['<div class="bars">']

    for r in ROLES:
        c = a.role_counts[r]
        segs = "".join(
            f'<i class="{k}" style="width:{c[k] / n * 100:.2f}%" title="{k}: {c[k]}"></i>'
            for k in (
                'A', 'R', 'C', 'I'
            ) if c[k]
        )

        out.append(f'<div class="row"><span>{e(ROLE_LABELS[r])}</span>'
                   f'<div class="bar">{segs}</div>'
                   f'<span class="muted">A{c["A"]} R{c["R"]}</span></div>')


    out.append("</div>")
    return "".join(out)


def checks_table(a: Analysis) -> str:
    rows = []
    for c in a.checks:
        pill = (
            '<span class="pill ok">PASS</span>' if c.passed else
            f'<span class="pill {"bad" if c.blocking else "warn"}">'
            f'{"FAIL" if c.blocking else "ADVISORY"}</span>'
        )

        rows.append(
            f"<tr><td>{e(c.area)}</td><td>{e(c.name)}</td><td>{pill}</td>"
            f'<td class="muted">{e(c.detail)}</td></tr>'
        )

    return (
        "<table><thead><tr><th>Area</th><th>Check</th><th>Result</th><th>Detail</th></tr></thead>"
        f'<tbody>{"".join(rows)}</tbody></table>'
    )


def metrics_table(a: Analysis) -> str:
    rows = "".join(
        f'<tr><td>{e(m.get("metric"))}</td><td><b>{e(m.get("target"))}</b></td>'
        f'<td class="muted">{e(m.get("measurement_source"))}</td></tr>'
        for m in a.charter.get("success_metrics", [])
    )

    return(
        "<table><thead><tr><th>Metric</th><th>Target</th><th>Measurement source</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    )


def escalation_cards(a: Analysis) -> str:
    cards = "".join(
        f'<div class="card"><h3>Escalate to: {e(p.get("escalate_to"))}</h3>'
        f'<p><b>Trigger.</b> {e(p.get("trigger"))}</p>'
        f'<p style="margin-top:6px"><b>Evidence.</b> {e(p.get("evidence_required"))}</p></div>'
        for p in a.charter.get("escalation_paths", [])
    )
    return f'<div class="cards">{cards}</div>'


def insight_cards(a: Analysis) -> str:
    return '<div class="cards">' + "".join(
        f'<div class="card"><h3>{e(i["title"])}</h3><p>{e(i["body"])}</p></div>'
        for i in a.insights) + "</div>"


def verdict_banner(a: Analysis) -> str:
    cls = {
        "PROCEED": "",
        "PROCEED WITH CONDITIONS": "warn",
        "REPAIR": "bad"
    }[a.verdict]

    passed, total = a.score

    msg = {
        "PROCEED": 'The Role Charter and RACI are Ready to baseline. Proceed to The Next Lab.',
        "PROCEED WITH CONDITIONS": 'Baseline is Usable; Close The Advisory Items Before The Architecture Review.',
        "REPAIR": 'Fix The Blocking Issues Below and re-run Before This Baseline is Shared.',
    }[a.verdict]
    return (f'<div class="verdict {cls}"><span class="tag">{e(a.verdict)}</span>'
            f"<p><b>{passed} of {total} checks passed.</b> {e(msg)}</p></div>")

def render_dashboard(a: Analysis, stamp: str) -> str:
    c = a.charter
    passed, total = a.score
    kpis = [
        (f"{passed} / {total}", "Governance Checks Passed"),
        (str(len(a.rows)), "Delivery Decision in RACI Mapped"),
        (str(len(ROLES)), "Roles in RACI"),
        (str(len(c.get("owned_outcomes", []))), "Owned Outcomes"),
        (str(len(c.get("decision_rights", []))), "Decision Rights"),
        (str(len(c.get("escalation_paths", []))), "Escalation Paths")
    ]

    kpi_html = "".join(f'<div class="kpi"><div class="v">{e(v)}</div><div class="l">{e(l)}</div></div>' for v, l in kpis)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Lab 02 Dashboard - {e(c.get("role_name", "Role"))}</title><style>{CSS}</style></head>
<body>
<header><div class="kicker">Forward Deployed Engineering | Lab 02 | Governance dashboard</div>
<h1>{e(c.get("role_name", ""))}: role charter and RACI readiness</h1>
<p>{e(c.get("mission", ""))}</p></header>
<main>
{verdict_banner(a)}
<section><h2>Key indicators</h2><p class="lead">Scope of the governance baseline at a glance.</p>
<div class="kpis">{kpi_html}</div></section>
<section><h2>Key insights</h2><p class="lead">What the RACI tells us about delivery risk and customer control.</p>
{insight_cards(a)}</section>
<section><h2>RACI matrix: who decides, who delivers</h2>
<p class="lead">Exactly one Accountable role per decision; the customer keeps the go-live decision.</p>
{raci_table(a)}</section>
<section><h2>Role load: accountability and execution by role</h2>
<p class="lead">Share of the {len(a.rows)} delivery decisions by RACI code.</p>{load_bars(a)}</section>
<section><h2>Success metrics</h2><p class="lead">Pilot targets and how each is measured.</p>{metrics_table(a)}</section>
<section><h2>Escalation paths</h2><p class="lead">Triggers that move a decision above the delivery team.</p>
{escalation_cards(a)}</section>
<section><h2>Validation scorecard</h2><p class="lead">Every automated check, with result and detail.</p>{checks_table(a)}</section>
</main><footer>Generated {e(stamp)} by run_lab02.py</footer></body></html>"""



# stage 4: Markdown report
def md_table(headers: list[str], rows: list[list[str]]) -> str:
    def cell(x: Any) -> str:
        return str(x).replace("|", "\\|").replace("\n", " ")
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join("---" for _ in headers) + "|"]
    lines += ["| " + " | ".join(cell(x) for x in r) + " |" for r in rows]
    return "\n".join(lines)

def recommendations(a: Analysis) -> list[tuple[str, str]]:
    recs: list[tuple[str, str]] = []

    for ch in a.blocking_failed:
        recs.append(
            (
                f"Fix: {ch.name}",
                f"Resolve Before Baselining. {ch.detail}".strip()
            )
        )

    for ch in a.failed:
        if not ch.blocking:
            recs.append(
                (
                    f"Close Advisory: {ch.name}",
                    ch.detail or "Assign an Owner and a Date."
                )
            )

    cnt = a.role_counts

    if cnt['fde_lead']['A'] >= 3:
        recs.append(
            (
                "Name a Deputy For Each Single-point Accountability",
                f"FDE Lead Holds {cnt['fde_lead']['A']} 'A' Assignments and Claims Owner Holds "
                f"{cnt['claims_owner']['A']}. Agree Delegates and an Escalation Window."
            )
        )

    r_role = max(ROLES, key=lambda r: cnt[r]["R"])
    recs.append((f"Protect {ROLE_LABELS[r_role]} Capacity",
                 f"{cnt[r_role]['R']} Responsible Assignments; Sequence Work or Add Backfill."))
    recs.append(("Agree Decision SLAs With The Customer",
                 "Claims Owner and Adjuster Lead Decide Without Executing; Set Review Time-boxes "
                 "So Customer Decisions Do Not Delay The Pilot."))
    recs.append(("Instrument The Guardrail Metric From Day One",
                 "Log Every Claim and Payment to The Decision Audit Log to Evidence 100% Human Approval."))

    return recs


def render_report(a: Analysis, stamp: str) -> str:
    c = a.charter
    passed, total = a.score
    out: list[str] = []
    w = out.append
    w(f"# {c.get('role_name', 'Role')}: Charter and RACI Readiness Review")
    w(f"*Northstar Mutual Claims-Intake AI Deployment | Lab 02 | Generated {stamp}*\n")
    w("## Executive Summary\n")
    w(f"**Verdict: {a.verdict}.** {passed} of {total} Governance Checks Passed "
      f"({len(a.blocking_failed)} blocking Failure(s)).\n")

    w(f"- **Mission.** {c.get('mission', '')}")
    w(f"- **Customer Control.** {a.insights[1]['title']}.")
    w(f"- **Risk Concentration.** {a.insights[2]['title']}.")
    w(f"- **Capacity.** {a.insights[3]['title']}.")
    w("- **Guardrail.** Claim Denials and Payments Stay With Humans; The Charter Sets a "
      "100% Human-approval Target and Excludes Approving Either From The FDE Lead's Scope.\n")

    w("## 1. The Governance Baseline is " +
      ("Complete and Internally Consistent" if not a.failed else "Not Yet Fully Consistent") + "\n")
    w(md_table(["Area", "Passed", "Total"],
               [[area, sum(ch.passed for ch in a.checks if ch.area == area),
                 sum(1 for ch in a.checks if ch.area == area)]
                for area in dict.fromkeys(ch.area for ch in a.checks)]))

    if a.failed:
        w("\n**Open Items**\n")
        for ch in a.failed:
            w(f"- {'[BLOCKING]' if ch.blocking else '[Advisory]'} {ch.area}: {ch.name}. {ch.detail}")
    w("")

    w("## 2. The Customer Keeps The Decisions That Matter\n")
    w(md_table(['Delivery Decision', 'Accountable', 'Responsible'],
               [[row['work_item'], ROLE_LABELS.get(a.accountable_by_item.get(row["work_item"], ""), "-"),
                 ", ".join(ROLE_LABELS[r] for r in a.responsible_by_item.get(row["work_item"], [])) or "-"]
                for row in a.rows]))
    w("")

    w("## 3. Accountability And Execution Load By Role\n")
    w(md_table(["Role", "A", "R", "C", "I"],
               [[ROLE_LABELS[r]] + [a.role_counts[r][k] for k in ("A", "R", "C", "I")] for r in ROLES]))
    w("")

    w("## 4. Success Will Br Measured On Four Pilot Metrics\n")
    w(md_table(["Metric", "Target", "Measurement Source"],
               [[m.get("metric"), m.get("target"), m.get("measurement_source")]
                for m in c.get("success_metrics", [])]))
    w("")


    w("## 5. Three Escalation Paths Protect Safety, Compliance and Delivery\n")
    w(md_table(["Trigger", "Escalate To", "Evidence Required"],
               [[p.get("trigger"), p.get("escalate_to"), p.get("evidence_required")]
                for p in c.get("escalation_paths", [])]))
    w("")


    w("## Appendix: Decision Rights and Scope Boundaries\n")
    w("**Decision Rights**\n")
    for d in c.get("decision_rights", []):
        w(f"- {d}")
    w("\n**Out of Scope**\n")
    for d in c.get("out_of_scope", []):
        w(f"- {d}")
    w("\n## Appendix: Full Validation Scorecard\n")
    w(md_table(['Area', 'Check', 'Result', 'Detail'],
               [[ch.area, ch.name, "PASS" if ch.passed else ("FAIL" if ch.blocking else "ADVISORY"), ch.detail]
                for ch in a.checks]))
    return "\n".join(out) + "\n"



# stage 5: Entry Point
def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    p = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter
    )

    p.add_argument(
        "--input-dir",
        type=Path,
        default=here,
        help="folder with role_charter.json and raci_matrix.csv"
    )

    p.add_argument("--output-dir",
                   type=Path,
                   default=here / "output",
                   help='where to write reports')

    p.add_argument(
        "--strict",
        action="store_true",
        help="treat advisory checks as blocking"
    )

    return p.parse_args()

def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            pass
    args = parse_args()

    try:
        charter, headers, rows = load_inputs(args.input_dir)
    except (FileNotFoundError, json.JSONDecodeError) as exc:
        print(f"Lab 02 ERROR - {exc}")
        return 2


    a = Analysis(
        charter=charter,
        headers=headers,
        rows=rows
    )

    validate(a)
    if args.strict:
        for ch in a.checks:
            ch.blocking = True
    analyze(a)

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    args.output_dir.mkdir(parents=True, exist_ok=True)

    (args.output_dir / "lab02_dashboard.html").write_text(render_dashboard(a, stamp), encoding="utf-8")
    (args.output_dir / "lab02_report.md").write_text(render_report(a, stamp), encoding='utf-8')
    (args.output_dir / "lab02_results.json").write_text(json.dumps(
        {
            "verdict": a.verdict,
            "checks_passed": a.score[0],
            "checks_total": a.score[1],
            "checks": [ch.__dict__ for ch in a.checks],
            "insights": a.insights,
            "role_counts": {r: dict(a.role_counts[r]) for r in ROLES},
        }, indent=2
    ), encoding="utf-8")

    if a.blocking_failed:
        print(f"LAB 02 FAILED - {len(a.blocking_failed)} blocking issue(s)")

        for ch in a.blocking_failed:
            print(f"- [{ch.area}] {ch.name}. {ch.detail}")

    else:
        print(f"LAB 02 PASSED - {a.verdict}")
        print(f"- Role: {charter.get('role_name')}")
        print(f"- Checks: {a.score[0]} / {a.score[1]} Passed")
        print(f"- Delivery Decisions Mapped: {len(rows)}")
        print("- Production go-live authority: Claims Operations Owner")

        for ch in a.failed:
            print(f"- Advisory: {ch.name}. {ch.detail}")

    print(f"- Outputs: {args.output_dir.resolve()}")
    return 1 if a.blocking_failed else 0


if __name__ == "__main__":
    raise SystemExit(main())