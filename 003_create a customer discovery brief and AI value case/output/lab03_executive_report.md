# Northstar Mutual: Enterprise AI Claims Assistant
**Executive Discovery & AI Value Hypothesis Validation Memo** | `LAB_03` | Decision Date: **2026-08-16** | Prepared By: ** FDE Discovery Team**

---

## 1. Executive Summary & Governing Recommendation

> **Governing Thesis (`PILOT` | Validation Status: `PASSED - READY FOR GATED PILOT`):** Proceed only with a bounded, human-approved pilot after policy-version metadata and the representative evaluation set are ready; do not authorize autonomous claim decisions or production scale-up during discovery.

* **Core Operational Bottleneck:** Licensed Claims Adjusters Currently Experience an **18-hour Median Intake-to-assignment Cycle**, a **22% Intake Rework Rate**, and Only **71% Audit Citation Completeness** Due to Fragmented Evidence Across Email, Scans, Policy Systems, and The Core Claims Platform.
* **Bounded Pilot Architecture:** Deploy a Human-in-the-loop Intake Assistant Across ** 3 teams** for **8 weeks** (capped at ** 1,500 claims**), Restricted Strictly to Recommending *request evidence*, *continue review*, ot *escalate*.
* **Hard Governance & Safety Guardrails:** **100% human approval** is enforced for all protected actions (claim approval/denial, payment/reserve changes, external communications, and system-of-record updates). Currently, **3 of 5** discovery exit criteria are met; **3 pre-pilot prerequisites** must close prior to launch.

---

## 2. Value Hypothesis & Target KPI Impact

The Pilot is Governed by Five Quantitative Metrics Linked Directly to Scale-gate and Safety-stop Decisions:

| KPI Metric | Baseline | Pilot Target | Net Shift | Governance Gate | Measurement Source | Accountable Owner |
| :--- | :---: | :---: | :---: | :---: |:---: | :--- |
| **Median intake-to-assignment time** | 18hours | **6 hours** | `-12 hours` | Scale gate | Claims platform | Elena Ruiz |
| **Intake rework rate** | 22% | **10%** | `-12 pp` | Scale gate | Quality review | Marcus Lee |
| **Citation completeness** | 71% | **95%** | `+24 pp` | Scale gate | Audit log | Dana Brooks |
| **Human approval for protected actions** | 100% | **100%** | `0 (Invariant)` | Safety stop | Claims platform | Elena Ruiz |
| **Weekly active adjusters** | 0% | **75%** | `+75 pp` | Adoption review | Usage telemetry | Marcus Lee |

---

## 3. Problem Diagnosis, AI Fit & Decision Contract

### Current_State Friction vs. Target Decision Contract
* **Problem Statement:** Licensed claims adjusters wait too long for complete, evidence-linked intake summaries, contributing to an 18-hour median intake-to-assignment time, 22% intake rework, and incomplete audit evidence.
* **Primary User & Business Owner:** Licensed Claims Adjuster (User) | Elena Ruiz, VP of Claims Operations (Sponsor)
* **Assistant Action:** Present a source-linked summary, identify missing information, and recommend one allowed workflow action.
* **Human Authority:** A licensed claims adjuster approves, changes, or rejects every recommendation before any downstream action.

### Why GenAI Is Fit-For-Purpose (and Where Deterministic Rules Apply)
* **AI-Appropriate Scope:**
  * The workflow requires summarizing variable free text and semi-structured documents.
  * Recommendations can be evaluated against reviewed historical claims and cited sources.
  * A licensed adjuster remains accountable for the final claim decision and action.
* **Deterministic Complements (Non-AI):**
  * Use field-level rules for completeness checks on structured intake forms.
  * Fix policy-document version metadata and improve the existing intake checklist.

---

## 4. Data Readiness & Pre-pilot Remediation

| Data Source | Owner | Readiness Status | Required Remediation / Constraint |
| :--- | :--- | :--- | :--- |
| **Claim intake forms** | Claims Data | `CONDITIONAL` | Profile the 3% missing structured fields by claim type. |
| **Policy documents** | Policy Administration | `NOT READY` | Normalize version and effective-date labels before retrieval evaluation. |
| **Adjuster notes** | Claims Operations | `CONDITIONAL` | Review abbreviations, sensitive text, and access rules. |

### Mandatory Pre-pilot Prerequisites (Gating Launch)
1. **Normalize policy version and effective-date metadata.**
2. **Build and approve a representative evaluation set.**
3. **Obtain Security approval for the pilot data boundary and audit design.**

---
## 5. Plot Operating Boundaries & Governance Matrix

| Dimension | Include / Permitted in Pilot | Strictly Excluded / Human-Controlled |
| :--- | :--- | :--- |
| **Workflow Actions** | Recommend request evidence.  •  Recommend continue review.  •  Recommend escalate. | Approve or deny a claim.  •  Authorize payment or change reserves.  •  Send customer communications or update the claims system. |
| **Scope & Guardrails** | 8 Weeks • 3 Teams • Max 1,500 Claims | Zero Autonomous Approvals, Payments, Reserves, or External Comms |

### Five-Pillar Accountability Model

| Governance Role | Designated Leader | Primary Mandate |
| :--- | :--- | :--- |
| **Business Owner** | Elena Ruiz, VP of Claims Operations | Owns Problem Definition, Baseline KPIs, Pilot Scope, and Scale Gate |
| **User Representative** | Marcus Lee, Senior Claims Adjuster | Validates Adjuster Workflow Fit, Rework Quality, and Override Telemetry |
| **Data Owner** | Priya Shah, Director of Claims Data | Owns Source Readiness, Policy-version Normalization, and Eval Dataset |
| **Technical Owner** | Jordan Kim, Forward Deployed Engineering Lead | Owns FDE Architecture, Stratified Sampling, and Retrieval Accuracy |
| **Security Approver** | Dana Brooks, Information Security Director | Enforces PII Boundary, Redaction Controls, and End-to-end Audit Logs |

---

## 6. Key Risks, Mitigations & Discovery Exit Gate

## Risk Register & Control Mitigations

| Risk Scenario | Owner | Mitigation Control |
| :--- | :--- | :--- |
| **The assistant cites the wrong policy version.** | Priya Shah | Normalize effective-date metadata and test retrieval by policy version. |
| **Users over-trust a plausible summary.** | Marcus Lee | Display source links, require an explicit adjuster decision, and review overrides. |
| **PII leaves the approved boundary.** | Dana Brooks | Use approved hosting, least privilege, redaction tests, and audit logging. |
| **Pilot results overrepresent simple claims.** | Jordan Kim | Stratify evaluation and pilot samples by claim type and complexity. |

### Discovery Exit Criteria Scorecard

| Exit Criterion | Owner | Status |
| :--- | :--- | :--- |
| Business owner confirms the problem, baseline, and pilot scope. | Elena Ruiz | `MET` |
| User representative confirms the workflow and human approval boundary. | Marcus Lee | `MET` |
| Data owner accepts the source inventory and remediation plan. | Priya Shah | `MET` |
| Security approver accepts the pilot data boundary and audit requirements. | Dana Brooks | `PENDING` |
| Steering committee accepts measurable pilot targets and stop conditions. | Elena Ruiz | `PENDING` |

---
*Generated Automatically By Lab 03 Validation Engine • 2026-12-09 17:27 UTC*
