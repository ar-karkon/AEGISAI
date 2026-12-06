"""AEGIS shared data contracts (Pydantic v2).

This file is the single contract between workstreams:
- the API returns these models,
- the web app renders them (see contracts/fixtures/*.json, generated from here),
- sim/ and bench/ read and write them.

Rules for changing this file (see CLAUDE.md, "Contracts"):
- Add fields as Optional with a default; never rename or remove a field without a PR
  that updates every consumer and regenerates the fixtures (`make fixtures`).
- Money is always an integer number of RIALS. Percentages are basis points (int).
- Times are timezone-aware UTC datetimes.
"""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# ---------------------------------------------------------------- enums

class Severity(str, Enum):
    block = "block"  # a failing block rule stops the launch
    warn = "warn"


class RuleStatus(str, Enum):
    draft = "draft"  # proposed by the model, not yet approved
    approved = "approved"
    rejected = "rejected"
    unresolved = "unresolved"  # ambiguous clause, needs an expert answer


class SutVersion(str, Enum):
    """Simulated sales/billing system (sim/). The oracle never shares code with it."""

    normal = "normal"
    buggy = "buggy"
    fixed = "fixed"


class FaultFamily(str, Enum):
    F1 = "F1"  # missing zero in package price (Irancell 1397)
    F2 = "F2"  # new domestic service not in preferential-tariff registry (MCI 1399, regulator 1405)
    F3 = "F3"  # first-purchase discount re-applied on early renewal (migration pattern, Vodafone 2016)
    F4 = "F4"  # duplicate charge on payment callback (idempotency)
    F5 = "F5"  # tariff change not applied in one sales channel (EE 2017)


class TestOutcome(str, Enum):
    passed = "pass"
    failed = "fail"
    unknown = "unknown"  # incomplete data
    error = "error"


class Readiness(str, Enum):
    ready = "ready"
    blocked = "blocked"


class AlertState(str, Enum):
    open = "open"
    investigating = "investigating"
    closed = "closed"


class IncidentState(str, Enum):
    alert = "alert"
    investigating = "investigating"
    cause_confirmed = "cause_confirmed"
    test_created = "test_created"
    closed = "closed"


class JobState(str, Enum):
    queued = "queued"
    running = "running"
    done = "done"
    failed = "failed"


class Channel(str, Enum):
    app = "app"
    ussd = "ussd"
    web = "web"
    dealer = "dealer"


# ---------------------------------------------------------------- rule DSL

Operand = str | int | float | bool | list[Any]


class Cond(Model):
    """One node of a rule condition. Exactly one key is set.

    Field references are dotted strings ("item.price_irr"); literals are numbers/bools/lists.
    Allowed fields are whitelisted in api/app/rules/fields.py (WS1).
    """

    eq: list[Operand] | None = None
    neq: list[Operand] | None = None
    lt: list[Operand] | None = None
    lte: list[Operand] | None = None
    gt: list[Operand] | None = None
    gte: list[Operand] | None = None
    in_: list[Operand] | None = Field(default=None, alias="in")
    and_: list[Cond] | None = Field(default=None, alias="and")
    or_: list[Cond] | None = Field(default=None, alias="or")
    not_: Cond | None = Field(default=None, alias="not")


class SourceRef(Model):
    document_id: str
    clause_no: str  # e.g. "3"
    quote: str | None = None  # the exact clause text the rule came from


class Rule(Model):
    rule_id: str  # e.g. "R-PRICE-BAND"
    description: str  # Persian, one line
    when: Cond | None = None
    assert_: Cond = Field(alias="assert")
    severity: Severity
    source: SourceRef  # a rule without a source clause is rejected
    status: RuleStatus = RuleStatus.draft
    confidence_bp: int | None = None  # model confidence, 0..10000
    proposed_by: Literal["model", "human"] = "model"


class Clause(Model):
    no: str
    text: str
    start_offset: int
    end_offset: int
    ambiguous_terms: list[str] = []


class Document(Model):
    id: str
    title: str
    sha256: str
    clauses: list[Clause]
    uploaded_at: datetime


class RuleSet(Model):
    id: str
    document_id: str
    version: int
    rules: list[Rule]
    locked: bool = False
    locked_by: str | None = None
    locked_at: datetime | None = None


# ---------------------------------------------------------------- catalog & tariff

