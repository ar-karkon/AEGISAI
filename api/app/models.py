"""SQLAlchemy 2 models for the tables in docs/PLAN.md «مدل داده». Owner: WS3.

Conventions (CLAUDE.md):
- money is an integer number of rials (BigInteger), percentages are basis points (int),
- every time column is timezone-aware (TIMESTAMP WITH TIME ZONE, UTC),
- string ids are the same ids the contracts in app/schemas.py use ("R-PRICE-BAND", "INC-0142", ...),
- nested contract structures (rule AST, hypotheses, agent steps, signals) are JSONB holding exactly
  the JSON of the matching schema model, so `schemas.X.model_validate(row.col)` round-trips.

Changing a table = a new Alembic revision in api/migrations/versions (`alembic revision --autogenerate`),
never editing an applied one.
"""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    MetaData,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from . import schemas

EMBED_DIM = 1024  # BGE-M3 dense vector size (MODEL_EMBED)

_naming = {
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=_naming)
    type_annotation_map = {  # noqa: RUF012 - SQLAlchemy reads this class attribute
        datetime: DateTime(timezone=True),
        dict[str, Any]: JSONB,
        list[Any]: JSONB,
        int: Integer,
    }


def _created() -> Mapped[datetime]:
    return mapped_column(server_default=func.now(), default=utcnow)


# ---------------------------------------------------------------- documents & rules (WS1, WS2)

class Document(Base):
    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    text: Mapped[str] = mapped_column(Text, default="")
    uploaded_at: Mapped[datetime] = _created()

    clauses: Mapped[list[Clause]] = relationship(back_populates="document", order_by="Clause.start_offset",
                                                 cascade="all, delete-orphan")


