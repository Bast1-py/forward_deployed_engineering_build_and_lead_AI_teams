from __future__ import annotations

import argparse, html, json, re, sys
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from pathlib import Path


# stage 1: configurasi
ROOT = Path(__file__).resolve().parent
DEFAULT_SPEC = ROOT / "architecture_spec.json"
DEFAULT_ADR = ROOT / "ADR-001-retrieval-first-human-approved-assistant.md"
DEFAULT_OUTPUT = ROOT / "output"
REPORT_STEM = "lab04_report"


REQUIRED_SECTIONS = {
    'metadata', 'decision_contract', 'non_functional_requirements',
    'trust_boundaries', 'components', 'flows', 'controls',
    'failure_modes', 'environments', 'ownership'
}

REQUIRED_COMPONENTS = {
    'adjuster_ui', 'api_gateway', 'identity_policy', 'workflow_orchestrator',
    'retrieval_service', 'policy_metadata_index', 'policy_document_store',
    'model_gateway', 'managed_llm', 'input_output_guardrails', 'approval_service',
    'claims_system_adapter', 'audit_log', 'telemetry', 'secrets_manager'
}

CROSS_CUTTING_COMPONENTS = {'telemetry', 'secrets_manager'}
EXPECTED_ACTIONS = {'request_evidence', 'continue_review', 'escalate'}
EXPECTED_ENVIRONMENTS = ('dev', 'test', 'staging', 'prod')
REQUIRED_OWNERS = {
    'business_owner', 'user_representative',
    'data_owner', 'technical_owner', 'security_approver'
}

REQUIRED_FAILURES = {
    'policy_retrieval_timeout', 'low_grounding',
    'claims_write_timeout', 'audit_write_failure'
}

ADR_HEADINGS = {
    'Context', 'Decision', 'Decision Drivers',
    'Alternatives Considered', 'Consequences',
    'Validation and Rollback', 'Revisit Triggers'
}

ADR_EVIDENCE = {
    'accepted status': "**Status:** Accepted for bounded pilot",
    'retrieval-first decision': "retrieval-first architecture",
    'separate approval path': 'separate deterministic approval and execution path',
    'no direct model tools': 'no direct access to the claims-system adapter',
    'fail-closed behavior': 'fails closed',
    'manual fallback': 'manual claims process remains available',
    'rollback trigger': 'unauthorized protected action',
    'trade-off': 'more components increase latency'
}

PLACEHOLDER = re.compile(r"\b(todo|tbd|fixme)\b", re.IGNORECASE)
D_GOV = "Specification and decision contract"
D_SAF = "Human oversight and safety"
D_SLO = "Service-level objectives"
D_SEC = "Security and trust boundaries"
D_ARC = "Architecture integrity"
D_REL = "Reliability and failure handling"
D_DAT = "Data, audit and compliance"
D_DEL = "Delivery and ownership"
D_ADR = "Decision record (ADR)"
DOMAINS = (D_GOV, D_SAF, D_SLO, D_SEC, D_ARC, D_REL, D_DAT, D_DEL, D_ADR)
SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}
ZONE_ORDER = ("user", "application", "security", "data", "model", "integration", "audit", "operations")


@dataclass(frozen=True)
class Slo:
    key: str
    label: str
    op: str
    limit: float
    prefix: str = ""
    suffix: str = ""

    def requirement(self) -> str:
        symbol = "\u2265" if self.op == "min" else "\u2264"
        return f"{symbol} {self.prefix}{self.limit:g}{self.suffix}"

    def show(self, value: Any) -> str:
        n = number(value)
        return "missing" if n is None else f"{self.prefix}{n:g}{self.suffix}"

    def met(self, value: Any) -> bool:
        n = number(value)
        if n is None:
            return False
        return n >= self.limit if self.op == "min" else n <= self.limit


SLOS = (
    Slo("citation_completeness_percent_min", "Citation completeness", "min", 95, suffix="%"),
    Slo("protected_action_human_approval_percent", "Protected actions with human approval", "min", 100, suffix="%"),
    Slo("audit_event_completeness_percent", "Audit event completeness", "min", 100, suffix="%"),
    Slo("p95_response_seconds_max", "p95 response time", "max", 12, suffix=" s"),
    Slo("monthly_availability_percent_min", "Monthly availability", "min", 99.5, suffix="%"),
    Slo("cost_usd_per_completed_assist_max", "Cost per completed assist", "max", 1.5, prefix="$"),
    Slo("recovery_time_objective_minutes_max", "Recovery time objective", "max", 60, suffix=" min"),
    Slo("recovery_point_objective_minutes_max", "Recovery point objective", "max", 15, suffix=" min"),
)

@dataclass(frozen=True)
class Check:
    id: str
    domain: str
    title: str
    status: str
    severity: str
    evidence: str
    remediation: str = ""


class CheckList:
    def __init__(self) -> None:
        self.items: list[Check] = []

    def add(self, cid: str, domain: str, title: str, ok: bool, severity: str, evidence: str, fix: str) -> None:
        self.items.append(Check(cid, domain, title, "pass" if ok else "fail", severity, evidence, "" if ok else fix))

    def skip(self, cid: str, domain: str, title: str, severity: str, reason: str) -> None:
        self.items.append(Check(cid, domain, title, "skip", severity, reason))


# stage 2: small helpers
def incomplete(value: Any) -> bool:
    # True when an artifact contains blanks or TODO/TBD/FIXME placeholders
    if isinstance(value, str):
        return not value.strip() or bool(PLACEHOLDER.search(value))
    if isinstance(value, list):
        return not value or any(incomplete(item) for item in value)
    if isinstance(value, dict):
        return not value or any(incomplete(item) for item in value.values())
    return value is None


def dig(obj: Any, *keys: str, default: Any = None) -> Any:
    # safe nested dict lookup that never raises on malformed input.
    for key in keys:
        if isinstance(obj, dict) and key in obj:
            obj = obj[key]
        else:
            return default

    return obj


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def as_dicts(value: Any) -> list[Any]:
    return [item for item in as_list(value) if isinstance(item, dict)]

def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}

def number(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)

def names(items: Any) -> str:
    cleaned = sorted(str(i) for i in items)
    return ", ".join(cleaned) if cleaned else "none"

def precedes(path: list[Any], first: str, second: str) -> bool:
    return first in path and second in path and path.index(first) < path.index(second)

def pretty(text: str) -> str:
    return text.replace("_", " ").capitalize()

def plural(n: int, singular: str, plural_form: str | None = None) -> str:
    return f"{n} {singular if n == 1 else (plural_form or singular + 's')}"


