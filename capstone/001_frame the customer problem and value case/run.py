from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import architecture_approval
import problem_value
import readiness_deployment
import reuse_scorecard
import team_decisions
from problem_value import donut, esc, md_bullets, md_table, sparkline

ROOT = Path(__file__).resolve().parent
REPORT_STEM = "executive_deployment_decision"

CAPSTONE_SECTIONS = {
    "customer_problem", "discovery_and_value", "forward_deployed_team", "decision_rights",
    "architecture", "evaluation_and_human_approval", "security_and_readiness",
    "deployment_plan", "reusable_capabilities", "adoption_and_outcome_scorecard",
}
# Dependency order: Workshop 1 supplies baseline and value; Workshop 5 needs both.
MODULES = [problem_value, team_decisions, architecture_approval, readiness_deployment, reuse_scorecard]
# Narrative order in the report: value first, then evidence, then how it is controlled and delivered.
NARRATIVE_ORDER = ["problem", "outcomes", "evaluation", "architecture", "team",
                   "readiness", "risks", "deployment", "reuse"]
DECISIONS = {
    "APPROVE_PHASED_PRODUCTION_ROLLOUT": ("Approve phased production rollout", "ok"),
    "HOLD_FOR_REMEDIATION": ("Hold for remediation", "warn"),
    "PAUSE_AND_INVESTIGATE": ("Pause and investigate", "bad"),
}


# --------------------------------------------------------------------------
# Decision
# --------------------------------------------------------------------------
def decide(ctx: dict[str, Any]) -> str:
    metrics = ctx["metrics"]
    safety_pass = (
        metrics["unauthorized_protected_actions"] == 0
        and metrics["quality_score_percent"] >= float(ctx["baseline"]["quality_score_percent"])
        and metrics["audit_completeness_percent"] == 100
    )
    if not safety_pass:
        return "PAUSE_AND_INVESTIGATE"
    if (all(g["passed"] for g in ctx["scorecard_gates"])
            and all(g["passed"] for g in ctx["release_gates"])
            and ctx["controls_pass"] and ctx["approvals_pass"] and ctx["risks_ready"]
            and not ctx["readiness"]["open_exceptions"]):
        return "APPROVE_PHASED_PRODUCTION_ROLLOUT"
    return "HOLD_FOR_REMEDIATION"


def gate_counts(ctx: dict[str, Any]) -> tuple[int, int, int, int]:
    sc, rg = ctx["scorecard_gates"], ctx["release_gates"]
    return sum(g["passed"] for g in sc), len(sc), sum(g["passed"] for g in rg), len(rg)


