"""rehearsal/extract.py against contracts/fixtures/document.json with a fake model."""

from __future__ import annotations

import json
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from app import llm
from app.llm import LLMError, LLMResult
from app.rehearsal import extract
from app.rehearsal.extract import ClauseProposal, extract_rules, numbers_in, split_clauses
from app.schemas import Document, RuleStatus

_FULL = Document.model_validate_json((Path(__file__).resolve().parents[2] / "contracts/fixtures/document.json").read_text(encoding="utf-8"))
# the fake model below answers clauses 2, 3, 5 and 7; clauses 4, 6 and 8 (WS1's F3/F4/F5 rules) are left out here
DOC = _FULL.model_copy(update={"clauses": [c for c in _FULL.clauses if c.no in ("2", "3", "5", "7")]})


def rule(**kw):
    base = {
        "rule_id": "R-BUNDLE-PRICE",
        "description": "قیمت بسته ۴۸ گیگ شش‌ماهه",
        "when": {"eq": ["item.sku", "DATA-48G-180D"]},
        "assert": {"eq": ["item.price_irr", 1150000]},
        "severity": "block",
        "clause_no": "3",
        "quote": "۱٬۱۵۰٬۰۰۰ ریال",
        "confidence_bp": 9800,
    }
    return base | kw


GOOD = {
    "2": {"rules": [rule(rule_id="R-PRICE-BAND", clause_no="2", quote="در بازه کف و سقف مصوب",
                         when=None, **{"assert": {"and": [
                             {"gte": ["item.price_per_gb_irr", "band.floor_per_gb_irr"]},
                             {"lte": ["item.price_per_gb_irr", "band.ceiling_per_gb_irr"]}]}})]},
    "3": {"rules": [rule()]},
    "5": {"rules": [rule(rule_id="R-DOMESTIC-RATE", clause_no="5", quote=None, when={"in": ["event.service_id", "registry.domestic"]},
                         **{"assert": {"eq": ["charge.rate", "tariff.domestic_rate"]}})]},
    "7": {"rules": [rule(rule_id="R-SPECIAL-DISCOUNT", clause_no="7", quote="تخفیف ویژه", severity="warn",
                         when={"eq": ["event.first_purchase", True]}, **{"assert": {"eq": ["item.kind", "special"]}})],
          "ambiguous_terms": ["مشترکان خاص"]},
}


def fake(answers: dict[str, dict | Exception], cost: int | None = 100):
    calls: list[tuple[str, list[dict]]] = []

    def complete(task, messages, schema):
        assert schema is ClauseProposal
        calls.append((task, messages))
        no = task.rsplit("/", 1)[1]
        a = answers[no]
        if isinstance(a, Exception):
            raise a
        return LLMResult(value=ClauseProposal.model_validate_json(json.dumps(a)), model="m", tokens_in=10, tokens_out=5,
                         cost_irr=cost, latency_ms=1, calls=1, mode="json_schema")

    complete.calls = calls
    return complete


def test_fixture_document_rules_with_sources():
    res = extract_rules(DOC, complete=fake(GOOD))
    by_id = {r.rule_id: r for r in res.rules}
    assert set(by_id) == {"R-PRICE-BAND", "R-BUNDLE-PRICE", "R-DOMESTIC-RATE", "R-SPECIAL-DISCOUNT"}
    assert all(r.source.document_id == DOC.id for r in res.rules)
    assert by_id["R-BUNDLE-PRICE"].source.clause_no == "3"
    assert by_id["R-DOMESTIC-RATE"].source.quote == DOC.clauses[2].text  # no quote → whole clause
    assert by_id["R-BUNDLE-PRICE"].status == RuleStatus.draft
    assert all(r.proposed_by == "model" and r.status != RuleStatus.approved for r in res.rules)
    assert res.rejected == [] and res.tokens_in == 40 and res.cost_irr == 400


def test_ambiguous_clause_becomes_unresolved():
    res = extract_rules(DOC, complete=fake(GOOD))
    special = next(r for r in res.rules if r.rule_id == "R-SPECIAL-DISCOUNT")
    assert special.status == RuleStatus.unresolved
    assert res.unresolved_clauses == ["7"]
    c7 = next(c for c in res.clauses if c.no == "7")
    assert "مشترکان خاص" in c7.ambiguous_terms and "پایان روز" in c7.ambiguous_terms


def test_lexicon_catches_ambiguity_the_model_missed():
    doc = DOC.model_copy(update={"clauses": [DOC.clauses[3].model_copy(update={"ambiguous_terms": []})]})
    answers = {"7": GOOD["7"] | {"ambiguous_terms": []}}
    res = extract_rules(doc, complete=fake(answers))
    assert res.rules[0].status == RuleStatus.unresolved