# stage 3: validation
def check_architecture(spec: dict[str, Any]) -> list[Check]:
    c = CheckList()
    present = set(spec)

    # specification and decision contract
    missing = REQUIRED_SECTIONS - present
    c.add("GOV-01", D_GOV, "All ten architecture sections are present", not missing, "critical",
          f"Missing: {names(missing)}" if missing else f"{len(REQUIRED_SECTIONS)} of {len(REQUIRED_SECTIONS)} sections found",
          f"Add the missing sections: {names(missing)}.")

    blanks = sorted(s for s in REQUIRED_SECTIONS & present if incomplete(spec[s]))
    c.add(
        "GOV-02", D_GOV, "No sections blanks or TODO/TBD/FIXME placeholders",
        not blanks, "critical", f"Incomplete: {names(blanks)}" if blanks else "All sections are fully populated",
        f"Complete these sections: {names(blanks)}."
    )

    contract = as_dict(spec.get("decision_contract"))
    allowed = set(as_list(contract.get("allowed_recommendations")))

    c.add(
        "GOV-03", D_GOV, "Allowed recommendations remain request_evidence, continue_review, escalate",
        allowed == EXPECTED_ACTIONS, "critical", f"Found: {names(allowed)}",
        "Restrict allowed_recommendations to exactly the three approved actions."
    )

    protected = set(as_list(contract.get("protected_actions")))
    overlap = protected & allowed
    c.add(
        'GOV-04', D_GOV, 'Protected actions are defined and never offered as model recommendations',
        bool(protected) and not overlap, 'critical', f"{len(protected)} protected actions; overlap with recommendations: {names(overlap)}",
        'Define protected_actions and keep them disjoint from allowed_recommendations.'
    )

    decision_date = dig(spec, 'metadata', 'decision_date')
    try:
        date.fromisoformat(str(decision_date))
        valid_date = True
    except ValueError:
        valid_date = False
    stage = dig(spec, 'metadata', 'architecture_stage')
    c.add(
        'GOV-05', D_GOV, 'Metadata carries a valid ISO decision date and a declared stage',
        valid_date and not incomplete(stage), 'minor',
        f"decision_date = {decision_date!r}; architecture_stage = {stage!r}",
        'Use an ISO date (YYYY-MM-DD) and state the architecture stage.'
    )

    # Human oversight and safety
    approval = as_dict(contract.get('human_approval'))
    c.add(
        'SAF-01', D_SAF, 'Protected claim actions require explicit approval',
        approval.get('required') is True, "critical", f"required = {approval.get('required')!r}",
        'Set human_approval.required to true.'
    )

    c.add(
        'SAF-02', D_SAF, 'Approver role is Licensed Claims Adjuster',
        approval.get('role') == 'Licensed Claims Adjuster', 'critical', f"role = {approval.get('role')!r}",
        "Set human_approval.role to 'Licensed Claims Adjuster'."
    )

    c.add(
        'SAF-03', D_SAF, "approval_service enforces human approval",
        approval.get('enforced_by') == "approval_service", "critical",
        f"enforced_by = {approval.get('enforced_by')!r}",
        "Set human_approval.enforced_by to 'approval_service'."
    )

    c.add(
        "SAF-04", D_SAF, "Approval is recorded before the claims_system_adapter acts",
        approval.get("approval_recorded_before") == "claims_system_adapter", "critical",
        f"approval_recorded_before = {approval.get('approval_recorded_before')!r}",
        "Set approval_recorded_before to 'claims_system_adapter'."
    )

    flows = {f.get("id"): f for f in as_dicts(spec.get("flows"))}
    protected_flow = flows.get('protected_action_execution', {})
    assist_flow = flows.get('evidence_assisted_review', {})
    ppath = as_list(protected_flow.get('path'))
    apath = as_list(assist_flow.get('path'))

    c.add(
        "SAF-05", D_SAF, "Protected-action flow requires approval and flags its system-of-record write",
        protected_flow.get('approval_required') is True and protected_flow.get('writes_system_of_record') is True,
        'critical',
        f"approval_required = {protected_flow.get('approval_required')!r}; "
        f"writes_system_of_record = {protected_flow.get('writes_system_of_record')!r}",
        "Set approval_required and writes_system_of_record to true on protected_action_execution."
    )

    c.add(
        "SAF-06", D_SAF, "approval_service precedes claims_system_adapter on the protected path",
        precedes(ppath, "approval_service", 'claims_system_adapter'),
        'critical', "Path: " + " > ".join(map(str, ppath)) if ppath else "protected_action_execution flow not found",
        'Recorder the path so approval_service comes before claims_system_adapter.'
    )

    c.add(
        "SAF-07", D_SAF, 'Evidence-assisted review never writes to the system of record',
        assist_flow.get('writes_system_of_record') is False, 'critical',
        f"writes_system_of_record = {assist_flow.get('writes_system_of_record')!r}",
        "Set writes_system =_of_record to False on evidence_assisted_review."
    )

    c.add(
        "SAF-08", D_SAF, "The model never appears on the protected-action path",
        bool(ppath) and 'managed_llm' not in ppath and 'model_gateway' not in ppath, 'critical',
        'Model components absent from protected path' if 'managed_llm' not in ppath else 'managed_llm is on the protected path',
        'Remove model components from protected_action_execution.'
    )

    c.add(
        "SAF-09", D_SAF, 'Model output passes model_gateway, then guardrails, before reaching the adjuster',
        precedes(apath, 'model_gateway', 'managed_llm') and precedes(apath, 'managed_llm', 'input_output_guardrails'),
        "major", "Path: " + " > ".join(map(str, apath)) if apath else "evidence_assisted_review flow not found",
        "Order the path model_gateway > managed_llm > input_output_guardrails."
    )

    execution = as_dict(dig(spec, "controls", "execution"))
    c.add(
        "SAF-10", D_SAF, "The model has no direct tool access",
        execution.get('direct_model_tool_access') is False, 'critical',
        f"direct_model_tool_access = {execution.get('direct_model_tool_access')!r}",
        'Set direct model_tool_access to false.'
    )

    c.add(
        "SAF-11", D_SAF, 'Execution allowlist matches the three approved recommendations',
        set(as_list(execution.get('allowlisted_actions'))) == EXPECTED_ACTIONS, 'critical',
        f"Found: {names(as_list(execution.get('allowlisted_actions')))}",
        "Limit allowlisted_actions to request_evidence, continue_review and escalate."
    )

    c.add(
        "SAF-12", D_SAF, "Writes need an approval token and an idempotency key",
        execution.get('approval_token_required_for_writes') is True and execution.get('idempotency_keys_required') is True,
        'critical', f"approval_token_required_for_writes = {execution.get('approval_token_required_for_writes')!r}; "
        f"idempotency_keys_required = {execution.get('idempotency_keys_required')!r}",
        'Require both an approval token and idempotency keys for system-of-record writes.'
    )

    # service-level objectives
    nfr = as_dict(spec.get('non_functional_requirements'))
    for index, slo in enumerate(SLOS, start=1):
        value = nfr.get(slo.key)
        c.add(
            f"SLO-{index:02d}", D_SLO, f"{slo.label} {slo.requirement()}", slo.met(value),
            'critical' if 'approval' in slo.key or "audit" in slo.key else "major",
            f"Specified: {slo.show(value)}", f"Set {slo.key} to met {slo.requirement()}."
        )


    # security and trust boundaries
    boundaries = as_dict(spec.get('trust_boundaries'))
    c.add("SEC-01", D_SEC, "Network egress is deny by default", "deny by default" in str(boundaries.get('network_egress', "")).lower(),
          'critical', f"network_egress = {boundaries.get('network_egress')!r}",
          "State 'Deny by default' and list allowed endpoints.")

    excluded = " ".join(map(str, as_list(boundaries.get("restricted_data_excluded")))).lower()
    c.add(
        "SEC-02", D_SEC, 'Restricted fraud indicators stay excluded from the pilot', "fraud"
        in excluded, "critical", f"Excluded data: {excluded or 'none'}",
        "Add special Investigations fraud indicators to restricted_data_excluded."
    )

    model = as_dict(dig(spec, "controls", "model"))
    c.add(
        "SEC-03", D_SEC, 'Customer data is not used for model training',
        model.get("training_on_customer_data") is False, 'critical',
        f"training_on_customer_data = {model.get('training_on_customer_data')!r}",
        "Set training_on_customer_data to false."
    )

    model_flags = ("approved_model_allowlist", "schema_validation", "citation_validation", "prompt_injection_detection")
    model_off = [k for k in model_flags if model.get(k) is not True]
    c.add(
        "SEC-04", D_SEC, "Model allowlist, schema, citation and injection controls are on",
        not model_off, "major", f"Disabled or missing: {names(model_off)}" if model_off else "All four controls enabled",
        f"Enable: {names(model_off)}."
    )

    identity = as_dict(dig(spec, 'controls', 'identity'))
    id_flags = ("sso_required", "least_privilege", "claim_level_authorization")
    id_off = [k for k in id_flags if identity.get(k) is not True]
    short_lived = "short-lived" in str(identity.get("service_credentials", "")).lower()
    c.add(
        "SEC-05", D_SEC, "SSO, least privilege, claim-level authorization and short-lived credentials", not id_off and short_lived,
        'critical', f"Disabled or missing: {names(id_off)}; short-lived credentials: {short_lived}",
        "Enable all identity controls and issue short-lived service credentials."
    )

    data = as_dict(dig(spec, 'controls', 'data'))
    enc_off = [k for k in ("encryption_in_transit", "encryption_at_rest") if data.get(k) is not True]
    c.add(
        "SEC-06", D_SEC, "Data is encrypted in transit and at rest", not enc_off, 'critical',
        f"Disabled or missing: {names(enc_off)}" if enc_off else "Both enabled", f"Enabled: {names(enc_off)}."
    )
    c.add(
        "SEC-07", D_SEC, "Pill is redacted from operational logs",
        data.get('pii_redacted_from_operational_logs') is True, "major",
        f"pii_redacted_from_operational_logs = {data.get('pii_redacted_from_operational_logs')!r}",
        "Redacted PII before it reaches operational logs."
    )

    envs = as_dicts(spec.get('environments'))
    not_isolated = [e.get('name', '<unnamed>') for e in envs if e.get('isolated') is not True]
    c.add(
        "SEC-08", D_SEC, 'Every environment is isolated', bool(envs) and not not_isolated, 'major',
        f"Not isolated: {names(not_isolated)}" if not_isolated else f"{len(envs)} environments isolated",
        'Set isolated to true for every environment.'
    )


    # Architecture integrity
    components = as_dicts(spec.get('components'))
    ids = [comp.get('id') for comp in components]
    known = {i for i in ids if isinstance(i, str)}
    missing_components = REQUIRED_COMPONENTS - known
    c.add(
        "ARC-01", D_ARC, "All 15 required components are defined", not missing_components, 'critical',
        f"Missing: {names(missing_components)}" if missing_components else f"{len(known)} components defined",
        f"Add components: {names(missing_components)}."
    )

    dupes = sorted({str(i) for i in ids if ids.count(i) > 1})
    c.add(
        "ARC-02", D_ARC, 'Component IDs are unique', not dupes, 'major',
        f"Duplicates: {names(dupes)}" if dupes else "No duplicates", 'Rename duplicated component IDs.'
    )

    gaps = [f"{comp.get('id', '<unknown>')}.{field}" for comp in components
            for field in ('id', 'zone', 'owner', 'responsibility') if incomplete(comp.get(field))]
    c.add(
        "ARC-03", D_ARC, "Every component has an id, zone, owner and responsibility", not gaps, 'major',
        f"Gaps: {names(gaps)}" if gaps else "All components fully described",
        f"Fill in: {names(gaps)}."
    )

    unknown_refs = sorted({f"{fid}: {p}" for fid, flow in flows.items()
                           for p in as_list(flow.get('path')) if p not in known})
    c.add(
        "ARC-04", D_ARC, 'Flows references only defined components', not unknown_refs, 'major',
        f'Unknown: {names(unknown_refs)}' if unknown_refs else f"{len(flows)} flows resolve to defined components",
        'Define the unknown components or correct the flow paths.'
    )

    no_audit = sorted(str(fid) for fid, flow in flows.items() if "audit_log" not in as_list(flow.get('path')))
    c.add(
        "ARC-05", D_ARC, 'Every flows ends in an audit record', not no_audit, 'critical',
        f'Flows without audit_log: {names(no_audit)}' if no_audit else 'audit_log appears in every flow',
        'Add audit_log to each flow path.'
    )

    referenced = {p for flow in flows.values() for p in as_list(flow.get('path'))}
    orphans = known - referenced - CROSS_CUTTING_COMPONENTS
    c.add(
        "ARC-06", D_ARC, "No component is orphaned from every flow (excluding telemetry and secrets)",
        not orphans, 'minor', f"Orphans: {names(orphans)}" if orphans else 'Every request-path component is used',
        f"Use or remove: {names(orphans)}."
    )


    # Reliability and failure handling
    failures = {f.get('id'): f for f in as_dicts(spec.get('failure_modes'))}
    missing_failures = REQUIRED_FAILURES - set(failures)
    c.add(
        "REL-01", D_REL, 'The four required modes are covered', not missing_failures, 'critical',
        f"Missing: {names(missing_failures)}" if missing_failures else f"{len(failures)} failure modes defined",
        f"Add: {names(missing_failures)}."
    )

    thin = sorted(str(fid) for fid, f in failures.items()
                  if any (incomplete(f.get(k)) for k in ('detection', 'response', 'owner')))
    c.add(
        "REL-02", D_REL, 'Each failure mode has a detection rule, a response and an owner', not thin,
        'major', f"Incomplete: {names(thin)}" if thin else "All failure modes fully described",
        f"Complete: {names(thin)}."
    )

    audit = as_dict(dig(spec, 'controls', 'audit'))
    c.add(
        "REL-03", D_REL, 'Audit failure behavior is fail_closed', audit.get('audit_failure_behavior') == 'fail_closed', 'critical',
        f"audit_failure_behavior = {audit.get('audit_failure_behavior')!r}",
        'Set audit_failure_behavior to fail_closed.'
    )

    audit_response = str(dig(failures, 'audit_write_failure', 'response', default="")).lower()
    c.add(
        "REL-04", D_REL, 'Audit failure fails closed while preserving the manual workflow', 'fail closed'
        in audit_response and 'manual' in audit_response, 'critical', f"Response: {audit_response or 'not defined'}",
        'State that the AI workflow fails closed and the manual process is preserved.'
    )

    write_response = str(dig(failures, 'claims_write_timeout', 'response', default="")).lower()
    c.add(
        "REL-05", D_REL, 'Claims write timeouts are reconciled, not blindly retried', 'reconcile'
        in write_response, 'major', f"Response: {write_response or 'not defined'}",
        'Require state reconciliation before any resubmission.'
    )


    # data, audit, and compliance
    c.add(
        "DAT-01", D_DAT, 'Effective-date filtering is required for policy evidence',
        data.get('effective_date_filter_required') is True, 'major',
        f"effective_date_filter_required = {data.get('effective_date_filter_required')!r}",
        'Require effective-date filtering in retrieval.'
    )

    audit_off = [
        k for k in ('immutable', 'trace_id_end_to_end', 'record_retrieval_model_approval_action')
        if audit.get(k) is not True
    ]

    c.add(
        "DAT-02", D_DAT, 'Audit is immutable, traced end to end and records retrieval, model, approval and action',
        not audit_off, 'critical', f"Disable or missing: {names(audit_off)}" if audit_off else 'All three enabled',
        f"Enable: {names(audit_off)}."
    )

    retention = as_dict(boundaries.get('retention'))
    days, years = number(retention.get('prompt_and_response_days')), number(retention.get('audit_record_years'))
    c.add(
        "DAT-03", D_DAT, 'Data residency and retention periods are stated',
        not incomplete(boundaries.get('data_residency')) and bool(days and days > 0) and bool (years and years > 0),
        'major', f"Residency: {boundaries.get('data_residency')!r}; prompts/response: {days} days; audit records: {years} years",
        'State data residency and positive retention periods.'
    )


    # delivery and ownership
    env_names = [e.get('name') for e in envs]
    c.add(
        "DEL-01", D_DEL, 'Environments are dev, test, staging and prod',
        set(env_names) == set(EXPECTED_ENVIRONMENTS) and len(env_names) == len(EXPECTED_ENVIRONMENTS), 'major',
        f"Found: {names(env_names)}", 'Define exactly dev, test, staging and prod.'
    )

    env_gaps = [f"{e.get('name', '<unnamed>')}.{k}" for e in envs for k in ('data', 'promotion_evidence')
                if incomplete(e.get(k))]
    c.add(
        "DEL-02", D_DEL, 'Each environment names its data and promotion evidence', not env_gaps, 'major',
        f"Gaps: {names(env_gaps)}" if env_gaps else 'All environments fully described', f"Fill in: {names(env_gaps)}."
    )

    prod = next(
        (
            e for e in envs if e.get('name') == 'prod'
        ), {}
    )
    prod_evidence = str(prod.get('promotion_evidence', "")).lower()
    c.add(
        "DEL-03", D_DEL, 'Production release needs business, technical and security sign-off',
        all(word in prod_evidence for word in ('business', 'technical', 'security')), 'major',
        f"Evidence: {prod_evidence or 'not defined'}", 'Require all three approvers on the release record.'
    )

    owners = as_dict(spec.get('ownership'))
    c.add(
        "DEL-04", D_DEL, 'All five accountable owner roles are named',
        set(owners) == REQUIRED_OWNERS and not incomplete(list(owners.values())), 'major',
        f"Roles: {names(owners)}", f"Name an owner for each of: {names(REQUIRED_OWNERS)}."
    )


    return c.items



