"""Whitelist of fields a rule condition may reference (docs/PLAN.md «موتور قواعد»).

A string operand whose first segment is one of NAMESPACES is a field reference; every other
string is a literal ("standard", "DATA-48G-180D"). A reference inside a known namespace that is
not listed here is an error (UnknownFieldError), never a silent False — a typo in an extracted
rule must stop the rule, not pass it.

Namespaces:
- item     catalog item under rehearsal (CatalogItem + derived price_per_gb_irr)
- band     assumed price band per GB (TariffBand)
- event    sales/usage event (Event + the purchase flags the SUT needs)
- charge   what the system under test actually did (amount, MB, rating ratio, debits)
- registry reference lists: `domestic` = regulator's eligibility (the truth), `registered` = the operator's
             own preferential registry as the system under test holds it (what may be wrong, F2)
- tariff   approved tariff values for the case at hand (domestic ratio, current price)

Types are what the evaluator accepts at run time; `int` means a real int, never a bool.
"""

from __future__ import annotations

FIELDS: dict[str, type | tuple[type, ...]] = {
    # item
    "item.sku": str,
    "item.operator": str,
    "item.name_fa": str,
    "item.kind": str,
    "item.channel": str,
    "item.data_mb": int,
    "item.days": int,
    "item.price_irr": int,
    "item.price_per_gb_irr": int,  # price_irr * 1024 // data_mb (derived, rials excl. VAT)
    "item.version": int,
    # band
    "band.band_id": str,
    "band.floor_per_gb_irr": int,
    "band.ceiling_per_gb_irr": int,
    # event
    "event.kind": str,
    "event.sku": str,
    "event.service_id": str,
    "event.channel": str,
    "event.volume_mb": int,
    "event.charged_irr": int,
    "event.charged_mb": int,
    "event.payment_id": str,
    "event.first_purchase": bool,
    "event.early_renewal": bool,
    # charge (output of the system under test)
    "charge.amount_irr": int,
    "charge.charged_mb": int,
    "charge.rate": str,  # rating ratio applied, "1/3" | "1/2" | "1/1"
    "charge.debits": int,  # number of debits made for one payment id
    "charge.debit_total_irr": int,
    # registry
    "registry.domestic": list,  # service ids eligible for the preferential tariff (regulator)
    "registry.registered": list,  # service ids in the operator's preferential registry (system under test)
    # tariff
    "tariff.domestic_rate": str,  # approved ratio for the event's service
    "tariff.price_irr": int,  # approved current list price of the item
    "tariff.changed": bool,  # a published tariff change applies to this item
}

NAMESPACES: frozenset[str] = frozenset(path.split(".", 1)[0] for path in FIELDS)
