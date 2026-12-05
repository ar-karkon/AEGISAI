"""Incident → test (memory/) with a scripted model, WS1's real runner, and both store backends."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from app import llm, schemas
from app.llm import LLMResult
from app.memory import DbStore, MemoryStore, NotConfirmed, NotFound, StateError, TestProposal, propose_test, validate_test
from app.memory.incident_to_test import build_case
from app.rehearsal import run_rehearsal
from app.rehearsal.ruleset_demo import demo_ruleset
from app.schemas import Document, Incident, IncidentState, Readiness

FIX = Path(__file__).resolve().parents[2] / "contracts" / "fixtures"
GENERAL = {"and": [{"in": ["event.service_id", "registry.domestic"]}, {"eq": ["charge.rate", "tariff.domestic_rate"]}]}


def incident(state=IncidentState.cause_confirmed, rank=1) -> Incident:
    inc = Incident.model_validate_json((FIX / "incident.json").read_text(encoding="utf-8"))
    upd = {"state": state}
    if state != IncidentState.investigating:
        upd |= {"confirmed_rank": rank, "confirmed_by": "human:sales_expert"}
    return inc.model_copy(update=upd)


def proposal(**kw) -> dict:
    return {"title": "هر سرویس داخلی مشمول باید با ضریب مصوب حساب شود", "action": "usage", "service_id": "DS-MSG-NEW",
            "volume_mb": 63, "expect": GENERAL} | kw


class Script:
    def __init__(self, answers):
        self.answers = list(answers)
        self.messages: list[list[dict]] = []

    def __call__(self, task, messages, schema):
        assert schema is TestProposal and task.startswith("propose_test:INC-0142:")
        self.messages.append(messages)
        return LLMResult(value=TestProposal.model_validate(self.answers.pop(0)), model="fake", tokens_in=50, tokens_out=10,
                         cost_irr=1, latency_ms=1, calls=1, mode="json_schema")


RULES = [r for r in demo_ruleset().rules if r.rule_id == "R-DOMESTIC-RATE"]


# ---------------------------------------------------------------- proposal and validation


def test_only_confirmed_incident_is_accepted():
    with pytest.raises(NotConfirmed):
        propose_test(incident(IncidentState.investigating), RULES, complete=Script([proposal()]))


def test_general_test_valid_first_try():
    out = propose_test(incident(), RULES, complete=Script([proposal()]))
    assert not out.rejected
    p = out.proposed
    assert p.validation.valid and p.validation.attempts == 1
    assert (p.validation.buggy, p.validation.fixed, p.validation.normal) == (schemas.TestOutcome.failed, schemas.TestOutcome.passed, schemas.TestOutcome.passed)
    t = p.test
    assert t.origin == "incident" and t.origin_ref == "INC-0142" and t.kind == "regression" and t.status == "draft"
    assert t.scope == {"product_family": "data", "template": "usage"}  # general: no service in scope
    assert t.given["services"] and t.when["service_id"] == "DS-MSG-NEW"  # input built by code from WS1's catalog


def test_repair_with_feedback_then_valid():
    script = Script([proposal(expect={"eq": ["charge.rate", "1/2"]}), proposal()])
    out = propose_test(incident(), RULES, complete=script)
    assert not out.rejected and out.proposed.validation.attempts == 2
    feedback = script.messages[1][-1]["content"]
    assert "fixed" in feedback and "باید pass" in feedback


def test_not_general_is_caught_by_running_other_services():
    # "rate must be 1/3" holds for the new messenger but not for a domestic site (1/2): not a general rule
    script = Script([proposal(expect={"eq": ["charge.rate", "1/3"]}), proposal()])
    out = propose_test(incident(), RULES, complete=script)
    assert "تست عمومی نیست" in out.feedback[0] and out.proposed.validation.attempts == 2


def test_specific_test_is_scoped_to_its_service():
    expect = {"and": [{"eq": ["event.service_id", "DS-MSG-NEW"]}, {"eq": ["charge.rate", "tariff.domestic_rate"]}]}
    out = propose_test(incident(), RULES, complete=Script([proposal(expect=expect)]))
    assert out.proposed.validation.valid and out.proposed.test.scope["service_id"] == "DS-MSG-NEW"


def test_unknown_target_and_bad_dsl_go_back_as_feedback():
    script = Script([proposal(service_id="DS-NOPE"), proposal(expect={"eq": ["charge.secret", 1]}), proposal()])
    out = propose_test(incident(), RULES, complete=script)
    assert "service_id" in out.feedback[0] and "expect" in out.feedback[1]
    assert out.proposed.validation.attempts == 3 and not out.rejected


def test_rejected_after_two_repairs():
    bad = proposal(expect={"eq": ["charge.rate", "1/2"]})
    out = propose_test(incident(), RULES, complete=Script([bad, bad, bad]))
    assert out.rejected and not out.proposed.validation.valid and len(out.feedback) == 3


def test_model_never_writes_given_or_amounts():
    fields = set(TestProposal.model_fields)
    assert not fields & {"given", "when", "expected", "amount_irr", "price_irr"}


def test_prompt_marks_incident_as_data_and_prefers_general():
    script = Script([proposal()])
    propose_test(incident(), RULES, complete=script)
    system, user = script.messages[0]
    assert "عمومی" in system["content"] and "مبلغ حساب نکن" in system["content"]
    assert user["content"].startswith("<incident>") and "ثبت نشده" in user["content"]


# ---------------------------------------------------------------- stores


@pytest.fixture(params=["memory", "db"])
def store(request):
    if request.param == "memory":
        llm.set_audit_sink(lambda **kw: None)
        yield MemoryStore()
        llm.set_audit_sink(None)
    else:
        request.getfixturevalue("pg")
        yield DbStore()


def _saved(store) -> Incident:
    inc = incident(IncidentState.investigating)
    store.save_incident(inc, {"ev_12": [{"evidence_id": "ev_12.1", "x": 1}]})
    return inc


def test_confirm_only_by_human_once_and_to_existing_rank(store):
    _saved(store)
    with pytest.raises(PermissionError):
        store.confirm("INC-0142", 1, "model:qwen3-30b-a3b")
    with pytest.raises(StateError):
        store.confirm("INC-0142", 7, "human:sales_expert")
    with pytest.raises(NotFound):
        store.confirm("INC-404", 1, "human:sales_expert")
    inc = store.confirm("INC-0142", 1, "human:sales_expert")
    assert inc.state == IncidentState.cause_confirmed and inc.confirmed_rank == 1 and inc.confirmed_by == "human:sales_expert"
    with pytest.raises(StateError):
        store.confirm("INC-0142", 2, "human:sales_expert")
    with pytest.raises(StateError):  # a confirmed incident is not overwritten by a new investigation
        store.save_incident(incident(IncidentState.investigating))
    assert [i.incident_id for i in store.confirmed_incidents()] == ["INC-0142"]


def test_approve_requires_valid_and_human_and_closes_the_loop(store):
    _saved(store)
    store.confirm("INC-0142", 1, "human:sales_expert")
    out = propose_test(store.get_incident("INC-0142"), RULES, complete=Script([proposal()]))
    t = out.proposed.test
    store.save_test(t, out.proposed.validation.attempts)
    got, attempts = store.latest_test_for("INC-0142")
    assert got == t and attempts == 1 and store.active_tests() == []

    with pytest.raises(PermissionError):
        store.approve_test(t.test_id, "system:agent", valid=True)
    with pytest.raises(StateError):
        store.approve_test(t.test_id, "human:sales_expert", valid=False)
    approved = store.approve_test(t.test_id, "human:sales_expert", valid=validate_test(got)[0].valid)
    assert approved.status == "active" and approved.approved_by == "human:sales_expert"
    assert store.get_incident("INC-0142").state == IncidentState.test_created
    with pytest.raises(StateError):
        store.approve_test(t.test_id, "human:sales_expert", valid=True)

    # the loop: the approved test stops the next rehearsal on buggy and lets fixed through
    memory = store.active_tests()
    assert [m.test_id for m in memory] == [t.test_id]
    on_buggy = run_rehearsal(demo_ruleset(), "buggy", faults=["F2"], memory_tests=memory)
    assert on_buggy.readiness == Readiness.blocked and on_buggy.memory_tests_run == 1
    assert t.test_id in {f.test_id for f in on_buggy.failures}
    on_fixed = run_rehearsal(demo_ruleset(), "fixed", memory_tests=memory)
    assert t.test_id not in {f.test_id for f in on_fixed.failures}


def test_documents_round_trip(store):
    doc = Document.model_validate_json((FIX / "document.json").read_text(encoding="utf-8"))
    store.save_document(doc, "متن کامل")
    assert store.get_document(doc.id) == doc
    assert store.get_document("NOPE") is None


def test_build_case_rejects_bad_targets():
    with pytest.raises(ValueError):
        build_case(TestProposal.model_validate(proposal(action="price", sku="NOPE", service_id=None)), "T-1", "INC-1")


def test_fixture_proposed_test_shape_still_validates():
    from app.schemas import ProposedTest

    ProposedTest.model_validate(json.loads((FIX / "proposed_test.json").read_text(encoding="utf-8")))


def test_repair_feedback_names_a_false_expect_when_the_amount_is_right():
    """eval 2026-12-05, F5: fixed/normal failed with expected == actual, and the feedback did not say the
    model's `expect` was the problem, so all repairs failed. The feedback now says so and shows the field values."""
    p = TestProposal(title="t", action="price", sku="PUB-001", channel="web", expect={"neq": ["item.price_irr", "tariff.price_irr"]})
    validation, problems = validate_test(build_case(p, "T-1", "INC-1"))
    assert not validation.valid
    fixed = next(x for x in problems if x.startswith("روی fixed"))
    assert "شرط expect" in fixed and '"item.price_irr": 129900' in fixed and '"tariff.price_irr": 129900' in fixed