def check_adr(text: str | None) -> list[Check]:
    c = CheckList()
    c.add(
        "ADR-00", D_ADR, 'ADR file is provided', text is not None, 'critical', 'ADR file loaded' if text is not None else "ADR file could not be found or read",
        'Place the ADR next to the script or pass --adr with its path.'
    )

    if text is None:
        for cid, title in [("ADR-01", "ADR contains all seven required headings"),
                           *[(f"ADR-{i:02d}", f"ADR evidences: {label}") for i, label in enumerate(ADR_EVIDENCE, 2)],
                           (f"ADR-{len(ADR_EVIDENCE) + 2:02d}", 'ADR compares at least three alternatives')]:

            c.skip(cid, D_ADR, title, 'major', 'Not evaluated because the ADR file is missing')
        return c.items

    headings = set(re.findall(r"^## (.+)$", text, flags=re.MULTILINE))
    missing = ADR_HEADINGS - headings
    c.add(
        "ADR-01", D_ADR, 'ADR contains all seven required headings', not missing, 'major',
        f"Missing: {names(missing)}" if missing else "All seven headings found", f"Add headings: {names(missing)}.",
        )

    lower = text.lower()
    for index, (label, phrase) in enumerate(ADR_EVIDENCE.items(), start=2):
        found = phrase.lower() in lower
        c.add(
            f"ADR-{index:02d}", D_ADR, f"ADR evidences: {label}", found, 'critical' if label in{'accepted status', 'no direct model tools', 'fail-closed behavior'} else 'major',
            f"Found phrase: {phrase!r}" if found else f"Phrase not found: {phrase!r}",
            f"Include the wording: {phrase!r}."
        )

    alternatives = re.findall(r"^### (.+)$", text, flags=re.MULTILINE)
    c.add(f"ADR-{len(ADR_EVIDENCE) + 2:02d}", D_ADR, 'ADR compares at least three alternatives',
          len(alternatives) >= 3, 'major', f"{len(alternatives)} alternatives found (### headings)",
          "Document at least three alternatives under '### ' headings.")

    return c.items


