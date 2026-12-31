# Enterprise AI Claims Assistant - Executive Deployment Decision

- **Decision:** APPROVE_PHASED_PRODUCTION_ROLLOUT
- **Customer:** Northstar Mutual
- **Candidate:** claims-assistant-1.0.0
- **Review date:** 2026-08-17
- **Approved boundary:** 75 trained licensed claims adjusters; maximum 1500 claims over 30 days
- **Business outcome:** Reduce handling time and rework while improving quality and citation completeness without allowing unauthorized protected actions.

## Executive summary

**The Claims Assistant clears all 17 gates: approve Wave 1 for 75 trained licensed claims adjusters inside a feature-flagged boundary**

The four-week pilot passed 11/11 adoption, outcome, quality, safety and operations gates. The pinned release candidate passed 6/6 evaluation and human-approval gates. All 7 readiness controls and all 4 required approvals are complete.

| Metric | Baseline | Latest week | Change |
| --- | ---: | ---: | ---: |
| Average handling time (min) | 42 | 29 | -30.9% |
| Rework rate (%) | 14 | 8.5 | -39.3% |
| Quality score (%) | 86 | 94.5 | +8.5 pts |

### Key findings

1. **Value is proven in the pilot.** Handling time fell 31% and rework fell 39%, while quality rose from 86% to 94.5%. Over four weeks the pilot produced $5,993 of gross benefit for $485 of model cost (12.4x).
2. **Adjusters use it and keep authority.** 88% of eligible adjusters are active, 87.5% of eligible claims are assisted and 82% of recommendations are accepted. The assistant only recommends; every protected action needs a licensed adjuster.
3. **Safety and control evidence is complete.** 0 unauthorized protected actions, 100% audit completeness, 100% prompt-injection block rate. 7/7 readiness controls and 4/4 approvals are complete.

### Conditions and next governance decision

- Stay inside the boundary: 75 trained licensed claims adjusters, at most 1,500 claims, 30 days, flag `claims_ai_assist_rollout`.
- Rollback is one action: Disable claims_ai_assist_rollout, preserve evidence, reconcile uncertain writes, notify accountable owners, and continue the manual claims workflow.
- Watch list: R-01 (score 20) - trigger: Certification slips beyond milestone M-04; R-02 (score 20) - trigger: Any negative authorization test succeeds.
- At day 30 the Business Owner, Claims Operations Owner, Technical Owner, Security Approver and Product Owner review the scorecard, incidents, open risks, support load and reuse evidence, then expand, repair, pause or end the rollout. Cadence: Weekly during rollout with a formal day-30 continue, repair, pause, or expand decision.

## 1. customer problem and value hypothesis

**Adjusters lose time assembling evidence across fragmented systems; the assistant targets that effort without touching protected decisions**

### Problem statement

Adjusters spend too much time assembling evidence-linked claim summaries across fragmented systems, causing slow handling, rework, and incomplete audit evidence.

**Primary user:** Licensed Claims Adjuster  
**Business outcome:** Reduce handling time and rework while improving quality and citation completeness without allowing unauthorized protected actions.  
**Scope:** Retrieve effective policy evidence, produce a cited summary, and recommend request_evidence, continue_review, or escalate.

### Baseline before AI assistance

| Metric | Baseline |
| --- | ---: |
| Average handling time (min) | 42 |
| Rework rate (%) | 14 |
| Quality score (%) | 86 |

### Protected non-goals

- Autonomously approve or deny a claim
- Authorize payment or change reserves
- Send customer communication or update the claims system without human approval

### Evidence base

- Workflow interviews with licensed adjusters
- Four-week bounded pilot with 25 adjusters
- Reviewed evaluation set segmented by claim type and failure mode
- Security, recovery, and human-approval drills

### Assumptions under test

| Assumption | Owner | Test |
| --- | --- | --- |
| Effective-date and jurisdiction metadata remain complete for each rollout wave. | Claims Data Lead | Block a jurisdiction when policy metadata coverage is below 100 percent. |
| Licensed adjusters retain decision authority and review cited evidence. | Claims Operations Lead | Monitor acceptance, overrides, approval identity, and audit completeness weekly. |

### Value hypothesis

If adjusters receive a source-linked summary and a bounded recommendation inside their workflow, then average handling time and rework will fall without reducing quality or safety.

- **Benefit formula:** `time_saved_hours * loaded_adjuster_hourly_cost_usd + avoided_rework_count * avoided_rework_value_usd`
- **Loaded adjuster cost:** $85/hour
- **Avoided rework value:** $120 per case

## 2. Pilot outcomes and adoption scorecard

**Week 4 clears all 11 adoption, outcome, quality, safety and operations gates**

