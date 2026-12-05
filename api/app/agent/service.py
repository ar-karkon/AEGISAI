"""WS2 operations shared by the API (inline, no database) and the worker (jobs.py, with database).

Each function does the whole operation and leaves its result in the store; the caller only reports.
Precondition checks that should answer the user at once (404 / 409) are in `check_*`, run by the API
before it enqueues, and again by the function itself (state may change while a job waits).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from ..memory import NotConfirmed, NotFound, StateError, get_store, propose_test
from ..rehearsal.extract import drop_untestable, extract_rules
from ..schemas import Alert, IncidentState, RuleSet, RuleStatus
from .orchestrator import Agent, incident_id_for
from .tools import ScenarioSource


class ReplayMismatch(Exception):
    """The worker's replay does not reproduce the alert the user asked about (data changed meanwhile)."""


# ---------------------------------------------------------------- extraction


@dataclass
class ExtractionDone:
    ruleset_id: str | None  # None when nothing was saved
    failed_all: bool  # the model answered no clause at all (gateway down): nothing saved, worth a retry


def check_document(doc_id: str) -> None:
    if get_store().get_document(doc_id) is None:
        raise NotFound(f"document {doc_id}")


def run_extraction(doc_id: str) -> ExtractionDone:
    store = get_store()
    doc = store.get_document(doc_id)
    if doc is None:
        raise NotFound(f"document {doc_id}")
    result = drop_untestable(extract_rules(doc))
    if not result.rules and doc.clauses and all(r.reason == "llm_error" for r in result.rejected) and result.rejected:
        return ExtractionDone(None, failed_all=True)
    version = store.next_ruleset_version(doc_id)
    rs = RuleSet(id=f"RS-{doc_id}-v{version}", document_id=doc_id, version=version, rules=result.rules)
    store.save_ruleset(rs)
    if result.clauses != doc.clauses:  # ambiguity found during extraction is kept on the document's clauses
        store.save_document(doc.model_copy(update={"clauses": result.clauses}), "")
    store.record_extraction(rs.id, {
        "document_id": doc_id, "rules": len(result.rules),
        "unresolved": sum(r.status == RuleStatus.unresolved for r in result.rules),
        "rejected": [r.__dict__ for r in result.rejected],
        "tokens_in": result.tokens_in, "tokens_out": result.tokens_out, "cost_irr": result.cost_irr,
    })
    return ExtractionDone(rs.id, failed_all=False)


# ---------------------------------------------------------------- investigation


def alert_fingerprint(a: Alert) -> dict:
    """What must be identical between the API's replay and the worker's (cheap, no secrets)."""
    return {"alert_id": a.alert_id, "started_at": a.started_at.isoformat(), "affected_events": a.affected_events, "metric": a.metric}


def source_for_api() -> ScenarioSource:
    """The view the user is looking at: the replay the API serves now (LookupError if none)."""
    store = get_store()
    return ScenarioSource(incidents_provider=store.confirmed_incidents, tests_provider=store.active_tests)


def check_investigation(src: ScenarioSource, alert_id: str) -> Alert:
    alert = src.alert(alert_id)
    if alert is None:
        raise NotFound(f"alert {alert_id} not in the current replay")
    existing = get_store().get_incident(incident_id_for(alert_id))
    if existing is not None and existing.state != IncidentState.investigating:
        raise StateError(f"{existing.incident_id} is already {existing.state.value}; not re-investigated")
    return alert


def run_investigation(src: ScenarioSource, alert_id: str, on_progress: Callable[[int, int], None] | None = None) -> str:
    check_investigation(src, alert_id)
    agent = Agent(src, on_progress=on_progress)
    inc = agent.investigate(alert_id)
    get_store().save_incident(inc, agent.evidence_rows)
    return inc.incident_id


def worker_source(dataset: str, until: datetime | None, fingerprint: dict) -> ScenarioSource:
    store = get_store()
    src = ScenarioSource.replayed(dataset, until, incidents_provider=store.confirmed_incidents, tests_provider=store.active_tests)
    alert = src.alert(fingerprint["alert_id"])
    if alert is None or alert_fingerprint(alert) != fingerprint:
        raise ReplayMismatch(f"replay of {dataset} up to {until} does not reproduce {fingerprint['alert_id']}")
    return src


# ---------------------------------------------------------------- incident → test


@dataclass
class ProposalDone:
    test_id: str | None
    error: str | None
    model_error: bool  # the model was unreachable (worth a retry), not "no valid test"


def check_proposal(incident_id: str) -> None:
    inc = get_store().get_incident(incident_id)
    if inc is None:
        raise NotFound(f"incident {incident_id}")
    if inc.state not in (IncidentState.cause_confirmed, IncidentState.test_created) or inc.confirmed_rank is None:
        raise NotConfirmed(f"{incident_id}: cause not confirmed by a human")


def approved_rules():
    from ..rehearsal.ruleset_demo import demo_ruleset  # approved rules; DB rulesets once WS1 serves them

    return [r for r in demo_ruleset().rules if r.status == RuleStatus.approved]


def run_proposal(incident_id: str) -> ProposalDone:
    from .. import llm

    check_proposal(incident_id)
    store = get_store()
    out = propose_test(store.get_incident(incident_id), approved_rules())  # type: ignore[arg-type]
    llm.write_audit(actor="system:memory", action="test.propose", object_ref=incident_id, detail={
        "test_id": out.proposed.test.test_id if out.proposed else None, "rejected": out.rejected, "feedback": out.feedback[-3:],
        "tokens_in": out.tokens_in, "tokens_out": out.tokens_out,
    })
    if out.rejected or out.proposed is None:
        model_error = out.proposed is None and bool(out.feedback) and out.feedback[-1].startswith("خطای مدل")
        return ProposalDone(None, "no valid test after 2 repairs: " + (out.feedback[-1] if out.feedback else "model error"), model_error)
    store.save_test(out.proposed.test, out.proposed.validation.attempts)
    return ProposalDone(out.proposed.test.test_id, None, False)