# stage 4: Report model
@dataclass
class Report:
    spec: dict[str, Any]
    checks: list[Check]
    spec_path: Path
    adr_path: Path
    adr_found: bool
    generated_at: str


    def count(self, status: str) -> int:
        return sum(1 for c in self.checks if c.status == status)

    @property
    def passed(self) -> int:
        return self.count('pass')

    @property
    def failed(self) -> int:
        return self.count('fail')

    @property
    def skipped(self) -> int:
        return self.count('skip')


    @property
    def evaluated(self) -> int:
        return self.passed + self.failed

    @property
    def score(self) -> int:
        return round(100 * self.passed / self.evaluated) if self.evaluated else 0

    @property
    def ok(self) -> bool:
        return self.failed == 0 and self.adr_found



    def domain_stats(self) -> list[tuple[str, int, int, int]]:
        rows = []

        for domain in DOMAINS:
            items = [c for c in self.checks if c.domain == domain]
            rows.append(
                (
                    domain, sum(c.status == 'pass' for c in items),
                    sum(c.status == 'fail' for c in items),
                    sum(c.status == 'skip' for c in items)
                )
            )

        return rows



    def domain_ok(self, domain: str) -> bool:
        return all(c.status == 'pass' for c in self.checks if c.domain == domain)


    def failures(self) -> list[Check]:
        return sorted((c for c in self.checks if c.status == 'fail'),
                      key=lambda c: (SEVERITY_RANK[c.severity], c.id))


    def meta(self, key: str, default: str = "") -> str:
        return str(dig(self.spec, 'metadata', key, default=default))

    def slo_rows(self) -> list[tuple[Slo, str, bool]]:
        nfr = as_dict(self.spec.get("non_functional_requirements"))
        return [(s, s.show(nfr.get(s.key)), s.met(nfr.get(s.key))) for s in SLOS]


def headline(r: Report) -> str:
    who = f"{r.meta('customer', 'The customer')}\u2019s {r.meta('initiative', 'AI assistant')}"

    if r.failed == 0 and r.skipped == 0:
        return f"{who} passes all {r.evaluated} architecture controls and is ready for the pilot release gate"

    if r.failed == 0:
        return f"{who} passes all {r.evaluated} evaluated controls, but {r.skipped} remain unevaluated"

    return (f"{r.failed} or {r.evaluated} evaluated controls fail and must be resolved "
            f"before {who} can move to pilot")