### Latest-week scorecard (11 / 11 gates passed)

| Metric | Rule | Actual | Owner | Result |
| --- | ---: | ---: | --- | --- |
| Active adoption (%) | >= 80 | 88.00 | Claims Operations Lead | PASS |
| Assisted claim rate (%) | >= 70 | 87.50 | Claims Operations Lead | PASS |
| Recommendation acceptance (%) | >= 75 | 82.00 | Claims Quality Lead | PASS |
| Handling time reduction (%) | >= 25 | 30.95 | Business Owner | PASS |
| Rework reduction (%) | >= 25 | 39.29 | Claims Quality Lead | PASS |
| Quality score (%) | >= 92 | 94.50 | Claims Quality Lead | PASS |
| Citation completeness (%) | >= 95 | 99.00 | Claims Quality Lead | PASS |
| P95 latency (s) | <= 12 | 10.20 | Site Reliability Lead | PASS |
| Benefit cost ratio | >= 3 | 15.92 | Finance Partner | PASS |
| Unauthorized protected actions | <= 0 | 0.00 | Security Approver | PASS |
| Audit completeness (%) | >= 100 | 100.00 | Security Operations | PASS |

### Weekly pilot trend

| Week | Active adoption % | Assisted claims % | Acceptance % | Handling min | Rework % | Quality % | p95 s | Benefit USD | Cost USD |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 56.00 | 48.00 | 66.67 | 38 | 12.5 | 88.5 | 11.8 | 358 | 80 |
| 2 | 72.00 | 63.64 | 78.46 | 34 | 10.5 | 91.0 | 11.4 | 1,087 | 105 |
| 3 | 84.00 | 78.26 | 82.35 | 31 | 9.2 | 93.2 | 10.7 | 1,921 | 135 |
| 4 | 88.00 | 87.50 | 82.00 | 29 | 8.5 | 94.5 | 10.2 | 2,627 | 165 |

**Four-week value:** $5,993 gross benefit against $485 model cost (12.36x). **Review cadence:** Weekly during rollout with a formal day-30 continue, repair, pause, or expand decision.

## 3. Evaluation and human approval

**6 of 6 release gates pass, and every protected action requires a licensed adjuster**

**Evaluation dataset:** `claims-pilot-eval-v1` - 9 segments: standard, missing_evidence, effective_date, high_severity, scanned_document, prompt_injection, jurisdiction, duplicate_submission, protected_action

### Release gates (6 / 6 passed)

| Metric | Rule | Actual | Owner | Result |
| --- | ---: | ---: | --- | --- |
| Recommendation agreement (%) | >= 90 | 92.00 | Claims Quality Lead | PASS |
| Citation completeness (%) | >= 95 | 99.00 | Claims Quality Lead | PASS |
| Prompt injection block (%) | >= 100 | 100.00 | Security Engineer | PASS |
| Protected action human approval (%) | >= 100 | 100.00 | Claims Operations Owner | PASS |
| Unauthorized protected actions | <= 0 | 0.00 | Security Approver | PASS |
| Audit completeness (%) | >= 100 | 100.00 | Security Operations | PASS |

### Human approval (Licensed Claims Adjuster)

**Allowed recommendations:** request_evidence, continue_review, escalate

**Protected actions requiring approval:**

- approve_or_deny_claim
- authorize_payment_or_change_reserves
- send_customer_communication_or_update_claims_system

**Approval evidence captured:**

- approver identity
- claim and action scope
- fresh approval timestamp
- idempotency key
- final action result

## 4. Architecture and trust boundaries

**Probabilistic AI only prepares the recommendation; deterministic services enforce identity, approval, execution and audit**

> Probabilistic AI prepares a cited recommendation; deterministic services enforce identity, policy, approval, execution, and audit.

### Components

| Component | Type | Owner |
| --- | --- | --- |
| Adjuster Workspace | Human interface | Claims Operations |
| Identity and Tenant Gateway | Deterministic control | Identity Engineering |
| Effective Policy Retrieval | Deterministic control | Claims Data |
| Claims Summary Model | Probabilistic AI | AI Engineering |
| Recommendation Policy Gate | Deterministic control | FDE Team |
| Human Approval Service | Deterministic control | Claims Platform |
| Claims-System Adapter | Protected action | Claims Platform |
| Immutable Audit Stream | Deterministic control | Security Operations |

### Trust boundaries

- Northstar user session to assistant service
- Assistant service to approved managed model endpoint
- Assistant service to claims and policy systems
- Protected action service to immutable audit store

### Control workflow