def test_model_terms_not_in_text_are_ignored():
    answers = {"3": {"rules": [rule()], "ambiguous_terms": ["عبارتی که در بند نیست"]}}
    doc = DOC.model_copy(update={"clauses": [DOC.clauses[1]]})
    res = extract_rules(doc, complete=fake(answers))
    assert res.rules[0].status == RuleStatus.draft and res.unresolved_clauses == []


def _only3(r):
    return DOC.model_copy(update={"clauses": [DOC.clauses[1]]}), {"3": {"rules": [r]}}


def test_rule_citing_another_clause_is_rejected():
    doc, ans = _only3(rule(clause_no="5"))
    res = extract_rules(doc, complete=fake(ans))
    assert res.rules == [] and res.rejected[0].reason == "wrong_clause"


def test_rule_without_source_is_rejected():
    doc, ans = _only3(rule(clause_no=" "))
    res = extract_rules(doc, complete=fake(ans))
    assert res.rejected[0].reason == "missing_source"


def test_invented_quote_is_rejected():
    doc, ans = _only3(rule(quote="قیمت بسته ۹۹ گیگ"))
    assert extract_rules(doc, complete=fake(ans)).rejected[0].reason == "quote_not_in_clause"


def test_invented_amount_is_rejected_but_toman_to_rial_is_fine():
    doc, ans = _only3(rule(**{"assert": {"eq": ["item.price_irr", 1250000]}}))
    assert extract_rules(doc, complete=fake(ans)).rejected[0].reason == "number_not_in_clause"
    toman = DOC.clauses[1].model_copy(update={"text": "قیمت بسته ۴۸ گیگابایت شش‌ماهه ۱۱۵٬۰۰۰ تومان تعیین می‌شود."})
    doc2 = DOC.model_copy(update={"clauses": [toman]})
    res = extract_rules(doc2, complete=fake({"3": {"rules": [rule(quote=None)]}}))
    assert len(res.rules) == 1


def test_unknown_field_and_malformed_condition_are_rejected():
    doc, ans = _only3(rule(**{"assert": {"eq": ["item.secret_discount", 1]}}))
    assert extract_rules(doc, complete=fake(ans)).rejected[0].reason == "unknown_field"
    doc, ans = _only3(rule(**{"assert": {"eq": ["item.price_irr"]}}))
    assert extract_rules(doc, complete=fake(ans)).rejected[0].reason == "bad_condition"
    doc, ans = _only3(rule(**{"assert": {"eq": ["item.price_irr", 1150000], "neq": ["item.days", 180]}}))
    assert extract_rules(doc, complete=fake(ans)).rejected[0].reason == "bad_condition"


def test_duplicate_rule_ids_are_made_unique():
    doc, _ = _only3(rule())
    res = extract_rules(doc, complete=fake({"3": {"rules": [rule(), rule(rule_id="bundle price")]}}))
    assert [r.rule_id for r in res.rules] == ["R-BUNDLE-PRICE", "R-BUNDLE-PRICE-2"]


def test_model_failure_on_one_clause_does_not_stop_the_rest():
    res = extract_rules(DOC, complete=fake(GOOD | {"5": LLMError("timeout")}))
    assert [r.reason for r in res.rejected] == ["llm_error"]
    assert len(res.rules) == 3 and len(res.clauses) == 4


def test_unknown_cost_is_none_not_zero():
    assert extract_rules(DOC, complete=fake(GOOD, cost=None)).cost_irr is None


def test_clause_is_sent_as_untrusted_data():
    f = fake(GOOD)
    extract_rules(DOC, complete=f)
    task, messages = f.calls[1]
    assert task == "extract:CIRC-1405-07/3"
    assert "غیرقابل اعتماد" in messages[0]["content"]
    assert "<clause>\n" + DOC.clauses[1].text + "\n</clause>" in messages[1]["content"]


def test_default_completer_is_llm_module(monkeypatch):
    seen = []
    monkeypatch.setattr(llm, "complete_json_with_usage", lambda *a, **k: seen.append(a) or fake(GOOD)(*a))
    extract_rules(DOC)
    assert len(seen) == 4


def test_split_clauses_persian_numbering():
    text = "بند ۲: قیمت هر گیگ در بازه مصوب باشد.\nبند ۳: قیمت بسته ۱٬۱۵۰٬۰۰۰ ریال.\n7- مشترکان خاص تا پایان روز تخفیف دارند."
    cs = split_clauses(text)
    assert [c.no for c in cs] == ["2", "3", "7"]
    for c in cs:
        assert text[c.start_offset : c.end_offset] == c.text
    assert cs[2].ambiguous_terms and not cs[0].ambiguous_terms
    assert split_clauses("متن بدون شماره") [0].no == "1"
    assert split_clauses("  ") == []