def summary_points(r: Report) -> list[str]:
    sev = {k: sum(1 for c in r.failures() if c.severity == k) for k in SEVERITY_RANK}
    points = [f"{r.passed} of {r.evaluated} evaluated controls pass ({r.score}%). Open failures: "
              f"{sev['critical']} critical, {sev['major']} major, {sev['minor']} minor."]
    role = dig(r.spec, 'decision_contract', 'human_approval', 'role', default='licensed adjuster')

    if r.domain_ok(D_SAF):
        points.append(f"Every protected claim action needs explicit approval form a {role}. The approval service "
                      "records that approval before the claims-system adapter can write, and the model has no direct tool access.")

    else:
        bad = [c.id for c in r.failures() if c.domain == D_SAF]
        points.append(f"Human oversight has gaps in {len(bad)} control(s) ({', '.join(bad)}); close these first.")

    failure_count = len(as_dicts(r.spec.get('failure_modes')))

    if r.domain_ok(D_REL) and r.domain_ok(D_DAT):
        points.append(f"If the audit log cannot be written, the workflow fails closed and the manual claims process stays "
                      f"available. {plural(failure_count, 'failure mode')} each have detection, a safe response and an owner.")

    else:
        bad = [c.id for c in r.failures() if c.domain in (D_REL, D_DAT)]
        points.append(f"Reliability and audit controls have gaps ({', '.join(bad)}).")

    met = sum(1 for _, _, ok in r.slo_rows() if ok)
    points.append(f"{met} of {len(SLOS)} service-level objectives are within required limits.")

    if not r.adr_found:
        points.append('The ADR file was not found, so decision-record evidence is unevaluated and counts as a failure.')

    elif r.domain_ok(D_ADR):
        points.append("The ADR is accepted for the bounded pilot and evidences the retrieval-first, human-approved design.")

    else:
        points.append('The ADR is missing required evidence; see the findings for the exact wording expected.')

    return points


def zone_groups(spec: dict[str, Any]) -> list[tuple[str, list[dict[str, Any]]]]:
    zones: dict[str, list[dict[str, Any]]] = {}

    for comp in as_dicts(spec.get('components')):
        zones.setdefault(str(comp.get('zone', 'unassigned')), []).append(comp)

    order = [z for z in ZONE_ORDER if z in zones] + sorted(z for z in zones if z not in ZONE_ORDER)
    return [(z, zones[z]) for z in order]

def pass_label(status: str) -> str:
    return {
        'pass': 'Pass',
        'fail': 'Fail',
        'skip': 'Not evaluated'
    }[status]



# stage 5: markdown report
def md_cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")

def md_table(headers: list[str], rows: list[list[Any]]) -> str:
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(md_cell(v) for v in row) + " |" for row in rows]
    return "\n".join(lines)



def render_markdown(r: Report) -> str:
    spec = r.spec
    out: list[str] = []
    out.append(f"# {headline(r)}\n")
    out.append(f"*{r.meta('customer')} \u2013 {r.meta('initiative')} \u2013 Lab 04 architecture assessment \u2013 "
               f"stage: {r.meta('architecture_stage')} \u2013 decision date {r.meta('decision_date')} \u2013 "
               f"generated {r.generated_at}*\n")

    out.append("## Executive summary\n")
    out += [f"- {p}" for p in summary_points(r)]
    out.append("")
    out.append(
        md_table(
            [
                'Passed', 'Failed',
                'Not evaluated', 'Score',
                'Components', 'Flows'
            ],

            [
                [
                    r.passed, r.failed, r.skipped, f"{r.score}%",
                    len(as_list(spec.get('components'))),
                    len(as_list(spec.get('flows')))
                ]
            ]
        )
    )

    out.append("")

    ok_domains = sum(1 for d, _, f, s, in r.domain_stats() if f == 0 and s == 0)
    out.append(f"## {ok_domains} of {len(DOMAINS)} control domains pass in full\n")
    out.append("*Exhibit 1: Control scorecard by domain*\n")
    out.append(md_table(["Domain", "Pass", "Fail", "Not evaluated", "Result"],
                        [[d, p, f, s, "Pass" if f == 0 and s == 0 else 'Attention'] for d, p, f, s in r.domain_stats()]))
    out.append("")

    out.append("## Human approval gates every change to the claims system\n"
               if r.domain_ok(D_SAF) else "## The human approval gate has gaps that must be closed\n")
    out.append("*Exhibit 2: Request flows*\n")


    for flow in as_dicts(spec.get('flows')):
        out.append(f"**{pretty(str(flow.get('id')))}** \u2013 {flow.get('result')}   ")
        out.append(f"Writes system of record: {'yes' if flow.get('writes_system_of_record') else 'no'}; "
                   f"approval required: {'yes' if flow.get('approval_required') else 'no'}  ")
        out.append("`" + " \u2192 ".join(map(str, as_list(flow.get('path')))) + "`\n")


    zones = zone_groups(spec)
    out.append(f"## {len(as_list(spec.get('components')))} components in {len(zones)} zones separate the model from the claims system\n")
    out.append("*Exhibit 3: Component map*\n")
    out.append(
        md_table(
            [
                'Zone', 'Component',
                'Owner', 'Responsibility'
            ],

            [
                [
                    z, c.get('id'), c.get('owner'), c.get('responsibility')
                ] for z, cs in zones for c in cs
            ]
        )
    )

    out.append("")
    tb = as_dict(spec.get('trust_boundaries'))
    ret = as_dict(tb.get('retention'))
    out.append("*Exhibit 4: Trust boundaries*\n")
    out.append(md_table(['Boundary', 'Setting'],
                        [['Approved environment', tb.get('approved_environment')],
                         ['Data classification', tb.get('data_classification')],
                         ['Network egress', tb.get('network_egress')],
                         ['Data residency', tb.get('data_residency')],
                         ['Excluded data', ", ".join(map(str, as_list(tb.get('restricted_data_excluded'))))],
                         ['Prompt and response retention', f"{ret.get('prompt_and_response_days')} days"],
                         ['Audit record retention', f"{ret.get('audit_record_years')} years"],
                         ['Raw documents', ret.get('raw_documents')]]))

    out.append("")

    rows = r.slo_rows()
    out.append(f"## {sum(1 for _, _, ok in rows if ok)} of {len(rows)} service-level objectives are within required limits\n")


    out.append("*Exhibit 5: Service-level objectives*\n")
    out.append(
        md_table(
            [
                'Objective', 'Requirement', 'Specified', 'Status'
            ],

            [
                [
                    s.label, s.requirement(), shown, 'Pass' if ok else 'Fail'
                ] for s, shown, ok in rows
            ]
        )
    )
    out.append("")



    fms = as_dicts(spec.get('failure_modes'))
    out.append(f"## {plural(len(fms), 'failure mode')} have a defined safe response and a named owner\n")
    out.append("*Exhibit 6: Failure modes*\n")
    out.append(
        md_table(
            [
                'Failure mode', 'Detection', 'Response', 'Owner'
            ],

            [
                [
                    pretty(str(f.get('id'))),
                    f.get('detection'),
                    f.get('response'),
                    f.get('owner')
                ] for f in fms
            ]
        )
    )

    out.append("")


    envs = sorted(as_dicts(spec.get('environments')),
                           key=lambda e: EXPECTED_ENVIRONMENTS.index(e.get('name')) if e.get('name') in EXPECTED_ENVIRONMENTS else 99)

    out.append("## Four isolated environments and five accountable owners govern release\n")
    out.append("*Exhibit 7: Promotion path (in order)*\n")
    out.append(
        md_table(
            [
                'Environments', 'Isolated', 'Data', 'Promotion evidence'
            ],

            [
                [
                    e.get('name'), 'Yes' if e.get('isolated') is True else 'No', e.get('data'),
                    e.get('promotion_evidence')
                ] for e in envs
            ]
        )
    )

    out.append("")
    out.append(
        md_table(
            [
                'Role', 'Owner'
            ],
            [[pretty(k), v] for k, v in as_dict(spec.get('ownership')).items()]
        )
    )

    out.append("")

    fails = r.failures()
    out.append(f"## {plural(len(fails), 'finding')} to resolve\n" if fails else "## No open findings\n")

    if fails:
        out.append(
            md_table(
                [
                    'ID', 'Severity', 'Control',
                    'Evidence', 'Recommend action'
                ],
                [[c.id, c.severity.capitalize(),
                  c.title, c.evidence, c.remediation] for c in fails]
            )
        )

    else:
        out.append('All evaluated controls pass.')
        out.append("")
        out.append("## Appendix: all controls\n")
        out.append(
            md_table(
                [
                    'ID', 'Domain', 'Control', 'Result', 'Evidence'
                ],

                [
                    [
                        c.id, c.domain, c.title,
                        pass_label(c.status), c.evidence
                    ] for c in r.checks
                ]
            )
        )

    out.append(f"\n*Sources: {r.spec_path.name}; {r.adr_path.name if r.adr_found else r.adr_path.name + ' (not found)'}. "
               "Generated by validate_lab04.py.*\n")

    return "\n".join(out)