class CatalogItem(Model):
    sku: str  # e.g. "DATA-48G-180D"
    operator: str
    name_fa: str
    data_mb: int | None = None  # None for unlimited/special
    days: int
    price_irr: int  # excl. VAT
    channel: Channel | None = None  # None = all channels
    kind: Literal["standard", "special"] = "standard"
    version: int = 1


class TariffBand(Model):
    band_id: str
    floor_per_gb_irr: int
    ceiling_per_gb_irr: int
    assumed: bool = True  # true = not a published number (see data/DATA_CARD.md)


class DomesticService(Model):
    service_id: str
    name_fa: str
    rate_ratio: Literal["1/3", "1/2", "1/1"]  # messengers 1/3, sites 1/2 (MCI from 1405-08-01)
    registered_at: datetime | None = None  # None = NOT in the preferential registry


# ---------------------------------------------------------------- events & tickets

class Event(Model):
    event_id: str
    kind: Literal["purchase", "renewal", "usage", "refund", "payment_callback"]
    subscriber_id: str  # synthetic, never a real MSISDN
    sku: str | None = None
    service_id: str | None = None
    channel: Channel | None = None
    volume_mb: int | None = None
    charged_irr: int = 0
    charged_mb: int | None = None
    occurred_at: datetime
    ingested_at: datetime
    payment_id: str | None = None


class Ticket(Model):
    ticket_id: str
    text_fa: str
    campaign_id: str | None = None
    created_at: datetime


# ---------------------------------------------------------------- tests & rehearsal

class TestCase(Model):
    test_id: str
    title: str
    given: dict[str, Any]
    when: dict[str, Any]
    expect: Cond
    origin: Literal["rule", "incident"]
    origin_ref: str  # rule_id or incident_id
    scope: dict[str, Any] = {}  # e.g. {"product_family": "data"}
    kind: Literal["positive", "negative", "boundary", "regression"] = "positive"
    status: Literal["draft", "active", "needs_review"] = "active"
    approved_by: str | None = None


class TestResult(Model):
    test_id: str
    rule_id: str | None = None
    outcome: TestOutcome
    expected: Any | None = None  # from the oracle
    actual: Any | None = None  # from the SUT
    delta_irr: int | None = None
    source: SourceRef | None = None
    trace_id: str | None = None


class RehearsalReport(Model):
    rehearsal_id: str
    ruleset_id: str
    sut_version: SutVersion
    readiness: Readiness
    counts: dict[TestOutcome, int]
    failures: list[TestResult]
    uncovered_rules: list[str] = []
    unresolved_clauses: list[str] = []
    estimated_delta_irr: int | None = None
    memory_tests_run: int = 0
    duration_ms: int | None = None  # measured, never typed by hand


# ---------------------------------------------------------------- monitoring

class Signal(Model):
    kind: Literal["deterministic", "statistical", "complaints"]
    summary: str
    robust_z: float | None = None
    windows: int | None = None


class Alert(Model):
    alert_id: str
    title: str
    metric: str
    campaign_id: str | None = None
    started_at: datetime
    detected_at: datetime
    state: AlertState
    severity: Literal["critical", "medium", "low"]
    impact_irr: int | None = None
    affected_events: int = 0
    signals: list[Signal] = []
    merged_alert_ids: list[str] = []


class ComplaintCluster(Model):
    cluster_id: str
    label_fa: str
    size: int
    growth_ratio: float
    sample_ticket_ids: list[str] = []


class MetricPoint(Model):
    """One hour of one monitor metric (issue #25). Rates in basis points; the band is computed by code, never a model."""
    start: datetime  # UTC, start of the hour
    events: int
    mismatches: int
    rate_bp: int | None = None  # mismatches / events × 10000; None when the hour had no event
    baseline_median_bp: int | None = None  # same hour of the previous days (median), None until there is history
    baseline_upper_bp: int | None = None  # median + z_threshold × 1.4826 × MAD (the detector's statistical threshold)


class MetricSeries(Model):
    dataset: str
    metric: Literal["price", "usage", "payment", "band"]
    bucket_minutes: int = 60
    z_threshold: float
    points: list[MetricPoint] = []


# ---------------------------------------------------------------- investigation

class Evidence(Model):
    evidence_id: str  # "ev_12"
    tool: str
    summary: str
    rows: int = 0


class Hypothesis(Model):
    rank: int
    cause: str
    supporting: list[str] = []  # evidence ids
    contradicting: list[str] = []
    missing: list[str] = []
    verdict: Literal["supported", "rejected", "insufficient"]