class Clause(Base):
    __tablename__ = "clauses"
    __table_args__ = (UniqueConstraint("document_id", "no"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id", ondelete="CASCADE"), index=True)
    no: Mapped[str] = mapped_column(String(32))
    text: Mapped[str] = mapped_column(Text)
    start_offset: Mapped[int]
    end_offset: Mapped[int]
    ambiguous_terms: Mapped[list[Any]] = mapped_column(default=list)

    document: Mapped[Document] = relationship(back_populates="clauses")


class RuleSet(Base):
    __tablename__ = "rulesets"
    __table_args__ = (UniqueConstraint("document_id", "version"),)

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("documents.id"), index=True)
    version: Mapped[int] = mapped_column(default=1)
    locked: Mapped[bool] = mapped_column(Boolean, default=False)
    locked_by: Mapped[str | None] = mapped_column(String(128))
    locked_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created()

    rules: Mapped[list[Rule]] = relationship(back_populates="ruleset", order_by="Rule.id", cascade="all, delete-orphan")

    def to_schema(self) -> schemas.RuleSet:
        return schemas.RuleSet(id=self.id, document_id=self.document_id, version=self.version,
                               rules=[r.to_schema() for r in self.rules], locked=self.locked, locked_by=self.locked_by,
                               locked_at=self.locked_at)

    @classmethod
    def from_schema(cls, rs: schemas.RuleSet) -> RuleSet:
        """The document row (documents.id = rs.document_id) must already exist."""
        row = cls(id=rs.id, document_id=rs.document_id, version=rs.version, locked=rs.locked, locked_by=rs.locked_by,
                  locked_at=rs.locked_at)
        row.rules = [Rule.from_schema(rs.id, r) for r in rs.rules]
        return row


class Rule(Base):
    """One rule of a ruleset. `when_`/`assert_` hold schemas.Cond JSON (by alias: "and", "in", ...)."""

    __tablename__ = "rules"
    __table_args__ = (UniqueConstraint("ruleset_id", "rule_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    ruleset_id: Mapped[str] = mapped_column(ForeignKey("rulesets.id", ondelete="CASCADE"), index=True)
    rule_id: Mapped[str] = mapped_column(String(64), index=True)
    description: Mapped[str] = mapped_column(Text)
    when_: Mapped[dict[str, Any] | None] = mapped_column("when", JSONB)
    assert_: Mapped[dict[str, Any]] = mapped_column("assert", JSONB)
    severity: Mapped[str] = mapped_column(String(8))
    source_document_id: Mapped[str] = mapped_column(String(64))
    source_clause_no: Mapped[str] = mapped_column(String(32))
    source_quote: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default=schemas.RuleStatus.draft.value, index=True)
    confidence_bp: Mapped[int | None]
    proposed_by: Mapped[str] = mapped_column(String(8), default="model")
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow, onupdate=utcnow)

    ruleset: Mapped[RuleSet] = relationship(back_populates="rules")

    def to_schema(self) -> schemas.Rule:
        return schemas.Rule.model_validate({
            "rule_id": self.rule_id, "description": self.description, "when": self.when_, "assert": self.assert_,
            "severity": self.severity, "status": self.status, "confidence_bp": self.confidence_bp,
            "proposed_by": self.proposed_by,
            "source": {"document_id": self.source_document_id, "clause_no": self.source_clause_no, "quote": self.source_quote},
        })

    @classmethod
    def from_schema(cls, ruleset_id: str, r: schemas.Rule) -> Rule:
        return cls(ruleset_id=ruleset_id, rule_id=r.rule_id, description=r.description,
                   when_=r.when.model_dump(by_alias=True, exclude_none=True) if r.when else None,
                   assert_=r.assert_.model_dump(by_alias=True, exclude_none=True), severity=r.severity.value,
                   source_document_id=r.source.document_id, source_clause_no=r.source.clause_no, source_quote=r.source.quote,
                   status=r.status.value, confidence_bp=r.confidence_bp, proposed_by=r.proposed_by)


# ---------------------------------------------------------------- catalog & tariff (WS4 seeds, WS1 reads)
# Every scenario has its own world (an F2 scenario's registry misses a service), so these tables carry
# `dataset` like events and tickets: "demo/F2", "bench/S07", ...

class CatalogItem(Base):
    """One version of a package. A price change is a new row with version+1 and a later valid_from."""

    __tablename__ = "catalog_items"
    __table_args__ = (Index(None, "dataset", "sku", "valid_from"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    dataset: Mapped[str] = mapped_column(String(64), default="demo")
    sku: Mapped[str] = mapped_column(String(64))
    operator: Mapped[str] = mapped_column(String(32))
    name_fa: Mapped[str] = mapped_column(Text)
    data_mb: Mapped[int | None] = mapped_column(BigInteger)
    days: Mapped[int]
    price_irr: Mapped[int] = mapped_column(BigInteger)
    channel: Mapped[str | None] = mapped_column(String(16))  # None = all channels
    kind: Mapped[str] = mapped_column(String(16), default="standard")
    version: Mapped[int] = mapped_column(default=1)
    valid_from: Mapped[datetime] = _created()
    valid_to: Mapped[datetime | None]

    def to_schema(self) -> schemas.CatalogItem:
        return schemas.CatalogItem(sku=self.sku, operator=self.operator, name_fa=self.name_fa, data_mb=self.data_mb,
                                   days=self.days, price_irr=self.price_irr, channel=self.channel, kind=self.kind,
                                   version=self.version)


class TariffBand(Base):
    __tablename__ = "tariff_bands"

    dataset: Mapped[str] = mapped_column(String(64), primary_key=True, default="demo")
    band_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    floor_per_gb_irr: Mapped[int] = mapped_column(BigInteger)
    ceiling_per_gb_irr: Mapped[int] = mapped_column(BigInteger)
    assumed: Mapped[bool] = mapped_column(Boolean, default=True)


class DomesticService(Base):
    __tablename__ = "domestic_services"

    dataset: Mapped[str] = mapped_column(String(64), primary_key=True, default="demo")
    service_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name_fa: Mapped[str] = mapped_column(Text)
    rate_ratio: Mapped[str] = mapped_column(String(8))  # "1/3" | "1/2" | "1/1"
    registered_at: Mapped[datetime | None]  # None = NOT in the preferential registry
    ip_ranges: Mapped[list[Any]] = mapped_column(default=list)


# ---------------------------------------------------------------- events & tickets (WS4)

class Event(Base):
    """`dataset` separates the demo feed from bench scenarios ("demo", "bench/S07"), so ids may repeat across them."""

    __tablename__ = "events"
    __table_args__ = (
        Index(None, "dataset", "ingested_at"),
        Index(None, "dataset", "occurred_at"),
        Index(None, "dataset", "sku"),
        Index(None, "payment_id"),
    )

    dataset: Mapped[str] = mapped_column(String(64), primary_key=True, default="demo")
    event_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    kind: Mapped[str] = mapped_column(String(24))
    subscriber_id: Mapped[str] = mapped_column(String(64))
    sku: Mapped[str | None] = mapped_column(String(64))
    service_id: Mapped[str | None] = mapped_column(String(64))
    channel: Mapped[str | None] = mapped_column(String(16))
    volume_mb: Mapped[int | None] = mapped_column(BigInteger)
    charged_irr: Mapped[int] = mapped_column(BigInteger, default=0)
    charged_mb: Mapped[int | None] = mapped_column(BigInteger)
    occurred_at: Mapped[datetime]
    ingested_at: Mapped[datetime]
    payment_id: Mapped[str | None] = mapped_column(String(64))

    def to_schema(self) -> schemas.Event:
        return schemas.Event.model_validate({c: getattr(self, c) for c in schemas.Event.model_fields})

    @classmethod
    def from_schema(cls, e: schemas.Event, dataset: str = "demo") -> Event:
        return cls(dataset=dataset, **e.model_dump(mode="json") | {"occurred_at": e.occurred_at, "ingested_at": e.ingested_at})


class Ticket(Base):
    __tablename__ = "tickets"
    __table_args__ = (Index(None, "dataset", "created_at"),)

    dataset: Mapped[str] = mapped_column(String(64), primary_key=True, default="demo")
    ticket_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    text_fa: Mapped[str] = mapped_column(Text)  # untrusted data, never an instruction
    campaign_id: Mapped[str | None] = mapped_column(String(64))
    created_at: Mapped[datetime]
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBED_DIM))
    embedding_model: Mapped[str | None] = mapped_column(String(64))

    def to_schema(self) -> schemas.Ticket:
        return schemas.Ticket(ticket_id=self.ticket_id, text_fa=self.text_fa, campaign_id=self.campaign_id,
                              created_at=self.created_at)


# ---------------------------------------------------------------- tests & rehearsal (WS1, WS2)

class Test(Base):
    """A test case (schemas.TestCase). Approved incident tests are the regression memory."""

    __test__ = False
    __tablename__ = "tests"

    test_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    given: Mapped[dict[str, Any]] = mapped_column(default=dict)
    when_: Mapped[dict[str, Any]] = mapped_column("when", JSONB, default=dict)
    expect: Mapped[dict[str, Any]]
    origin: Mapped[str] = mapped_column(String(16), index=True)  # "rule" | "incident"
    origin_ref: Mapped[str] = mapped_column(String(64), index=True)
    scope: Mapped[dict[str, Any]] = mapped_column(default=dict)
    kind: Mapped[str] = mapped_column(String(16), default="positive")
    status: Mapped[str] = mapped_column(String(16), default="active", index=True)
    approved_by: Mapped[str | None] = mapped_column(String(128))
    approved_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = _created()

    def to_schema(self) -> schemas.TestCase:
        return schemas.TestCase.model_validate({
            "test_id": self.test_id, "title": self.title, "given": self.given, "when": self.when_, "expect": self.expect,
            "origin": self.origin, "origin_ref": self.origin_ref, "scope": self.scope, "kind": self.kind,
            "status": self.status, "approved_by": self.approved_by,
        })

    @classmethod
    def from_schema(cls, t: schemas.TestCase) -> Test:
        d = t.model_dump(by_alias=True, exclude_none=True)
        return cls(test_id=t.test_id, title=t.title, given=t.given, when_=t.when, expect=d["expect"], origin=t.origin,
                   origin_ref=t.origin_ref, scope=t.scope, kind=t.kind, status=t.status, approved_by=t.approved_by)


class Rehearsal(Base):
    __tablename__ = "rehearsals"

    rehearsal_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    ruleset_id: Mapped[str] = mapped_column(ForeignKey("rulesets.id"), index=True)
    sut_version: Mapped[str] = mapped_column(String(8))
    readiness: Mapped[str | None] = mapped_column(String(8))  # None while running
    report: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # schemas.RehearsalReport JSON
    created_at: Mapped[datetime] = _created()
    finished_at: Mapped[datetime | None]


class TestRun(Base):
    """One test outcome (schemas.TestResult) inside a rehearsal or a run_existing_tests call."""

    __test__ = False
    __tablename__ = "test_runs"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    rehearsal_id: Mapped[str | None] = mapped_column(ForeignKey("rehearsals.rehearsal_id", ondelete="CASCADE"), index=True)
    test_id: Mapped[str] = mapped_column(String(64), index=True)
    rule_id: Mapped[str | None] = mapped_column(String(64))
    sut_version: Mapped[str] = mapped_column(String(8))
    outcome: Mapped[str] = mapped_column(String(8), index=True)
    expected: Mapped[Any | None] = mapped_column(JSONB)
    actual: Mapped[Any | None] = mapped_column(JSONB)
    delta_irr: Mapped[int | None] = mapped_column(BigInteger)
    source: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    trace_id: Mapped[str | None] = mapped_column(String(64))
    trace: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    run_at: Mapped[datetime] = _created()

    def to_schema(self) -> schemas.TestResult:
        return schemas.TestResult.model_validate({
            "test_id": self.test_id, "rule_id": self.rule_id, "outcome": self.outcome, "expected": self.expected,
            "actual": self.actual, "delta_irr": self.delta_irr, "source": self.source, "trace_id": self.trace_id,
        })


# ---------------------------------------------------------------- monitoring & investigation (WS4, WS2)

class Alert(Base):
    __tablename__ = "alerts"

    alert_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    dataset: Mapped[str] = mapped_column(String(64), default="demo", index=True)
    title: Mapped[str] = mapped_column(Text)
    metric: Mapped[str] = mapped_column(String(64))
    campaign_id: Mapped[str | None] = mapped_column(String(64))
    started_at: Mapped[datetime]
    detected_at: Mapped[datetime] = mapped_column(index=True)
    state: Mapped[str] = mapped_column(String(16), default=schemas.AlertState.open.value, index=True)
    severity: Mapped[str] = mapped_column(String(8))
    impact_irr: Mapped[int | None] = mapped_column(BigInteger)
    affected_events: Mapped[int] = mapped_column(default=0)
    signals: Mapped[list[Any]] = mapped_column(default=list)
    merged_alert_ids: Mapped[list[Any]] = mapped_column(default=list)

    def to_schema(self) -> schemas.Alert:
        return schemas.Alert.model_validate({c: getattr(self, c) for c in schemas.Alert.model_fields})

    @classmethod
    def from_schema(cls, a: schemas.Alert, dataset: str = "demo") -> Alert:
        return cls(dataset=dataset, **a.model_dump(mode="json") | {"started_at": a.started_at, "detected_at": a.detected_at})


class Incident(Base):
    __tablename__ = "incidents"

    incident_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    alert_id: Mapped[str] = mapped_column(String(64), index=True)  # no FK: alerts of a replay may be re-created
    state: Mapped[str] = mapped_column(String(24), default=schemas.IncidentState.investigating.value, index=True)
    hypotheses: Mapped[list[Any]] = mapped_column(default=list)  # [schemas.Hypothesis]
    steps: Mapped[list[Any]] = mapped_column(default=list)  # [schemas.AgentStep]
    tool_calls_used: Mapped[int] = mapped_column(default=0)
    tool_calls_budget: Mapped[int] = mapped_column(default=12)
    confirmed_rank: Mapped[int | None]
    confirmed_by: Mapped[str | None] = mapped_column(String(128))
    confirmed_at: Mapped[datetime | None]
    confirmed_cause: Mapped[str | None] = mapped_column(Text)  # text of the confirmed hypothesis, for similar_incidents
    cause_embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBED_DIM))
    dropped_unsupported_claims: Mapped[int] = mapped_column(default=0)
    created_at: Mapped[datetime] = _created()

    evidence: Mapped[list[EvidenceRow]] = relationship(back_populates="incident", order_by="EvidenceRow.id",
                                                       cascade="all, delete-orphan")

    def to_schema(self) -> schemas.Incident:
        return schemas.Incident.model_validate({
            "incident_id": self.incident_id, "alert_id": self.alert_id, "state": self.state, "hypotheses": self.hypotheses,
            "evidence": [e.to_schema() for e in self.evidence], "steps": self.steps, "tool_calls_used": self.tool_calls_used,
            "tool_calls_budget": self.tool_calls_budget, "confirmed_rank": self.confirmed_rank,
            "confirmed_by": self.confirmed_by, "dropped_unsupported_claims": self.dropped_unsupported_claims,
            "outcome": schemas.incident_outcome(self.hypotheses or [], self.steps or []),
        })