# stage 6: HTML report
esc = html.escape

CSS = """
:root{--navy:#051C2C;--blue:#2251FF;--sky:#00A9F4;--pale:#EEF3FF;--line:#D5DBE3;--muted:#51606F;
--ink:#14212E;--fail:#B42318;--ok:#0B6B4F;--warn:#9A5B00;--paper:#fff;--serif:Georgia,"Times New Roman",serif;
--sans:"Helvetica Neue",Helvetica,Arial,sans-serif}
*{box-sizing:border-box}
body{margin:0;font:16px/1.55 var(--sans);color:var(--ink);background:var(--paper);
-webkit-print-color-adjust:exact;print-color-adjust:exact}
a{color:var(--blue)}a:focus-visible,summary:focus-visible{outline:3px solid var(--sky);outline-offset:2px}
.wrap{max-width:1080px;margin:0 auto;padding:0 28px}
header.top{background:var(--navy);color:#fff;padding:44px 0 36px}
header.top .tag{font-size:14px;color:#9FB6CF;margin:0 0 18px}
header.top h1{font:400 38px/1.18 var(--serif);margin:0;max-width:24em}
header.top .meta{margin:20px 0 0;font-size:14px;color:#B8C7D9;max-width:60em}
nav.toc{margin-top:28px;display:flex;flex-wrap:wrap;gap:6px 22px;font-size:14px}
nav.toc a{color:#fff;text-decoration:none;border-bottom:1px solid #4B6580}
nav.toc a:hover{border-color:#fff}
section{padding:44px 0 36px;border-top:1px solid var(--line)}
h2{font:400 28px/1.22 var(--serif);margin:0 0 6px;max-width:30em;color:var(--navy)}
h2::before{content:"";display:block;width:48px;height:4px;background:var(--blue);margin-bottom:16px}
.exhibit{font-size:13.5px;font-weight:700;color:var(--navy);margin:26px 0 10px}
.source{font-size:12.5px;color:var(--muted);margin:8px 0 0}
.lede{font:400 19px/1.5 var(--serif);max-width:44em;margin:10px 0 18px}
ul.points{margin:0 0 8px;padding-left:20px;max-width:52em}ul.points li{margin:7px 0}
.figures{display:flex;flex-wrap:wrap;margin:26px 0 4px;border-top:2px solid var(--navy)}
.figure{flex:1 1 150px;padding:14px 18px 6px 0;margin-right:18px}
.figure+.figure{border-left:1px solid var(--line);padding-left:18px}
.figure b{display:block;font:400 40px/1.1 var(--serif);color:var(--navy)}
.figure b.bad{color:var(--fail)}
.figure span{font-size:13.5px;color:var(--muted)}
.bars{margin:6px 0 0}
.bar-row{display:grid;grid-template-columns:minmax(180px,300px) 1fr 70px;gap:14px;align-items:center;padding:8px 0;border-bottom:1px solid var(--line)}
.bar-track{display:flex;height:16px;background:#E9EDF2}
.bar-pass{background:var(--blue)}.bar-fail{background:var(--fail)}
.bar-value{font-size:14px;text-align:right;font-variant-numeric:tabular-nums}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:14.5px}
th{text-align:left;font-weight:700;color:var(--navy);border-bottom:2px solid var(--navy);padding:8px 12px 8px 0;vertical-align:bottom}
td{padding:9px 12px 9px 0;border-bottom:1px solid var(--line);vertical-align:top}
td.num,th.num{text-align:right;font-variant-numeric:tabular-nums}
.badge{display:inline-block;font-size:12.5px;font-weight:700;padding:1px 8px;border:1px solid currentColor;white-space:nowrap}
.badge.pass{color:var(--ok)}.badge.fail{color:var(--fail)}.badge.skip{color:var(--warn)}
.badge.critical{color:#fff;background:var(--fail);border-color:var(--fail)}
.badge.major{color:var(--fail)}.badge.minor{color:var(--muted)}
.flow{margin:0 0 26px;padding-top:14px;border-top:1px solid var(--line)}
.flow h3{font:700 16px/1.3 var(--sans);margin:0 0 2px;color:var(--navy)}
.flow p{margin:0 0 10px;font-size:14.5px;color:var(--muted)}
.chain{display:flex;flex-wrap:wrap;align-items:center;gap:6px 4px}
.node{font-size:13px;padding:4px 9px;border:1px solid var(--navy);background:#fff;white-space:nowrap}
.node.gate{background:var(--blue);border-color:var(--blue);color:#fff}
.node.write{background:var(--navy);color:#fff}
.node.model{background:var(--pale);border-color:var(--blue)}
.node.audit{border-style:dashed}
.sep{color:var(--muted);font-size:16px}
.legend{font-size:13px;color:var(--muted);display:flex;gap:18px;flex-wrap:wrap;margin:4px 0 22px}
.legend i{display:inline-block;width:12px;height:12px;margin-right:6px;vertical-align:-1px;border:1px solid var(--navy)}
.ladder{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:0;border-top:2px solid var(--navy)}
.ladder li{padding:14px 18px 14px 0;margin-right:18px;position:relative}
.ladder li+li{border-left:1px solid var(--line);padding-left:18px}
.ladder b{display:block;font:400 22px/1.2 var(--serif);color:var(--navy);margin-bottom:6px}
.ladder small{display:block;color:var(--muted);font-size:13.5px;margin-top:6px}
.finding{border-left:4px solid var(--fail);padding:4px 0 4px 16px;margin:0 0 20px;max-width:60em}
.finding h3{font:700 16px/1.35 var(--sans);margin:0 0 4px;color:var(--navy)}
.finding p{margin:3px 0;font-size:14.5px}
.finding .fix{color:var(--navy)}
.clear{border-left:4px solid var(--ok);padding:6px 0 6px 16px;max-width:52em}
details{margin-top:10px}summary{cursor:pointer;font-weight:700;color:var(--navy)}
footer{border-top:2px solid var(--navy);padding:22px 0 44px;font-size:13px;color:var(--muted)}
@media (max-width:720px){header.top h1{font-size:28px}h2{font-size:23px}.bar-row{grid-template-columns:1fr 60px}.bar-track{grid-column:1/-1;order:3}}
@media print{header.top{padding:24px 0}section{break-inside:avoid-page}nav.toc{display:none}details[open] summary~*{display:block}}
"""