class AgentStep(Model):
    n: int
    phase: Literal["triage", "plan", "tool", "check", "review"]
    call: str
    summary: str
    latency_ms: int
    tokens: int = 0
    evidence_ids: list[str] = []


class Incident(Model):
    incident_id: str
    alert_id: str
    state: IncidentState
    hypotheses: list[Hypothesis]
    evidence: list[Evidence]
    steps: list[AgentStep]
    tool_calls_used: int
    tool_calls_budget: int = 12
    confirmed_rank: int | None = None
    confirmed_by: str | None = None
    dropped_unsupported_claims: int = 0
    # how the agent's investigation ended (issue #24); None = not finished / unknown. Derived from steps by incident_outcome()
    outcome: Literal["hypotheses", "insufficient_evidence", "model_unavailable", "alert_not_found"] | None = None


MODEL_ERROR_PREFIX = "خطای مدل"  # orchestrator step summary when the gateway call failed


def incident_outcome(hypotheses: list, steps: list) -> str | None:
    """Outcome of a finished investigation from its record alone, so stored incidents get it without a migration."""
    summaries = [(s.summary if isinstance(s, AgentStep) else str(s.get("summary", ""))) for s in steps]
    phases = [(s.phase if isinstance(s, AgentStep) else s.get("phase")) for s in steps]
    if "review" not in phases:
        return None
    if hypotheses:
        return "hypotheses"
    if any("هشدار پیدا نشد" in x for x in summaries):
        return "alert_not_found"
    if any(x.startswith(MODEL_ERROR_PREFIX) for x in summaries):
        return "model_unavailable"
    return "insufficient_evidence"


class TestValidation(Model):
    buggy: TestOutcome  # must be fail
    fixed: TestOutcome  # must be pass
    normal: TestOutcome  # must be pass
    attempts: int

    @property
    def valid(self) -> bool:
        return (
            self.buggy == TestOutcome.failed
            and self.fixed == TestOutcome.passed
            and self.normal == TestOutcome.passed
        )


class ProposedTest(Model):
    incident_id: str
    test: TestCase
    validation: TestValidation


# ---------------------------------------------------------------- fault injection (demo only)

class FaultInjection(Model):
    fault_id: str
    family: FaultFamily | None = None  # None for blind faults
    target: str
    phase: Literal["pre_launch", "post_launch"]
    hidden: bool = True  # AEGIS never reads this record while detecting


class FaultResult(Model):
    fault_id: str
    detected: bool
    where: Literal["rehearsal", "monitor"] | None = None
    correct_cause_rank: int | None = None
    time_to_detect_s: float | None = None


# ---------------------------------------------------------------- ops

class AuditEvent(Model):
    at: datetime
    actor: str  # "human:<role>" | "model:<name>" | "system:<module>"
    action: str  # e.g. "ruleset.lock", "llm.call", "tool.call"
    object_ref: str
    detail: dict[str, Any] = {}
    tokens_in: int = 0
    tokens_out: int = 0
    cost_irr: int = 0
    prev_hash: str
    hash: str


class Job(Model):
    job_id: str
    type: str
    state: JobState
    progress_bp: int = 0
    attempts: int = 0
    worker: str | None = None
    result_ref: str | None = None
    error: str | None = None


class ServiceHealth(Model):
    name: str
    ok: bool
    detail: str = ""
    latency_ms: int | None = None


class Health(Model):
    ok: bool
    services: list[ServiceHealth]
    version: str


# ---------------------------------------------------------------- evaluation (GET /api/v1/evaluation)
# Read-only view of what `make bench` (bench/out/metrics.json) and api/scripts/eval_agent.py (eval_agent*.json) wrote.
# Values are the strings those reports print (no number is computed for display); a report not run yet is null / empty.


class EvalMetric(Model):
    name: str
    definition: str
    target: str
    value: str  # as bench/run.py formats it, e.g. "100% (10/10)"; "—" when not measured
    status: str  # «برآورده» | «زیر هدف» | «اندازه‌گیری نشد» | «گزارش» | «—»
    basis: str = ""
    reference: str = "—"


class EvalFamily(Model):
    family: str
    scenarios: str
    detected: str
    median_time_to_detect: str
    median_from_first_effect: str
    impact_ratio: str
    signals: str


class BenchSummary(Model):
    ran_at: str
    git: str
    api: str = ""
    embedder: str = ""
    generator_version: str = ""
    metrics: list[EvalMetric]
    families: list[EvalFamily] = Field(default_factory=list)
    blind: list[str] = Field(default_factory=list)  # aggregate lines only; empty = blind set not run