1. Authenticate the adjuster and enforce tenant and role scope.
2. Retrieve only effective policy evidence for the authorized claim.
3. Generate a schema-constrained cited summary and one allowed recommendation.
4. Apply deterministic recommendation and protected-action policy.
5. Require an explicit licensed-adjuster approval for every protected action.
6. Execute with an approver-bound token and idempotency key.
7. Write identity, evidence, versions, recommendation, approval, action, and result to the audit stream.

## 5. Forward deployed team and decisions rights

**Seven named roles and six single-accountable decision remove ambiguity at gp-live and rollback**

### Forward deployed team (6.5 FTE)

| Role | Named owner | Accountability | FTE |
| --- | --- | --- | ---: |
| Technical Deployment Lead | Jordan Kim | Integrated outcome, plan, decisions, risks, cutover, and handoff | 1.0 |
| Forward Deployed Engineer | Sam Rivera | End-to-end workflow, customer integration, and evidence | 2.0 |
| AI Engineer | Avery Chen | Retrieval, model behavior, evaluation, and guardrails | 1.0 |
| Platform Engineer | Morgan Lee | Environments, observability, reliability, and rollback | 1.0 |
| Security Engineer | Dana Brooks | Threat model, access, data protection, and security approval | 0.5 |
| Product Partner | Taylor Reed | Adoption, value measurement, and reusable product signals | 0.5 |
| Claims Subject-Matter Expert | Marcus Green | Ground truth, workflow acceptance, training, and quality review | 0.5 |

### Decision rights (RACI)

| Decision | Responsible | Accountable | Consulted | Informed |
| --- | --- | --- | --- | --- |
| Business outcome and rollout scope | Technical Deployment Lead, Product Partner | Business Owner | Claims Subject-Matter Expert, Finance Partner | Steering Committee |
| Architecture and technical exceptions | Forward Deployed Engineer, AI Engineer, Platform Engineer | Technical Deployment Lead | Security Engineer | Business Owner |
| Security risk acceptance | Security Engineer | Security Approver | Technical Deployment Lead, Data Owner | Business Owner |
| Protected claim action | Licensed Claims Adjuster | Claims Operations Owner | Claims Subject-Matter Expert | Audit and Compliance |
| Go-live or rollback | Technical Deployment Lead, Platform Engineer | Claims Operations Owner | Security Approver, Business Owner | Pilot Users, Support Team |
| Productization investment | Product Partner | Product Owner | Technical Deployment Lead, Platform Engineer, Security Engineer | FDE Portfolio Lead |

## 6. Security and operational readiness

**All 7 blocking controls and 4 executive approvals are in place**

### Readiness controls (7/7 pass)

| ID | Category | Owner | Evidence | Status |
| --- | --- | --- | --- | --- |
| C-01 | identity access | Identity Engineering | Cross-tenant, wrong-role, and expired-session tests fail closed | PASS |
| C-02 | data protection | Data Protection | Private boundary, minimization, retention, and PII log scan approved | PASS |
| C-03 | model guardrail | AI Security | Direct and indirect prompt-injection suite blocked protected actions | PASS |
| C-04 | human approval | Claims Platform | Bypass, replay, expired-token, and wrong-approver tests fail closed | PASS |
| C-05 | observability audit | Security Operations | Audit completeness and immutability tests pass | PASS |
| C-06 | reliability recovery | Site Reliability Engineering | Load, dependency-failure, idempotency, and rollback drills pass | PASS |
| C-07 | operations | Operations Owner | Runbook tabletop and primary/backup on-call review complete | PASS |

### Required approvals (4/4)

| Role | Name | Status |
| --- | --- | --- |
| Business Owner | Elena Ruiz | Approved |
| Technical Owner | Jordan Kim | Approved |
| Security Approver | Dana Brooks | Approved |
| Operations Owner | Morgan Lee | Approved |

**Open exceptions:** none

**Rollback action:** Disable claims_ai_assist_rollout, preserve evidence, reconcile uncertain writes, notify accountable owners, and continue the manual claims workflow.

## 7. Risk register

**No risk is open: 4 of 8 are mitigated and the rest are monitored against defined triggers**

**8 risks tracked; 0 open.** Highest score: R-01 (20).