def badge(status: str) -> str:
    return f'<span class="badge {status}">{esc(pass_label(status))}</span>'

def html_table(headers: list[tuple[str, str]], rows: list[list[str]]) -> str:
    head = "".join(f'<th class="{cls}">{esc(text)}</th>' for text, cls in headers)
    body = "".join("<tr>" + "".join(
        f'<td class="{headers[i][1]}">{cell}</td>' for i, cell in enumerate(row)) + "</tr>" for row in rows
    )

    return f'<div class="scroll"><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'

def node_class(component: str) -> str:
    if component == "approval_service":
        return 'gate'

    if component == "claims_system_adapter":
        return 'write'

    if component in {"model_gateway", "managed_llm"}:
        return 'model'

    if component == "audit_log":
        return 'audit'

    return ""


def render_html(r: Report) -> str:
    spec = r.spec
    tb = as_dict(spec.get('trust_boundaries'))
    ret = as_dict(tb.get('retention'))
    zones = zone_groups(spec)
    n_components = len(as_list(spec.get('components')))
    sev = {k: sum(1 for c in r.failures() if c.severity == k) for k in SEVERITY_RANK}
    ok_domains = sum(1 for _, _, f, s in r.domain_stats() if f == 0 and s == 0)
    slo_rows = r.slo_rows()
    slo_met = sum(1 for _, _, ok in slo_rows if ok)
    fms = as_dicts(spec.get('failure_modes'))
    fails = r.failures()
    envs = sorted(as_dicts(spec.get('environments')),
                  key = lambda e: EXPECTED_ENVIRONMENTS.index(e.get('name')) if e.get('name') in EXPECTED_ENVIRONMENTS else 99)



    parts: list[str] = []
    parts.append(f"""<!DOCTYPE html>
    <html lang="en"><head><meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <title>Lab 04 architecture assessment: {esc(r.meta('customer'))}</title>
    <style>{CSS}</style></head><body>
    <header class="top"><div class="wrap">
    <p class="tag">Lab 04 architecture assessment &ndash; {esc(r.meta('customer'))}</p>
    <h1>{esc(headline(r))}</h1>
    <p class="meta">{esc(r.meta('initiative'))}. Stage: {esc(r.meta('architecture_stage'))}. Decision date {esc(r.meta('decision_date'))}.
    Prepared by {esc(r.meta('prepared_by'))}. Report generated {esc(r.generated_at)}.</p>
    <nav class="toc" aria-label="Report sections"><a href="#summary">Executive summary</a><a href="#scorecard">Scorecard</a>
    <a href="#oversight">Human approval</a><a href="#architecture">Architecture</a><a href="#slo">Objectives</a>
    <a href="#resilience">Failure modes</a><a href="#delivery">Delivery</a><a href="#findings">Findings</a><a href="#appendix">Appendix</a></nav>
    </div></header><main class="wrap">""")

    # Summary
    parts.append('<section id="summary"><h2>Executive summary</h2><ul class="points">'
                 + "".join(f"<li>{esc(p)}</li>" for p in summary_points(r)) + "</ul>")
    bad = "bad" if r.failed else ""
    parts.append(f"""<div class="figures">
    <div class="figure"><b>{r.score}%</b><span>of evaluated controls pass</span></div>
    <div class="figure"><b>{r.passed}/{r.evaluated}</b><span>controls passed</span></div>
    <div class="figure"><b class="{bad}">{sev['critical']}</b><span>critical failures</span></div>
    <div class="figure"><b>{n_components}</b><span>components in {len(zones)} zones</span></div>
    <div class="figure"><b>{len(as_list(spec.get('flows')))}</b><span>defined request flows</span></div></div></section>""")

    # Scorecard
    rows = []
    for domain, p, f, s in r.domain_stats():
        total = p + f + s or 1
        label = f"{p} of {p + f + s} controls pass" + (f", {s} not evaluated" if s else "")
        rows.append(f'<div class="bar-row"><div>{esc(domain)}</div>'
                    f'<div class="bar-track" role="img" aria-label="{esc(domain)}: {esc(label)}">'
                    f'<span class="bar-pass" style="width:{100 * p / total:.1f}%"></span>'
                    f'<span class="bar-fail" style="width:{100 * f / total:.1f}%"></span></div>'
                    f'<div class="bar-value">{p}/{p + f + s}</div></div>')
    parts.append(f'<section id="scorecard"><h2>{ok_domains} of {len(DOMAINS)} control domains pass in full</h2>'
                 '<p class="exhibit">Exhibit 1: Control scorecard by domain</p>'
                 f'<div class="bars">{"".join(rows)}</div>'
                 '<p class="source">Blue: passing controls. Red: failing controls. Grey: not evaluated. '
                 f'Source: {esc(r.spec_path.name)}, {esc(r.adr_path.name)}</p></section>')

    # Oversight and flows
    title = ("Human approval gates every change to the claims system" if r.domain_ok(D_SAF)
             else "The human approval gate has gaps that must be closed")
    flow_html = []
    for flow in as_dicts(spec.get("flows")):
        chain = '<span class="sep" aria-hidden="true">\u203a</span>'.join(
            f'<span class="node {node_class(str(p))}">{esc(str(p))}</span>' for p in as_list(flow.get("path")))
        writes = "Writes to system of record" if flow.get("writes_system_of_record") else "Read-only"
        approval = "Approval required" if flow.get("approval_required") else "No approval needed"
        flow_html.append(f'<div class="flow"><h3>{esc(pretty(str(flow.get("id"))))}</h3>'
                         f'<p>{esc(str(flow.get("result")))}. {esc(writes)}; {esc(approval.lower())}.</p>'
                         f'<div class="chain">{chain}</div></div>')
    parts.append(f'<section id="oversight"><h2>{esc(title)}</h2>'
                 '<p class="exhibit">Exhibit 2: Request flows and control points</p>'
                 '<div class="legend"><span><i style="background:#2251FF"></i>Approval gate</span>'
                 '<span><i style="background:#051C2C"></i>Claims-system write</span>'
                 '<span><i style="background:#EEF3FF;border-color:#2251FF"></i>Model path</span>'
                 '<span><i style="border-style:dashed"></i>Audit record</span></div>'
                 + "".join(flow_html) + "</section>")

    # Architecture
    comp_rows = [[esc(z.capitalize()), f"<b>{esc(str(c.get('id')))}</b>", esc(str(c.get("owner"))),
                  esc(str(c.get("responsibility")))] for z, cs in zones for c in cs]
    tb_rows = [[esc(k), esc(str(v))] for k, v in [
        ("Approved environment", tb.get("approved_environment")),
        ("Data classification", tb.get("data_classification")),
        ("Network egress", tb.get("network_egress")),
        ("Data residency", tb.get("data_residency")),
        ("Excluded from pilot", ", ".join(map(str, as_list(tb.get("restricted_data_excluded"))))),
        ("Prompt and response retention", f"{ret.get('prompt_and_response_days')} days"),
        ("Audit record retention", f"{ret.get('audit_record_years')} years"),
        ("Raw documents", ret.get("raw_documents"))]]
    parts.append(f'<section id="architecture"><h2>{n_components} components in {len(zones)} zones '
                 'separate the model from the claims system</h2>'
                 '<p class="exhibit">Exhibit 3: Trust boundary</p>'
                 + html_table([("Boundary", ""), ("Setting", "")], tb_rows)
                 + '<p class="exhibit">Exhibit 4: Component map by zone</p>'
                 + html_table([("Zone", ""), ("Component", ""), ("Owner", ""), ("Responsibility", "")], comp_rows)
                 + f'<p class="source">Source: {esc(r.spec_path.name)}</p></section>')

    # SLOs
    slo_html = [[esc(s.label), esc(s.requirement()), esc(shown), badge("pass" if ok else "fail")]
                for s, shown, ok in slo_rows]
    parts.append(
        f'<section id="slo"><h2>{slo_met} of {len(slo_rows)} service-level objectives are within required limits</h2>'
        '<p class="exhibit">Exhibit 5: Specified objectives against required limits</p>'
        + html_table([("Objective", ""), ("Requirement", "num"), ("Specified", "num"), ("Status", "")], slo_html)
        + "</section>")

    # Failure modes
    fm_html = [[f"<b>{esc(pretty(str(f.get('id'))))}</b>", esc(str(f.get("detection"))),
                esc(str(f.get("response"))), esc(str(f.get("owner")))] for f in fms]
    parts.append(
        f'<section id="resilience"><h2>{plural(len(fms), "failure mode")} have a defined safe response and a named owner</h2>'
        '<p class="exhibit">Exhibit 6: Failure modes, detection and response</p>'
        + html_table([("Failure mode", ""), ("Detection", ""), ("Response", ""), ("Owner", "")], fm_html)
        + "</section>")

    # Delivery
    ladder = "".join(
        f'<li><b>{esc(str(e.get("name")))}</b>{esc(str(e.get("data")))}'
        f'<small>Promote when: {esc(str(e.get("promotion_evidence")))}</small>'
        f'<small>{"Isolated" if e.get("isolated") is True else "Not isolated"}</small></li>' for e in envs)
    owner_rows = [[esc(pretty(k)), esc(str(v))] for k, v in as_dict(spec.get("ownership")).items()]
    parts.append('<section id="delivery"><h2>Four isolated environments and five accountable owners govern release</h2>'
                 f'<p class="exhibit">Exhibit 7: Promotion path, in order</p><ol class="ladder">{ladder}</ol>'
                 '<p class="exhibit">Exhibit 8: Accountable owners</p>'
                 + html_table([("Role", ""), ("Owner", "")], owner_rows) + "</section>")

    # Findings
    if fails:
        items = "".join(
            f'<div class="finding"><h3><span class="badge {c.severity}">{esc(c.severity.capitalize())}</span> '
            f'{esc(c.id)}: {esc(c.title)}</h3><p>{esc(c.evidence)}</p>'
            f'<p class="fix"><b>Action:</b> {esc(c.remediation)}</p></div>' for c in fails)
        parts.append(f'<section id="findings"><h2>{plural(len(fails), "finding")} to resolve, '
                     f'{sev["critical"]} of them critical</h2>{items}</section>')
    else:
        parts.append('<section id="findings"><h2>No open findings</h2>'
                     '<p class="clear">All evaluated controls pass.</p></section>')

    # Appendix
    app_rows = [[esc(c.id), esc(c.domain), esc(c.title), badge(c.status), esc(c.evidence)] for c in r.checks]
    parts.append('<section id="appendix"><h2>Appendix: every control and its evidence</h2>'
                 f'<details><summary>Show all {len(r.checks)} controls</summary>'
                 + html_table([("ID", ""), ("Domain", ""), ("Control", ""), ("Result", ""), ("Evidence", "")], app_rows)
                 + "</details></section>")

    parts.append(f'</main><footer><div class="wrap">Sources: {esc(r.spec_path.name)}; '
                 f'{esc(r.adr_path.name)}{"" if r.adr_found else " (not found)"}. '
                 'Generated by validate_lab04.py. Findings reflect the files at generation time.</div></footer></body></html>')
    return "".join(parts)