class AgentEvalSummary(Model):
    role: Literal["main", "compare"]
    model: str
    ran_at: str
    git: str
    alerts: int
    families: int
    top1_families: int  # families whose correct cause is hypothesis 1 (best alert of the family)
    top3_families: int
    tests_tried: int
    tests_valid: int
    dropped_unsupported_claims: int
    median_latency_s: float | None = None
    median_cost_irr: int | None = None  # null if any call's price was unknown


class EvaluationReport(Model):
    bench: BenchSummary | None = None  # null = `make bench` has not written bench/out/metrics.json yet
    agents: list[AgentEvalSummary] = Field(default_factory=list)  # empty = eval_agent.py not run (needs the real model)
    sources: list[str] = Field(default_factory=list)  # files read, relative to the repo



# ---------------------------------------------------------------- synthetic society (prototype, uncalibrated)
# A scenario tool, not a forecast: population from public Iranian statistics (data/public/society_params.csv),
# package choice by a deterministic logit model, adoption over time by the Bass model. The LLM only writes
# illustrative reactions for a handful of agents and is never counted in any number.

class SocietyOffer(Model):
    name: str = Field(min_length=1, max_length=80)
    operator: Literal["همراه اول", "ایرانسل", "رایتل"] = "همراه اول"
    data_gb: float = Field(gt=0, le=2000)
    days: int = Field(ge=1, le=365)
    price_irr: int = Field(gt=0)  # incl. VAT


class SocietyRunRequest(Model):
    offer: SocietyOffer
    alt_price_irr: int | None = Field(default=None, gt=0)  # optional second scenario, e.g. the same offer with one zero missing
    n_agents: int = Field(default=2000, ge=100, le=5000)
    seed: int = 42


class SocietyParam(Model):
    param: str
    value: str
    unit: str
    status: Literal["sourced", "derived", "assumption"]
    source_url: str = ""
    note: str = ""


class SocietyAgent(Model):
    id: int
    age_group: Literal["15-29", "30-64", "65+"]
    area: Literal["urban", "rural"]
    decile: int = Field(ge=1, le=10)
    need_gb: float
    budget_irr: int  # monthly mobile-internet budget
    current_package: str
    p_offer_bp: int = Field(ge=0, le=10000)  # probability of choosing the offer, basis points
    chooses_offer: bool  # one draw from that probability with the run seed


class SocietyShare(Model):
    label: str
    n_agents: int
    adoption_bp: int


class SocietyPackageShift(Model):
    package: str
    share_before_bp: int
    share_after_bp: int


class SocietyPoint(Model):
    month: int
    cumulative_adoption_bp: int


class SocietyScenario(Model):
    price_irr: int
    adoption_bp: int  # expected share of the simulated subscribers who move to the offer
    revenue_delta_irr_per_agent: int  # expected monthly-equivalent revenue change per simulated subscriber
    revenue_delta_irr_scaled: int  # same, times the operator's mobile-internet subscribers (scenario, not forecast)
    by_decile: list[SocietyShare]
    by_age: list[SocietyShare]
    by_area: list[SocietyShare]
    shifts: list[SocietyPackageShift]
    diffusion: list[SocietyPoint]
    agents: list[SocietyAgent]


class SocietyRun(Model):
    offer: SocietyOffer
    n_agents: int
    seed: int
    scaled_subscribers: int
    base: SocietyScenario
    alt: SocietyScenario | None = None
    params: list[SocietyParam]
    caveats: list[str]


class SocietyVoicesRequest(Model):
    offer: SocietyOffer
    n_agents: int = Field(default=2000, ge=100, le=5000)
    seed: int = 42
    n_voices: int = Field(default=8, ge=1, le=12)


class SocietyVoice(Model):
    agent_id: int
    persona_fa: str
    decision: Literal["buy", "maybe", "no"]
    reason_fa: str
    question_fa: str = ""
    model_p_offer_bp: int  # what the logit model gave this agent, for comparison
    agrees: bool  # LLM decision points the same way as the logit model


class SocietyVoices(Model):
    voices: list[SocietyVoice]
    model: str
    tokens_in: int
    tokens_out: int
    cost_irr: int | None = None
    agreement_bp: int  # share of voices whose decision agrees with the logit model

Cond.model_rebuild()

# keep pytest from collecting contract classes whose names start with "Test"
for _cls in (TestCase, TestResult, TestValidation):
    _cls.__test__ = False  # type: ignore[attr-defined]
