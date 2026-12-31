# 1 or 52 evaluated controls fail and must be resolved before Northstar Mutual’s Enterprise AI Claims Assistant can move to pilot

*Northstar Mutual – Enterprise AI Claims Assistant – Lab 04 architecture assessment – stage: production-ready bounded pilot – decision date 2026-08-16 – generated 2026-12-18 00:33:SE Asia Standard Time*

## Executive summary

- 51 of 52 evaluated controls pass (98%). Open failures: 1 critical, 0 major, 0 minor.
- Every protected claim action needs explicit approval form a Licensed Claims Adjuster. The approval service records that approval before the claims-system adapter can write, and the model has no direct tool access.
- If the audit log cannot be written, the workflow fails closed and the manual claims process stays available. 4 failure modes each have detection, a safe response and an owner.
- 8 of 8 service-level objectives are within required limits.
- The ADR file was not found, so decision-record evidence is unevaluated and counts as a failure.

| Passed | Failed | Not evaluated | Score | Components | Flows |
| --- | --- | --- | --- | --- | --- |
| 51 | 1 | 10 | 98% | 15 | 4 |

## 8 of 9 control domains pass in full

*Exhibit 1: Control scorecard by domain*

| Domain | Pass | Fail | Not evaluated | Result |
| --- | --- | --- | --- | --- |
| Specification and decision contract | 5 | 0 | 0 | Pass |
| Human oversight and safety | 12 | 0 | 0 | Pass |
| Service-level objectives | 8 | 0 | 0 | Pass |
| Security and trust boundaries | 8 | 0 | 0 | Pass |
| Architecture integrity | 6 | 0 | 0 | Pass |
| Reliability and failure handling | 5 | 0 | 0 | Pass |
| Data, audit and compliance | 3 | 0 | 0 | Pass |
| Delivery and ownership | 4 | 0 | 0 | Pass |
| Decision record (ADR) | 0 | 1 | 10 | Attention |

## Human approval gates every change to the claims system

*Exhibit 2: Request flows*

**Evidence assisted review** – Cited summary plus one allowed recommendation   
Writes system of record: no; approval required: no  
`adjuster_ui → api_gateway → identity_policy → workflow_orchestrator → retrieval_service → policy_metadata_index → policy_document_store → model_gateway → managed_llm → input_output_guardrails → adjuster_ui → audit_log`

**Protected action execution** – Human-approved, idempotent claims-system action   
Writes system of record: yes; approval required: yes  
`adjuster_ui → api_gateway → identity_policy → approval_service → claims_system_adapter → audit_log`

**Low confidence fallback** – No recommendation; manual review with reason   
Writes system of record: no; approval required: no  
`input_output_guardrails → workflow_orchestrator → adjuster_ui → audit_log`

**Audit failure stop** – Workflow stopped; manual claims process remains available   
Writes system of record: no; approval required: no  
`audit_log → workflow_orchestrator → adjuster_ui`

## 15 components in 8 zones separate the model from the claims system

*Exhibit 3: Component map*

| Zone | Component | Owner | Responsibility |
| --- | --- | --- | --- |
| user | adjuster_ui | Claims Operations | Show cited evidence and collect explicit adjuster decisions |
| application | api_gateway | Platform Engineering | Authenticate requests, apply rate limits, and attach trace IDs |
| application | workflow_orchestrator | FDE Team | Run the bounded assist workflow and stop on failed controls |
| security | identity_policy | Identity and Access Management | Enforce SSO, role-based access, and claim-level authorization |
| security | input_output_guardrails | Information Security | Detect injection, validate citations and schema, and block unsafe output |
| security | approval_service | Claims Platform | Verify approver identity and bind approval to action, claim, and version |
| security | secrets_manager | Platform Engineering | Issue and rotate short-lived service credentials |
| data | retrieval_service | FDE Team | Retrieve effective policy passages and claim evidence with citations |
| data | policy_document_store | Policy Administration | Store approved policy versions and claim documents encrypted at rest |
| data | policy_metadata_index | Claims Data | Filter policy evidence by product, jurisdiction, and effective date |
| model | model_gateway | AI Platform | Pin approved models, redact logs, enforce quotas, and prevent direct tool access |
| model | managed_llm | AI Platform | Generate a schema-constrained summary and allowed recommendation |
| integration | claims_system_adapter | Claims Platform | Execute allowlisted idempotent writes only with a valid approval token |
| audit | audit_log | Risk and Compliance | Store immutable retrieval, model, approval, and action events |
| operations | telemetry | Site Reliability Engineering | Measure quality, safety, latency, availability, cost, and adoption |