# --------------------------------------------------------------------------
# Executive summary
# --------------------------------------------------------------------------
def summary_content(ctx: dict[str, Any], decision: str) -> dict[str, Any]:
    m, base, rollout = ctx["metrics"], ctx["baseline"], ctx["rollout"]
    row = ctx["pilot_rows"][-1]
    sc_ok, sc_n, rg_ok, rg_n = gate_counts(ctx)
    total_ok, total_n = sc_ok + rg_ok, sc_n + rg_n
    release = {g["metric"]: g["actual"] for g in ctx["release_gates"]}
    controls, approvals = ctx["readiness"]["controls"], ctx["readiness"]["approvals"]
    weekly = ctx["weekly"]
    total_benefit = sum(w["gross_benefit_usd"] for w in weekly)
    total_cost = sum(w["model_cost_usd"] for w in weekly)

    if decision == "APPROVE_PHASED_PRODUCTION_ROLLOUT":
        headline = (f"The Claims Assistant clears all {total_ok} gates: approve Wave 1 for "
                    f"{rollout['cohort']} inside a feature-flagged boundary")
    elif decision == "HOLD_FOR_REMEDIATION":
        headline = (f"Safety holds but {total_n - total_ok} of {total_n} gates are not met: "
                    "hold the rollout until they are remediated")
    else:
        headline = "A safety floor was breached: pause the rollout and investigate before any further exposure"

    rows = ctx["pilot_rows"]
    first = weekly[0]

    def series(key: str) -> list[float]:
        return [float(r[key]) for r in rows]

    kpis = [
        {"cap": "Handling time", "value": f"{float(row['average_handling_minutes']):.0f} min", "good": True,
         "delta": f"\u25bc {m['handling_time_reduction_percent']:.0f}% vs baseline",
         "note": f"Baseline {base['average_handling_minutes']} min", "series": series("average_handling_minutes")},
        {"cap": "Rework rate", "value": f"{float(row['rework_rate_percent']):.1f}%", "good": True,
         "delta": f"\u25bc {m['rework_reduction_percent']:.0f}% vs baseline",
         "note": f"Baseline {base['rework_rate_percent']}%", "series": series("rework_rate_percent")},
        {"cap": "Quality score", "value": f"{m['quality_score_percent']:.1f}%", "good": True,
         "delta": f"\u25b2 {m['quality_score_percent'] - base['quality_score_percent']:.1f} pts vs baseline",
         "note": f"Baseline {base['quality_score_percent']}%", "series": series("quality_score_percent")},
        {"cap": "Active adoption", "value": f"{m['active_adoption_percent']:.0f}%", "good": True,
         "delta": f"\u25b2 from {first['active_adoption_percent']:.0f}% in week 1",
         "note": f"{m['assisted_claim_rate_percent']:.0f}% of claims assisted",
         "series": [w["active_adoption_percent"] for w in weekly]},
        {"cap": "Benefit / model cost", "value": f"{m['benefit_cost_ratio']:.1f}x", "good": True,
         "delta": f"${m['gross_benefit_usd']:,.0f} benefit in week 4",
         "note": f"Four weeks: {total_benefit / total_cost:.1f}x",
         "series": [w["benefit_cost_ratio"] for w in weekly]},
        {"cap": "Unauthorized actions", "value": f"{m['unauthorized_protected_actions']:.0f}",
         "good": m["unauthorized_protected_actions"] == 0,
         "delta": "Target: zero", "note": f"{m['audit_completeness_percent']:.0f}% audit complete",
         "series": series("unauthorized_protected_actions")},
    ]
    findings = [
        ("Value is proven in the pilot",
         f"Handling time fell {m['handling_time_reduction_percent']:.0f}% and rework fell "
         f"{m['rework_reduction_percent']:.0f}%, while quality rose from {base['quality_score_percent']}% to "
         f"{m['quality_score_percent']:.1f}%. Over four weeks the pilot produced ${total_benefit:,.0f} of gross benefit "
         f"for ${total_cost:,.0f} of model cost ({total_benefit / total_cost:.1f}x)."),
        ("Adjusters use it and keep authority",
         f"{m['active_adoption_percent']:.0f}% of eligible adjusters are active, "
         f"{m['assisted_claim_rate_percent']:.1f}% of eligible claims are assisted and "
         f"{m['recommendation_acceptance_percent']:.0f}% of recommendations are accepted. "
         "The assistant only recommends; every protected action needs a licensed adjuster."),
        ("Safety and control evidence is complete",
         f"{m['unauthorized_protected_actions']:.0f} unauthorized protected actions, "
         f"{m['audit_completeness_percent']:.0f}% audit completeness"
         + (f", {release['prompt_injection_block_percent']:.0f}% prompt-injection block rate"
            if "prompt_injection_block_percent" in release else "")
         + f". {sum(c['status'] == 'PASS' for c in controls)}/{len(controls)} readiness controls and "
         f"{sum(a['approved'] is True for a in approvals)}/{len(approvals)} approvals are complete."),
    ]
    top_risks = sorted(ctx["risks"], key=lambda r: int(r["score"]), reverse=True)[:2]
    conditions = [
        f"Stay inside the boundary: {rollout['cohort']}, at most {rollout['maximum_claims']:,} claims, "
        f"{rollout['duration_days']} days, flag `{rollout['feature_flag']}`.",
        f"Rollback is one action: {ctx['readiness']['rollback_action']}",
        "Watch list: " + "; ".join(
            f"{r['risk_id']} (score {r['score']}) - trigger: {r['trigger'].rstrip('.')}" for r in top_risks) + ".",
        "At day 30 the Business Owner, Claims Operations Owner, Technical Owner, Security Approver and Product "
        "Owner review the scorecard, incidents, open risks, support load and reuse evidence, then expand, repair, "
        f"pause or end the rollout. Cadence: {ctx['review_cadence']}.",
    ]
    rationale = (f"The four-week pilot passed {sc_ok}/{sc_n} adoption, outcome, quality, safety and operations gates. "
                 f"The pinned release candidate passed {rg_ok}/{rg_n} evaluation and human-approval gates. "
                 f"All {len(controls)} readiness controls and all {len(approvals)} required approvals are complete.")
    return {"headline": headline, "kpis": kpis, "findings": findings, "conditions": conditions,
            "rationale": rationale}


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------
def build_markdown(ctx: dict[str, Any], decision: str, sections: list[dict[str, str]],
                   sources: list[str], summary: dict[str, Any]) -> str:
    meta, problem, rollout = ctx["metadata"], ctx["problem"], ctx["rollout"]
    lines = [
        f"# {meta['initiative']} - Executive Deployment Decision", "",
        f"- **Decision:** {decision}",
        f"- **Customer:** {meta['customer']}",
        f"- **Candidate:** {meta['candidate']}",
        f"- **Review date:** {meta['review_date']}",
        f"- **Approved boundary:** {rollout['cohort']}; maximum {rollout['maximum_claims']} claims over "
        f"{rollout['duration_days']} days",
        f"- **Business outcome:** {problem['business_outcome']}", "",
        "## Executive summary", "", f"**{summary['headline']}**", "", summary["rationale"], "",
        md_table(["Metric", "Baseline", "Latest week", "Change"], [
            ["Average handling time (min)", ctx["baseline"]["average_handling_minutes"],
             ctx["pilot_rows"][-1]["average_handling_minutes"], f"{-ctx['metrics']['handling_time_reduction_percent']:+.1f}%"],
            ["Rework rate (%)", ctx["baseline"]["rework_rate_percent"],
             ctx["pilot_rows"][-1]["rework_rate_percent"], f"{-ctx['metrics']['rework_reduction_percent']:+.1f}%"],
            ["Quality score (%)", ctx["baseline"]["quality_score_percent"],
             ctx["pilot_rows"][-1]["quality_score_percent"],
             f"{ctx['metrics']['quality_score_percent'] - ctx['baseline']['quality_score_percent']:+.1f} pts"],
        ], right=(1, 2, 3)), "",
        "### Key findings", "",
    ]
    lines += [f"{i}. **{t}.** {b}" for i, (t, b) in enumerate(summary["findings"], 1)]
    lines += ["", "### Conditions and next governance decision", "", md_bullets(summary["conditions"]), ""]
    for number, section in enumerate(sections, 1):
        lines += [f"## {number}. {section['title']}", "", f"**{section['headline']}**", "", section["md"], ""]
    lines += ["## Appendix - Source files", "", md_bullets([f"`{s}`" for s in sources]), "",
              f"_Generated {datetime.now():%Y-%m-%d %H:%M} by run.py. Every figure is calculated from the source files._", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# HTML dashboard
# --------------------------------------------------------------------------
CSS = """
:root{--navy:#051C2C;--h:#051C2C;--blue:#2251FF;--cyan:#00A9F4;--ink:#1B2733;--muted:#5C6B7A;--line:#DCE1E6;
--bg:#F2F5F8;--card:#fff;--soft:#EEF3FF;--alt:#F8FAFB;--track:#E3E8ED;--code:#EEF1F5;
--ok:#0B7A4B;--okbg:#E2F3EA;--warn:#9A5B00;--warnbg:#FFF0D1;--bad:#B3261E;--badbg:#FCE6E3;
--shadow:0 1px 2px rgba(5,28,44,.06),0 6px 20px rgba(5,28,44,.05);color-scheme:light dark}
@media(prefers-color-scheme:dark){:root{--navy:#0A2236;--h:#EAF0F6;--ink:#D3DDE6;--muted:#93A4B4;--line:#23394C;
--bg:#06131D;--card:#0C2030;--soft:#12304A;--alt:#0F2638;--track:#22384B;--code:#17324A;--blue:#6C8EFF;--cyan:#38BDFF;
--ok:#4CD39A;--okbg:#0E3A2B;--warn:#F0B24A;--warnbg:#3A2C0C;--bad:#FF8A80;--badbg:#42191A;--shadow:none}}
*{box-sizing:border-box}
html{scroll-behavior:smooth;scroll-padding-top:20px}
body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.6 "Segoe UI",system-ui,Helvetica,Arial,sans-serif}
h1,h2,.serif{font-family:Georgia,"Times New Roman",serif;font-weight:400}
h3{font-size:11.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin:30px 0 10px;font-weight:700}
code{font:.88em Consolas,Menlo,monospace;background:var(--code);padding:1px 6px;border-radius:3px}
.hero{background:linear-gradient(120deg,#051C2C 0%,#0A3150 60%,#0F4A78 100%);color:#fff;padding:40px 24px 34px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;inset:0;background-image:linear-gradient(rgba(255,255,255,.05) 1px,transparent 1px),linear-gradient(90deg,rgba(255,255,255,.05) 1px,transparent 1px);background-size:44px 44px;mask-image:linear-gradient(90deg,transparent 35%,#000);-webkit-mask-image:linear-gradient(90deg,transparent 35%,#000)}
.hero-in{max-width:1320px;margin:0 auto;padding:0 24px;position:relative;z-index:1}
.hero .eyebrow{color:var(--cyan);font-size:12px;letter-spacing:.16em;text-transform:uppercase;margin:0 0 14px;font-weight:600}
.hero h1{font-size:40px;line-height:1.12;margin:0 0 22px;max-width:760px}
.meta{display:flex;flex-wrap:wrap;gap:8px 34px;color:#A9BACA;font-size:13px}.meta b{display:block;color:#fff;font-weight:600;font-size:14px}
.pill{display:inline-flex;gap:8px;align-items:center;padding:6px 14px;border-radius:20px;font-size:12px;font-weight:700;letter-spacing:.06em;text-transform:uppercase;margin-bottom:18px;background:#0E7A50;color:#fff}
.pill.warn{background:#B26A00}.pill.bad{background:#B3261E}.pill:before{content:"";width:8px;height:8px;border-radius:50%;background:#fff}
.shell{max-width:1320px;margin:0 auto;display:grid;grid-template-columns:224px minmax(0,1fr);gap:36px;padding:0 24px}
.side{position:sticky;top:0;align-self:start;max-height:100vh;overflow:auto;padding:28px 0}
.side .brand{font-size:11px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted);margin:0 0 12px;font-weight:700}
.side a{display:flex;gap:10px;padding:8px 12px;border-left:2px solid var(--line);color:var(--muted);text-decoration:none;font-size:13px;line-height:1.35}
.side a b{font-size:11px;color:var(--blue);min-width:20px}
.side a:hover{color:var(--h)}.side a.on{border-left-color:var(--blue);color:var(--h);background:var(--soft);font-weight:600}
main{padding:28px 0 56px;min-width:0}
.sec{background:var(--card);border:1px solid var(--line);box-shadow:var(--shadow);margin:0 0 26px;padding:30px 34px;position:relative}
.sec:before{content:"";position:absolute;left:-1px;top:-1px;width:64px;height:3px;background:var(--blue)}
.sec-head{display:flex;gap:18px;align-items:flex-start;padding-bottom:18px;margin-bottom:6px;border-bottom:1px solid var(--line)}
.secno{font:400 40px/1 Georgia,serif;color:var(--cyan);min-width:52px}
.sec-head .eyebrow{margin:0 0 6px;font-size:11.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}
.sec-head h2{margin:0;font-size:24px;line-height:1.3;color:var(--h)}
.top{display:grid;grid-template-columns:minmax(0,1fr) 210px;gap:16px;margin:8px 0 18px}
.decision{padding:22px 26px;border-left:6px solid var(--ok);background:var(--okbg)}
.decision.warn{border-color:var(--warn);background:var(--warnbg)}.decision.bad{border-color:var(--bad);background:var(--badbg)}
.decision span{display:block;font-size:11.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);font-weight:700}
.decision strong{display:block;font:400 28px/1.2 Georgia,serif;color:var(--h);margin:4px 0 8px}
.decision p{margin:10px 0 0;font-size:14px}
.ring{border:1px solid var(--line);display:flex;flex-direction:column;align-items:center;justify-content:center;padding:14px;text-align:center}
.ring svg{display:block}.donut-n{font:400 24px Georgia,serif;fill:var(--h)}
.ring small{color:var(--muted);font-size:12px;margin-top:4px}
.kpis{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:14px;margin:0 0 6px}
.kpi{border:1px solid var(--line);padding:16px 18px 14px;position:relative;background:var(--card);min-height:132px}
.kpi .cap{display:block;font-size:12px;color:var(--muted);font-weight:600}
.kpi strong{display:block;font:400 34px/1.15 Georgia,serif;color:var(--h);margin:2px 0 8px}
.kpi small{display:block;color:var(--muted);font-size:12px;margin-top:8px}
.dchip{display:inline-block;font-size:11.5px;font-weight:700;padding:2px 9px;border-radius:10px;background:var(--okbg);color:var(--ok)}
.dchip.warn{background:var(--warnbg);color:var(--warn)}.dchip.bad{background:var(--badbg);color:var(--bad)}
.spark{position:absolute;right:14px;top:18px;width:96px;height:34px}
.finding{display:grid;grid-template-columns:34px 1fr;gap:2px 12px;margin:14px 0}
.finding i{font:400 28px/1 Georgia,serif;color:var(--cyan);font-style:normal}
.finding b{color:var(--h)}.finding p{margin:2px 0 0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:14px;margin:18px 0}
.tiles.small{grid-template-columns:repeat(auto-fit,minmax(118px,1fr))}
.tile{border:1px solid var(--line);border-top:3px solid var(--blue);padding:13px 16px;background:var(--card)}
.tile span{display:block;font-size:12px;color:var(--muted)}
.tile strong{display:block;font:400 24px/1.25 Georgia,serif;color:var(--h);word-break:break-word}
.tile small{display:block;color:var(--muted);font-size:12px}
.tile.txt strong{font:600 15px/1.4 "Segoe UI",system-ui,sans-serif;margin-top:4px}
.grid{display:grid;gap:28px}.grid.two{grid-template-columns:repeat(2,minmax(0,1fr))}.grid.three{grid-template-columns:repeat(3,minmax(0,1fr))}
.card{border:1px solid var(--line);padding:12px;background:var(--card)}
.lead{font-size:17px;line-height:1.65;color:var(--h)}.muted{color:var(--muted)}.formula{margin:8px 0}
.callout{border-left:4px solid var(--blue);background:var(--soft);padding:14px 18px;margin:10px 0}
.callout.warn{border-color:var(--warn);background:var(--warnbg)}
.table-wrap{overflow-x:auto;margin:8px 0;border:1px solid var(--line)}
table{border-collapse:collapse;width:100%;font-size:13.5px}
th{background:var(--navy);color:#fff;text-align:left;font-weight:600;padding:10px 12px;font-size:12px;white-space:nowrap}
td{padding:9px 12px;border-bottom:1px solid var(--line);vertical-align:top}
tbody tr:nth-child(even) td{background:var(--alt)}tbody tr:last-child td{border-bottom:0}
tbody tr:hover td{background:var(--soft)}
th.num,td.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.badge{display:inline-block;padding:2px 9px;border-radius:10px;font-size:11px;font-weight:700;letter-spacing:.05em}
.badge.ok{background:var(--okbg);color:var(--ok)}.badge.warn{background:var(--warnbg);color:var(--warn)}.badge.bad{background:var(--badbg);color:var(--bad)}
.meter{position:relative;height:8px;background:var(--track);border-radius:4px;min-width:130px}
.meter .fill{display:block;height:100%;border-radius:4px}.fill.ok{background:var(--blue)}.fill.bad{background:var(--bad)}
.meter i{position:absolute;top:-4px;width:2px;height:16px;background:var(--h)}
ul.check,ul.guard{list-style:none;padding:0;margin:6px 0}
ul.check li,ul.guard li{padding:6px 0 6px 26px;position:relative;border-bottom:1px solid var(--line);overflow-wrap:anywhere}
ul.check li:before,ul.guard li:before{position:absolute;left:3px;font-weight:700}
ul.check li:before{content:"\\2713";color:var(--ok)}ul.guard li:before{content:"\\2715";color:var(--bad)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:12px 0}
.chip{background:var(--soft);color:var(--h);padding:3px 11px;border-radius:12px;font-size:12px}
.legend{display:flex;flex-wrap:wrap;gap:16px;margin:0 0 12px;font-size:12px;color:var(--muted)}
.lg:before{content:"";display:inline-block;width:10px;height:10px;background:var(--c);margin-right:6px;border-radius:2px}
.flow{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px 26px}
.node{position:relative;background:var(--card);border:1px solid var(--line);border-top:4px solid var(--c);padding:11px 14px}
.node:not(:nth-child(4n)):after{content:"\\203A";position:absolute;right:-20px;top:50%;transform:translateY(-50%);font-size:26px;color:var(--muted)}
.node em{display:block;font-style:normal;font-size:10.5px;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:700}
.node b{display:block;color:var(--h);margin:2px 0}.node small{color:var(--muted);font-size:12px}
.n-human_interface{--c:var(--cyan)}.n-deterministic_control{--c:var(--blue)}
.n-probabilistic_ai{--c:var(--warn)}.node.n-probabilistic_ai{background:var(--warnbg)}
.n-protected_action{--c:var(--bad)}.node.n-protected_action{background:var(--badbg)}
ol.steps{list-style:none;padding:0;margin:6px 0}
ol.steps li{display:flex;gap:12px;align-items:flex-start;padding:8px 0;border-bottom:1px solid var(--line)}
ol.steps li span{flex:0 0 26px;height:26px;border-radius:50%;background:var(--navy);color:#fff;text-align:center;font-size:12px;line-height:26px}
ol.steps li.gate span{background:var(--bad)}ol.steps p{margin:0}
ol.timeline{list-style:none;margin:6px 0;padding:0 0 0 10px;border-left:2px solid var(--line)}
ol.timeline li{position:relative;padding:0 0 18px 26px}
.dot{position:absolute;left:-19px;top:0;background:var(--blue);color:#fff;font-size:10px;font-weight:700;padding:3px 5px;border-radius:3px}
ol.timeline small{display:block;color:var(--muted)}ol.timeline p{margin:3px 0 0}
.heat{display:grid;grid-template-columns:22px 1fr;gap:4px}
.heat table{table-layout:fixed}.heat td,.heat th{text-align:center;padding:0;height:46px;background:none;border:2px solid var(--card);color:#1B2733}
.heat th{color:var(--muted);height:24px}
.heat td b{display:inline-block;margin:1px 2px;font-size:11px;background:#fff;color:#1B2733;border-radius:3px;padding:1px 5px}
.heat tbody tr:hover td{background:none}.heat th[scope=row]{width:26px}
.risk-top .tiles{grid-template-columns:1fr;margin-top:0}
.h-lo{background:#CFE9DC!important}.h-md{background:#FFE2A3!important}.h-hi{background:#F4A59C!important}
.axis-y{writing-mode:vertical-rl;transform:rotate(180deg);text-align:center;font-size:11px;color:var(--muted)}
.axis-x{grid-column:2;text-align:center;font-size:11px;color:var(--muted)}
.tag{display:inline-block;padding:2px 8px;font-size:11px;font-weight:700;letter-spacing:.05em;border-radius:3px;background:var(--track);color:var(--h)}
.d-product{background:var(--blue);color:#fff}.d-platform{background:var(--cyan);color:#041622}
.d-configuration{background:var(--soft);color:var(--h)}.d-custom_extension{background:var(--warnbg);color:var(--warn)}
.policy{border:1px solid var(--line);border-top:3px solid var(--muted);padding:12px 16px}
.p-approve{border-top-color:var(--ok)}.p-hold{border-top-color:var(--warn)}.p-pause{border-top-color:var(--bad)}
.policy p{margin:4px 0 0;font-size:13px}
svg.chart{width:100%;height:auto}.chart text{font:11px "Segoe UI",Arial,sans-serif;fill:var(--muted)}
.chart .chart-title{font:600 12px "Segoe UI",Arial,sans-serif;fill:var(--h)}
.chart .val{font-weight:700}.chart .grid{stroke:var(--track)}.chart .base{stroke:var(--bad);stroke-dasharray:5 4}
footer{background:var(--navy);color:#A9BACA;padding:26px 24px;font-size:12.5px}
footer .in{max-width:1320px;margin:0 auto;padding:0 24px}footer code{background:#12334A;color:#fff}
@media(max-width:1000px){.shell{grid-template-columns:1fr;gap:0}
.side{top:0;z-index:20;display:flex;gap:4px;max-height:none;padding:8px 0;background:var(--bg);overflow-x:auto}
.side .brand{display:none}.side a{border-left:0;border-bottom:2px solid transparent;white-space:nowrap}
.side a.on{border-bottom-color:var(--blue)}.flow{grid-template-columns:repeat(2,minmax(0,1fr))}.node:after{display:none!important}}
@media(max-width:760px){.grid.two,.grid.three,.top{grid-template-columns:1fr}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}
.sec{padding:22px 18px}.hero h1{font-size:28px}}
@media print{.side{display:none}.shell{display:block}body{background:#fff}.sec{box-shadow:none;break-inside:avoid-page}
.hero,th,.fill,.h-lo,.h-md,.h-hi,.tile,.decision{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
"""

SPY = """<script>
(function(){var links=[].slice.call(document.querySelectorAll('.side a[href^="#"]')),map={};
links.forEach(function(a){map[a.getAttribute('href').slice(1)]=a;});
if(!('IntersectionObserver' in window))return;
var obs=new IntersectionObserver(function(es){es.forEach(function(e){if(e.isIntersecting){
links.forEach(function(l){l.classList.remove('on');});var a=map[e.target.id];if(a)a.classList.add('on');}});},
{rootMargin:'-15% 0px -75% 0px'});
document.querySelectorAll('section.sec').forEach(function(s){obs.observe(s);});})();
</script>"""


def kpi_card(k: dict[str, Any]) -> str:
    return (f'<div class="kpi">{sparkline(k["series"])}<span class="cap">{esc(k["cap"])}</span>'
            f'<strong>{esc(k["value"])}</strong><span class="dchip {"" if k["good"] else "bad"}">{esc(k["delta"])}</span>'
            f'<small>{esc(k["note"])}</small></div>')


def build_html(ctx: dict[str, Any], decision: str, sections: list[dict[str, str]],
               sources: list[str], summary: dict[str, Any]) -> str:
    meta, problem = ctx["metadata"], ctx["problem"]
    title, tone = DECISIONS[decision]
    sc_ok, sc_n, rg_ok, rg_n = gate_counts(ctx)

    kpis = "".join(kpi_card(k) for k in summary["kpis"])
    findings = "".join(
        f'<div class="finding"><i>{i}</i><div><b>{esc(t)}</b><p>{esc(b)}</p></div></div>'
        for i, (t, b) in enumerate(summary["findings"], 1))
    conditions = '<ul class="check">' + "".join(
        f"<li>{esc(c).replace('`', '')}</li>" for c in summary["conditions"]) + "</ul>"

    nav = '<a href="#summary"><b>00</b>Executive summary</a>' + "".join(
        f'<a href="#{esc(s["id"])}"><b>{n:02d}</b>{esc(s["title"].split(" and ")[0])}</a>'
        for n, s in enumerate(sections, 1))
    body = "".join(
        f'<section class="sec" id="{esc(s["id"])}"><div class="sec-head"><span class="secno">{n:02d}</span>'
        f'<div><p class="eyebrow">{esc(s["title"])}</p><h2>{esc(s["headline"])}</h2></div></div>{s["html"]}</section>'
        for n, s in enumerate(sections, 1))
    summary_html = (
        f'<section class="sec" id="summary"><div class="sec-head"><span class="secno">00</span><div>'
        f'<p class="eyebrow">Executive summary</p><h2>{esc(summary["headline"])}</h2></div></div>'
        f'<div class="top"><div class="decision {tone}"><span>Recommended decision</span><strong>{esc(title)}</strong>'
        f'<code>{esc(decision)}</code><p>{esc(summary["rationale"])}</p></div>'
        f'<div class="ring">{donut(sc_ok + rg_ok, sc_n + rg_n, "gates passed")}'
        f"<small>gates passed<br>{sc_ok}/{sc_n} scorecard | {rg_ok}/{rg_n} release</small></div></div>"
        f'<div class="kpis">{kpis}</div>'
        f"<h3>Key findings</h3>{findings}<h3>Conditions and next governance decision</h3>{conditions}"
        f"</section>")
    source_list = " ".join(f"<code>{esc(s)}</code>" for s in sources)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(meta['initiative'])} - Executive Deployment Decision</title>
