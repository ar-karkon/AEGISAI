"""Approved demo RuleSet for campaign circular CIRC-1405-07 — stand-in until WS2 extraction.

The first two rules match contracts/fixtures/ruleset.json. The others turn the remaining fault
families into rules a rehearsal can test. Every rule cites a clause of the sample circular
(contracts/fixtures/document.json) and quotes it exactly (test: tests/test_rehearsal.py).

R-DOMESTIC-RATE follows clause 5 to the letter: «سرویس‌های داخلی **ثبت‌شده**» — services in the operator's
registry. A new service the operator never registered falls outside it, so F2 passes the rehearsal and is
found after launch (docs/PLAN.md: F2 → «پایش پس از عرضه»); the incident then adds the general test
«every ELIGIBLE service gets the preferential rate» to memory, which stops the next campaign.
"""

from __future__ import annotations

from app.schemas import RuleSet

DEMO_RULESET_ID = "RS-07-DEMO"
DOC = "CIRC-1405-07"


QUOTES = {
    "2": "در بازه کف و سقف مصوب تعرفه باشد",
    "3": "قیمت بسته ۴۸ گیگابایت شش‌ماهه ۱٬۱۵۰٬۰۰۰ ریال",
    "4": "تمدید بسته، حتی پیش از پایان اعتبار، به قیمت فهرست انجام می‌شود",
    "5": "با ضریب تعرفه داخلی محاسبه می‌شود",
    "6": "برای هر پرداخت فقط یک بار وجه از حساب مشترک کسر می‌شود",
    "8": "در همه کانال‌های فروش",
}


def _rule(rule_id: str, description: str, clause: str, when: dict | None, assert_: dict) -> dict:
    return {"rule_id": rule_id, "description": description, "when": when, "assert": assert_, "severity": "block",
            "source": {"document_id": DOC, "clause_no": clause, "quote": QUOTES[clause]}, "status": "approved",
            "proposed_by": "human"}


def demo_ruleset() -> RuleSet:
    rules = [
        _rule("R-PRICE-BAND", "قیمت هر گیگ بسته داده در بازه مصوب", "2", {"eq": ["item.kind", "standard"]},
              {"and": [{"gte": ["item.price_per_gb_irr", "band.floor_per_gb_irr"]},
                       {"lte": ["item.price_per_gb_irr", "band.ceiling_per_gb_irr"]}]}),
        _rule("R-BUNDLE-PRICE", "قیمت بسته ۴۸ گیگ شش‌ماهه ۱٬۱۵۰٬۰۰۰ ریال", "3", {"eq": ["item.sku", "DATA-48G-180D"]},
              {"eq": ["item.price_irr", 1150000]}),
        _rule("R-RENEWAL-PRICE", "تمدید به قیمت فهرست، بدون تخفیف خرید اول", "4", {"eq": ["event.kind", "renewal"]},
              {"eq": ["charge.amount_irr", "tariff.price_irr"]}),
        _rule("R-DOMESTIC-RATE", "ترافیک سرویس داخلی ثبت‌شده با ضریب ترجیحی", "5", {"in": ["event.service_id", "registry.registered"]},
              {"eq": ["charge.rate", "tariff.domestic_rate"]}),
        _rule("R-PAYMENT-ONCE", "هر پرداخت فقط یک بار کسر شود", "6", {"eq": ["event.kind", "payment_callback"]},
              {"eq": ["charge.debits", 1]}),
        _rule("R-TARIFF-ALL-CHANNELS", "تعرفه جدید در همه کانال‌های فروش اعمال شود", "8", {"eq": ["tariff.changed", True]},
              {"eq": ["item.price_irr", "tariff.price_irr"]}),
    ]
    return RuleSet.model_validate({"id": DEMO_RULESET_ID, "document_id": DOC, "version": 1, "rules": rules,
                                   "locked": True, "locked_by": "human:demo"})