# stage 7: CLI
def read_text(path: Path) -> str | None:
    try:
        return path.read_text(encoding="utf-8")
    except OSError:
        return None

def write_reports(report: Report, output_dir: Path) -> list[Path]:
    output_dir.mkdir(parents=True, exist_ok=True)
    targets = [(output_dir / f"{REPORT_STEM}.html", render_html(report)),
               (output_dir / f"{REPORT_STEM}.md", render_markdown(report))]

    for path, content in targets:
        path.write_text(content, encoding="utf-8")
    return [p for p, _ in targets]


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description = "Validate Lab 04 Architecture and ADR and Write HTML/Markdown Reports.")
    parser.add_argument("--spec", type=Path, default=DEFAULT_SPEC, help="path to architecture_spec.json")
    parser.add_argument("--adr", type=Path, default=DEFAULT_ADR, help="path to the ADR markdown file")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT, help="directory for the reports")
    return parser.parse_args(argv)


def main (argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    try:
        spec = json.loads(args.spec.read_text(encoding="utf-8"))
        if not isinstance(spec, dict):
            raise ValueError("top-level JSON value must be an object")
    except (OSError, ValueError) as exc:
        print(f"LAB 04 Failed \u2014 cannot load {args.spec.name}: {exc}")
        return 2

    adr_text = read_text(args.adr)
    checks = check_architecture(spec) + check_adr(adr_text)
    report = Report(
        spec=spec, checks=checks, spec_path=args.spec,
        adr_path=args.adr, adr_found=adr_text is not None,
        generated_at=datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%Z")
    )
    paths = write_reports(report, args.output_dir)
    verdict = "PASSED" if report.ok else 'FAILED'
    print(f"LAB 04 {verdict} \u2014 {report.passed}/{report.evaluated} controls pass ({report.score}%)"
          + (f", {report.skipped} not evaluated" if report.skipped else ""))
    for domain, p, f, s in report.domain_stats():
        print(f"  {'OK  ' if f == 0 and s == 0 else 'FAIL'} {domain}: {p} / {p+f+s}")

    for check in report.failures():
        print(f"- [{check.id}] ({check.severity}) {check.title} \u2014 {check.evidence}")
    print("Reports: ")

    for path in paths:
        print(f"  {path}")
    return 0 if report.ok else 1





if __name__ == "__main__":
    sys.exit(main())