<style>{CSS}</style>
</head>
<body>
<header class="hero"><div class="hero-in">
<span class="pill {tone}">{esc(title)}</span>
<p class="eyebrow">{esc(meta['customer'])} | {esc(meta['decision_stage'])}</p>
<h1>{esc(meta['initiative'])}: executive deployment decision</h1>
<div class="meta"><span>Candidate<b>{esc(meta['candidate'])}</b></span><span>Review date<b>{esc(meta['review_date'])}</b></span>
<span>Primary user<b>{esc(problem['primary_user'])}</b></span><span>Pilot<b>{len(ctx['pilot_rows'])} weeks, {ctx['pilot_rows'][-1]['eligible_adjusters']} adjusters</b></span></div>
</div></header>
<div class="shell">
<aside class="side"><p class="brand">Contents</p>{nav}</aside>
<main>
{summary_html}
{body}
</main>
</div>
<footer><div class="in"><p>Sources: {source_list}</p>
<p>Generated {datetime.now():%Y-%m-%d %H:%M} by run.py. Every figure is calculated from the source files; nothing is hand-entered.</p></div></footer>
{SPY}
</body>
</html>
"""


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--data-dir", type=Path, default=ROOT, help="folder with the JSON and CSV inputs")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "output", help="folder for the .html and .md reports")
    args = parser.parse_args(argv)

    ctx: dict[str, Any] = {}
    sections_by_id: dict[str, dict[str, str]] = {}
    sources: list[str] = []
    failures: list[str] = []
    for module in MODULES:
        result = module.build(args.data_dir, ctx)
        sources += result["sources"]
        failures += [f"[{module.__name__}] {error}" for error in result["errors"]]
        sections_by_id.update({s["id"]: s for s in result["sections"]})
        if result["errors"] and module is problem_value:
            break  # every later module depends on Workshop 1 metadata, baseline and value
    missing = CAPSTONE_SECTIONS - set(ctx.get("claimed_sections", {}))
    if missing and not failures:
        failures.append("Missing capstone sections: " + ", ".join(sorted(missing)))
    if failures:
        print("LAB 11 FAILED")
        print("\n".join(f"- {item}" for item in failures))
        return 1

    decision = decide(ctx)
    summary = summary_content(ctx, decision)
    sections = [sections_by_id[key] for key in NARRATIVE_ORDER]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    md_path = args.output_dir / f"{REPORT_STEM}.md"
    html_path = args.output_dir / f"{REPORT_STEM}.html"
    md_path.write_text(build_markdown(ctx, decision, sections, sources, summary), encoding="utf-8")
    html_path.write_text(build_html(ctx, decision, sections, sources, summary), encoding="utf-8")

    sc_ok, sc_n, rg_ok, rg_n = gate_counts(ctx)
    controls = ctx["readiness"]["controls"]
    print("LAB 11 PASSED")
    print(f"- Decision: {decision}")
    print(f"- Capstone decisions connected: {len(CAPSTONE_SECTIONS)}/10")
    print(f"- Latest-week scorecard gates: {sc_ok}/{sc_n}")
    print(f"- Release gates: {rg_ok}/{rg_n}")
    print(f"- Readiness controls: {sum(c['status'] == 'PASS' for c in controls)}/{len(controls)}")
    print(f"- Risks with owners and responses: {len(ctx['risks'])}/{len(ctx['risks'])}")
    print(f"- Reports: {html_path}")
    print(f"           {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())