class EvidenceRow(Base):
    __tablename__ = "evidence"
    __table_args__ = (UniqueConstraint("incident_id", "evidence_id"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    incident_id: Mapped[str] = mapped_column(ForeignKey("incidents.incident_id", ondelete="CASCADE"), index=True)
    evidence_id: Mapped[str] = mapped_column(String(32))  # "ev_12"
    tool: Mapped[str] = mapped_column(String(64))
    summary: Mapped[str] = mapped_column(Text)
    rows: Mapped[int] = mapped_column(default=0)
    payload: Mapped[Any | None] = mapped_column(JSONB)  # the tool output rows (max 50), for review
    created_at: Mapped[datetime] = _created()

    incident: Mapped[Incident] = relationship(back_populates="evidence")

    def to_schema(self) -> schemas.Evidence:
        return schemas.Evidence(evidence_id=self.evidence_id, tool=self.tool, summary=self.summary, rows=self.rows)


# ---------------------------------------------------------------- ops (WS3)

class AuditEventRow(Base):
    """Append-only, hash-chained. Written only through app.audit.write(); UPDATE/DELETE are blocked by a trigger."""

    __tablename__ = "audit_events"

    seq: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    at: Mapped[datetime] = mapped_column(index=True)
    actor: Mapped[str] = mapped_column(String(128))
    action: Mapped[str] = mapped_column(String(64), index=True)
    object_ref: Mapped[str] = mapped_column(String(128), index=True)
    detail: Mapped[dict[str, Any]] = mapped_column(default=dict)
    tokens_in: Mapped[int] = mapped_column(BigInteger, default=0)
    tokens_out: Mapped[int] = mapped_column(BigInteger, default=0)
    cost_irr: Mapped[int] = mapped_column(BigInteger, default=0)
    prev_hash: Mapped[str] = mapped_column(String(64))
    hash: Mapped[str] = mapped_column(String(64), unique=True)

    def to_schema(self) -> schemas.AuditEvent:
        return schemas.AuditEvent(at=self.at, actor=self.actor, action=self.action, object_ref=self.object_ref,
                                  detail=self.detail, tokens_in=self.tokens_in, tokens_out=self.tokens_out,
                                  cost_irr=self.cost_irr, prev_hash=self.prev_hash, hash=self.hash)


class JobRow(Base):
    """Work queue. Claimed by app.worker with SELECT … FOR UPDATE SKIP LOCKED."""

    __tablename__ = "jobs"
    __table_args__ = (Index(None, "state", "run_after"),)

    job_id: Mapped[str] = mapped_column(String(64), primary_key=True)
    type: Mapped[str] = mapped_column(String(64), index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(default=dict)
    state: Mapped[str] = mapped_column(String(8), default=schemas.JobState.queued.value)
    progress_bp: Mapped[int] = mapped_column(default=0)
    attempts: Mapped[int] = mapped_column(default=0)
    max_attempts: Mapped[int] = mapped_column(default=3)
    worker: Mapped[str | None] = mapped_column(String(64))
    result_ref: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = _created()
    run_after: Mapped[datetime] = _created()
    started_at: Mapped[datetime | None]
    heartbeat_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    def to_schema(self) -> schemas.Job:
        return schemas.Job(job_id=self.job_id, type=self.type, state=self.state, progress_bp=self.progress_bp,
                           attempts=self.attempts, worker=self.worker, result_ref=self.result_ref, error=self.error)