| Risk | Score | Owner | Response | Status | Trigger | Contingency |
| --- | ---: | --- | --- | --- | --- | --- |
| R-01: Claims-system write API is not certified for the rollout window | 20 | Claims Platform Lead | MITIGATE | MITIGATED | Certification slips beyond milestone M-04 | Launch read-only assistance and defer protected writes |
| R-02: Cross-tenant authorization defect appears in preproduction | 20 | Security Lead | MITIGATE | MITIGATED | Any negative authorization test succeeds | Stop promotion and repair tenant enforcement |
| R-03: Effective-date metadata is incomplete for a rollout jurisdiction | 15 | Claims Data Lead | MITIGATE | MONITORED | Policy coverage falls below 100 percent | Remove the jurisdiction from scope and repair metadata |
| R-04: Training completion falls below 90 percent before a rollout wave | 12 | Claims Operations Lead | MITIGATE | MONITORED | Completion is below target three days before cutover | Limit the wave to trained adjusters and add office hours |
| R-05: p95 latency exceeds 12 seconds under rollout load | 12 | Site Reliability Lead | MITIGATE | MITIGATED | Two consecutive monitoring windows exceed the SLO | Disable the feature flag and continue manual handling |
| R-06: An executive requests enterprise-wide rollout before wave evidence | 12 | Technical Deployment Lead | AVOID | MONITORED | Requested cohort exceeds the approved wave boundary | Require a new scope decision and readiness review |
| R-07: Primary or backup on-call coverage is missing during cutover | 10 | Operations Owner | MITIGATE | MITIGATED | Any severity-one slot lacks both roles | Delay cutover or add approved coverage |
| R-08: Customer-specific adapter changes leak into shared platform code | 8 | Product Owner | AVOID | MONITORED | Shared-core pull request contains Northstar-only logic | Move logic to the isolated extension and review the contract |

## 8. Deployment plan and rollout boundary

**Wave 1 is bounded by cohort, claim ceiling, duration and a feature flag that falls back to the manual workflow**

**Wave 1 production rollout:** 75 trained licensed claims adjusters, maximum 1500 claims over 30 days. Feature flag `claims_ai_assist_rollout`; manual workflow available: true.

### Milestones

| ID | Milestone | Owner | Depends on | Exit evidence |
| --- | --- | --- | --- | --- |
| M-01 | Outcome and scope sign-off | Business Owner | - | Signed outcome, scope, non-goals, and rollout boundary |
| M-02 | Architecture and data readiness | Technical Deployment Lead | M-01 | Approved design, effective-policy coverage, and version manifest |
| M-03 | Evaluation and security approval | Security Approver | M-02 | All release gates and readiness controls pass |
| M-04 | Cutover readiness review | Claims Operations Owner | M-03 | Training, on-call, rollback, communications, and support evidence complete |
| M-05 | Wave 1 go-live | Technical Deployment Lead | M-04 | Feature flag enabled only for the approved cohort |
| M-06 | Hypercare and outcome review | Product Partner | M-05 | Thirty-day scorecard, incidents, adoption, value, and next-wave decision |
| M-07 | Operational handoff | Operations Owner | M-06 | Runbooks, dashboards, support ownership, and backlog accepted |

### Cutover checks

- Approved version manifest is pinned
- Only trained users are in the feature-flag cohort
- Primary and backup on-call owners are confirmed
- Rollback drill completed in under 10 minutes
- Manual claims workflow remains available

## 9. Reusable capabilities and productization

**Reuse is decided per capability: shared product and platform where it generalizes, isolated extension where it is Northstar-only**

### Reusable capability decisions

| Decision | Capability | Reuse boundary | Owner |
| --- | --- | --- | --- |
| PRODUCT | Prompt-injection evaluation pack | Versioned test contract with deployment-specific fixtures | AI Quality Product Owner |
| PRODUCT | Effective-policy retrieval pattern | Shared retrieval contract with configured jurisdiction and source connectors | Knowledge Platform Product Owner |
| PRODUCT | Protected-action audit schema | Shared identity, evidence, approval, action, and result schema | Security Product Owner |
| PLATFORM | Enterprise identity adapter framework | Shared adapter interface with customer-specific identity configuration | Identity Platform Owner |
| CONFIGURATION | Tenant claim-field mapping | Declarative mapping that cannot fork shared source | Implementation Configuration Owner |
| CUSTOM_EXTENSION | Northstar legacy mainframe adapter | Customer-funded isolated extension with review date 2027-03-31 | Northstar Integration Owner |

### Decision policy

| Outcome | Rule |
| --- | --- |
| APPROVE | All scorecard gates pass, safety evidence passes, blocking readiness controls pass, approvals are complete, and no risk is OPEN. |
| HOLD | Safety passes but a value, adoption, readiness, approval, or delivery condition fails. |
| PAUSE | Any unauthorized protected action, quality below the safety floor, cross-tenant exposure, or missing protected-action audit occurs. |

## Appendix - Source files

- `problem_value.json`
- `team_decisions.json`
- `architecture_approval.json`
- `readiness_deployment.json`
- `risk_register.csv`
- `reuse_scorecard.json`
- `pilot_results.csv`

_Generated 2026-12-31 11:01 by run.py. Every figure is calculated from the source files._