@given(st.integers(min_value=0, max_value=10**12))
def test_numbers_in_reads_persian_grouped_digits(n):
    grouped = f"{n:,}".replace(",", "٬").translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
    assert n in numbers_in(f"مبلغ {grouped} ریال")


def test_whitelist_is_ws1_fields():
    from app.rules.fields import FIELDS

    assert extract.allowed_fields() == frozenset(FIELDS)


def test_noise_in_clause_no_is_not_a_wrong_clause():
    """Qwen3 on the gateway (2026-12-05) wrote clause_no "quote" or ", " for a rule of the clause it was asked about."""
    doc, ans = _only3(rule(clause_no="quote"))
    res = extract_rules(doc, complete=fake(ans))
    assert res.rejected == [] and len(res.rules) == 1


def test_self_comparison_and_impossible_values_are_rejected():
    doc, ans = _only3(rule(when={"eq": ["event.kind", "payment_callback"]}, **{"assert": {"eq": ["event.payment_id", "event.payment_id"]}}))
    assert extract_rules(doc, complete=fake(ans)).rejected[0].reason == "bad_condition"
    doc, ans = _only3(rule(when={"eq": ["event.kind", "campaign"]}))
    res = extract_rules(doc, complete=fake(ans))
    assert res.rejected[0].reason == "bad_condition" and "campaign" in res.rejected[0].detail


def test_rule_that_builds_no_test_is_moved_to_rejected():
    from app.rehearsal.extract import drop_untestable

    doc, ans = _only3(rule(when={"eq": ["event.first_purchase", True]}, **{"assert": {"eq": ["item.kind", "special"]}}))
    res = drop_untestable(extract_rules(doc, complete=fake(ans)))
    assert res.rules == [] and [r.reason for r in res.rejected] == ["no_test"]
    doc, ans = _only3(rule())  # the sample's R-BUNDLE-PRICE shape: builds tests
    assert len(drop_untestable(extract_rules(doc, complete=fake(ans))).rules) == 1


def test_prompt_carries_examples_and_related_catalog_items():
    from app.rehearsal.extract import allowed_fields, build_messages

    doc, _ = _only3(rule())
    system, user = (m["content"] for m in build_messages(doc, doc.clauses[0], allowed_fields()))
    assert "DATA-48G-180D" in system and "payment_callback" in system  # examples from RS-07-DEMO
    assert "DATA-48G-180D" in user  # the 48 GB item named by the clause


def test_payment_rules_block_and_ids_stay_readable():
    doc, ans = _only3(rule(rule_id="R-CIRC-DEMO-01-01---پرداخت", severity="warn",
                           when={"eq": ["event.kind", "payment_callback"]}, **{"assert": {"eq": ["charge.debits", 1]}}))
    r = extract_rules(doc, complete=fake(ans)).rules[0]
    assert r.severity == "block" and "--" not in r.rule_id


def test_type_mismatch_is_rejected_at_extraction_not_at_run_time():
    """Qwen3 wrote `registry.registered == true` (a list against a bool): every rehearsal test became an error."""
    doc, ans = _only3(rule(when={"and": [{"eq": ["registry.domestic", True]}, {"eq": ["registry.registered", True]}]},
                           **{"assert": {"eq": ["charge.rate", "tariff.domestic_rate"]}}))
    res = extract_rules(doc, complete=fake(ans))
    assert res.rules == [] and res.rejected[0].reason == "bad_condition" and "list" in res.rejected[0].detail
    doc, ans = _only3(rule(when={"in": ["event.service_id", "registry.registered"]}, **{"assert": {"eq": ["charge.rate", "tariff.domestic_rate"]}}))
    assert len(extract_rules(doc, complete=fake(ans)).rules) == 1


def test_a_sentence_in_clause_no_is_noise_even_with_digits():
    """Seen on the server: clause_no was an English sentence containing «1/3»; only a bare number is a citation."""
    doc, ans = _only3(rule(clause_no="The rate assertion ensures traffic at the domestic tariff (1/3 of international)."))
    assert extract_rules(doc, complete=fake(ans)).rejected == []
    for cited, ok in (("بند ۳", True), ("§3", True), ("4", False)):
        doc, ans = _only3(rule(clause_no=cited))
        assert (extract_rules(doc, complete=fake(ans)).rejected == []) is ok