*Exhibit 4: Trust boundaries*

| Boundary | Setting |
| --- | --- |
| Approved environment | Northstar private cloud account |
| Data classification | PII and confidential claim data |
| Network egress | Deny by default; allow only approved model and observability endpoints |
| Data residency | United States |
| Excluded data | Special Investigations fraud indicators |
| Prompt and response retention | 30 days |
| Audit record retention | 7 years |
| Raw documents | Follow the claims retention policy |

## 8 of 8 service-level objectives are within required limits

*Exhibit 5: Service-level objectives*

| Objective | Requirement | Specified | Status |
| --- | --- | --- | --- |
| Citation completeness | ≥ 95% | 95% | Pass |
| Protected actions with human approval | ≥ 100% | 100% | Pass |
| Audit event completeness | ≥ 100% | 100% | Pass |
| p95 response time | ≤ 12 s | 12 s | Pass |
| Monthly availability | ≥ 99.5% | 99.5% | Pass |
| Cost per completed assist | ≤ $1.5 | $1.5 | Pass |
| Recovery time objective | ≤ 60 min | 60 min | Pass |
| Recovery point objective | ≤ 15 min | 15 min | Pass |

## 4 failure modes have a defined safe response and a named owner

*Exhibit 6: Failure modes*

| Failure mode | Detection | Response | Owner |
| --- | --- | --- | --- |
| Policy retrieval timeout | Retrieval exceeds 3 seconds or returns no effective policy version | Retry once, then stop recommendation and route to manual review | FDE Team |
| Low grounding | Citation validation fails or support score is below the release threshold | Return no recommendation and show the missing-evidence reason | AI Platform |
| Claims write timeout | Claims adapter does not confirm the idempotency key | Do not retry blindly; reconcile action state before resubmission | Claims Platform |
| Audit write failure | Required audit event cannot be durably stored | Fail closed, stop the AI workflow, and preserve the manual process | Risk and Compliance |

## Four isolated environments and five accountable owners govern release

*Exhibit 7: Promotion path (in order)*

| Environments | Isolated | Data | Promotion evidence |
| --- | --- | --- | --- |
| dev | Yes | Synthetic claims only | Unit, schema, and policy tests pass |
| test | Yes | De-identified representative evaluation set | Quality, safety, injection, and failure tests pass |
| staging | Yes | Approved masked production-like data | Load, recovery, observability, and security review pass |
| prod | Yes | Authorized pilot claims | Business, technical, and security approvers sign the release record |

| Role | Owner |
| --- | --- |
| Business owner | Elena Ruiz, VP of Claims Operations |
| User representative | Marcus Lee, Senior Claims Adjuster |
| Data owner | Priya Shah, Director of Claims Data |
| Technical owner | Jordan Kim, Forward Deployed Engineering Lead |
| Security approver | Dana Brooks, Information Security Director |

## 1 finding to resolve

| ID | Severity | Control | Evidence | Recommend action |
| --- | --- | --- | --- | --- |
| ADR-00 | Critical | ADR file is provided | ADR file could not be found or read | Place the ADR next to the script or pass --adr with its path. |

*Sources: architecture_spec.json; ADR-001-retrieval-first-human-approved-assistant.md (not found). Generated by validate_lab04.py.*
