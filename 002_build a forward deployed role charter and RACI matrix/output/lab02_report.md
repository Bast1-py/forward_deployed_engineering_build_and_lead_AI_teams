# Forward Deployed Lead: Charter and RACI Readiness Review
*Northstar Mutual Claims-Intake AI Deployment | Lab 02 | Generated 2026-12-02 19:51*

## Executive Summary

**Verdict: PROCEED.** 26 of 26 Governance Checks Passed (0 blocking Failure(s)).

- **Mission.** Lead Northstar Mutual from a validated claims-intake problem to a secure, measurable, and supportable AI deployment while preserving customer decision rights.
- **Customer Control.** The Customer is Accountable for 5 of 9 Decisions, Including go-live.
- **Risk Concentration.** Accountability is Concentrated: Claims Owner holds 4 of 9 'A' Assignments.
- **Capacity.** AI FDE Carries The Heaviest Execution Load (3 of 9 items Responsible).
- **Guardrail.** Claim Denials and Payments Stay With Humans; The Charter Sets a 100% Human-approval Target and Excludes Approving Either From The FDE Lead's Scope.

## 1. The Governance Baseline is Complete and Internally Consistent

| Area | Passed | Total |
|---|---|---|
| Charter | 16 | 16 |
| RACI | 6 | 6 |
| Governance | 4 | 4 |

## 2. The Customer Keeps The Decisions That Matter

| Delivery Decision | Accountable | Responsible |
|---|---|---|
| Approve discovery exit | Claims Owner | FDE Lead |
| Approve architecture baseline | FDE Lead | AI FDE |
| Create evaluation dataset | Adjuster Lead | AI FDE |
| Approve AI release criteria | FDE Lead | AI FDE |
| Approve security readiness | FDE Lead | Security FDE |
| Authorize production go-live | Claims Owner | FDE Lead |
| Own adoption and workflow change | Claims Owner | Deployment Strategist |
| Lead production incident response | FDE Lead | Platform FDE |
| Review business outcomes | Claims Owner | Deployment Strategist |

## 3. Accountability And Execution Load By Role

| Role | A | R | C | I |
|---|---|---|---|---|
| FDE Lead | 4 | 2 | 3 | 0 |
| AI FDE | 0 | 3 | 4 | 2 |
| Platform FDE | 0 | 1 | 3 | 5 |
| Security FDE | 0 | 1 | 6 | 2 |
| Deployment Strategist | 0 | 2 | 1 | 6 |
| Claims Owner | 4 | 0 | 4 | 1 |
| Adjuster Lead | 1 | 0 | 5 | 3 |

## 4. Success Will Br Measured On Four Pilot Metrics

| Metric | Target | Measurement Source |
|---|---|---|
| Median intake-to-assignment time | 6 hours or less during the pilot | Claims platform event timestamps |
| Claims returned for intake rework | 10% or less during the pilot | Claims operations quality report |
| Complete evidence-and-citation records | 95% or more of evaluated claims | AI evaluation and audit report |
| Human approval for claim denials and payments | 100% | Claims decision audit log |

## 5. Three Escalation Paths Protect Safety, Compliance and Delivery

| Trigger | Escalate To | Evidence Required |
|---|---|---|
| A proposed capability could approve or deny a claim, authorize payment, or send a customer decision without human approval | Claims Operations Owner and Security FDE | Affected workflow, proposed permission, control gap, user impact, and safer options |
| A security, regulatory, or data-boundary control cannot be met before the release date | Security and Compliance Lead | Control requirement, current gap, exposure, compensating controls, owner, and decision deadline |
| A critical dependency threatens the agreed outcome or milestone | Customer Sponsor and Technical Deployment Lead | Dependency, impact, attempted resolution, options, recommendation, and decision needed |

## Appendix: Decision Rights and Scope Boundaries

**Decision Rights**

- Approve the technical delivery baseline and changes within agreed scope
- Reject incomplete technical evidence and require remediation before review
- Pause deployment activity when a safety, security, reliability, or customer-control threshold is breached
- Recommend go-live; final production authorization remains with the Claims Operations Owner

**Out of Scope**

- Owning Northstar Mutual business policy
- Approving claim denials or payments
- Accepting regulatory risk on behalf of the customer
- Serving as the permanent production operations owner

## Appendix: Full Validation Scorecard

| Area | Check | Result | Detail |
|---|---|---|---|
| Charter | Field complete: role_id | PASS |  |
| Charter | Field complete: role_name | PASS |  |
| Charter | Field complete: mission | PASS |  |
| Charter | Field complete: primary_customer | PASS |  |
| Charter | Field complete: owned_outcomes | PASS |  |
| Charter | Field complete: key_activities | PASS |  |
| Charter | Field complete: decision_rights | PASS |  |
| Charter | Field complete: escalation_paths | PASS |  |
| Charter | Field complete: success_metrics | PASS |  |
| Charter | Field complete: out_of_scope | PASS |  |
| Charter | role_id is fde_lead | PASS | Found: 'fde_lead' |
| Charter | At Least Four Decision Rights | PASS | Found: 4 |
| Charter | Human Authority Over Claim Denials and Payment Preserved | PASS | out_of_scope must exclude approving claim denials and payment |
| Charter | Every Success Metric Has Target and Measurement Source | PASS |  |
| Charter | human-approval metric is set to 100% | PASS | Guardrail Metric For Denials and Payments |
| Charter | Every Escalation Path Has Triger, Owner and Evidence | PASS |  |
| RACI | Headers Match The Required Roles | PASS | Expected work_item + 7 roles |
| RACI | Contains 9 Delivery Decisions | PASS | Found: 9 |
| RACI | Work Items are Unique | PASS |  |
| RACI | Exactly one Accountable Role per Week Item | PASS |  |
| RACI | At Least One Responsible Role per Work Item | PASS |  |
| RACI | Only Valid RACI Codes (R, A, C, I) | PASS |  |
| Governance | Claims Owner is Accountable For Production go-live | PASS | Final Production Authorization Stays With The Customer |
| Governance | FDE Lead Recommends But is Not Accountable for go-live | PASS | Charter: 'Recommend go-live; Final Authorization Remains With The Claims Operations Owner' |
| Governance | Customer Holds Accountable on Business-outcome Decisions | PASS | Customer Roles Are Accountable on 5 of 9 items |
| Governance | Every Delivery Role is Responsible Somewhere | PASS |  |
