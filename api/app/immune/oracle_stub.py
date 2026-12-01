"""Deterministic expectation for one event — TEMPORARY stand-in for WS1's `sim/oracle.py`.

Interface the monitor depends on (docs/TEAM.md «رابط‌ها»): `expected(event) -> Check`.
When WS1 ships `oracle.expected(event_or_item, ruleset)`, `OracleStub` is replaced by an adapter
around it; nothing else in immune/ changes.

Written from the published reference data only (catalog + announced changes, campaign config,
regulatory eligibility of domestic services, price band). It imports nothing from sim/ — in
particular not the generator's billing stub — so a shared mistake cannot hide a fault.

Conventions to confirm with WS1 (also in data/DATA_CARD.md):
- money is rials excl. VAT;
- data charged for a domestic service = ceil(volume_mb x rate_ratio), by ELIGIBILITY (rate_ratio),
  not by the operator's own registry (`registered_at`) — the registry is what may be wrong.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app import schemas

from .reference import Reference

Metric = Literal["price", "usage", "payment", "band"]


@dataclass
class Check:
    metric: Metric
    ok: bool | None  # None = cannot decide (incomplete data) -> counted neither way
    expected: int | list[int] | None = None
    actual: int | None = None
    delta_irr: int = 0  # actual - expected in rials (data valued at the bundle's price per MB)
    note: str = ""


class OracleStub:
    def __init__(self, ref: Reference):
        self.ref = ref
        self.sales: dict[str, int] = {}  # payment_id -> sale amount seen so far
        self.callbacks: dict[str, int] = {}  # payment_id -> callbacks seen so far

    def check(self, ev: schemas.Event) -> list[Check]:
        if ev.kind in ("purchase", "renewal"):
            return self._sale(ev)
        if ev.kind == "usage":
            return [self._usage(ev)]
        if ev.kind == "payment_callback":
            return [self._callback(ev)]
        if ev.kind == "refund":
            return [self._refund(ev)]
        return []

    def _sale(self, ev: schemas.Event) -> list[Check]:
        if ev.payment_id:
            self.sales[ev.payment_id] = ev.charged_irr
        list_price = self.ref.price_at(ev.sku, ev.occurred_at) if ev.sku else None
        if list_price is None:
            return [Check("price", None, note="unknown sku")]
        allowed = [list_price]
        camp = self.ref.campaign_of.get(ev.sku)
        fp = self.ref.first_purchase_bp.get(camp, 0) if camp else 0
        if fp and ev.kind == "purchase":
            # first purchase in a campaign gets the discount; history before the feed is unknown, so both are valid
            allowed.append(list_price * (10000 - fp) // 10000)
        ok = ev.charged_irr in allowed
        nearest = min(allowed, key=lambda p: abs(ev.charged_irr - p))
        checks = [Check("price", ok, allowed if len(allowed) > 1 else list_price, ev.charged_irr,
                        0 if ok else ev.charged_irr - nearest, "" if ok else "charged != approved price")]
        checks.append(self._band(ev, list_price))
        return checks

    def _band(self, ev: schemas.Event, list_price: int) -> Check:
        item, band = self.ref.items.get(ev.sku), self.ref.band
        if band is None or item is None or not item.data_mb or item.kind != "standard":
            return Check("band", None)
        per_gb = list_price * 1024 // item.data_mb
        ok = band.floor_per_gb_irr <= per_gb <= band.ceiling_per_gb_irr
        # the correct price is unknown when the catalog itself is wrong: no rial impact is claimed
        return Check("band", ok, [band.floor_per_gb_irr, band.ceiling_per_gb_irr], per_gb, 0,
                     "" if ok else "price per GB outside the approved band")

    def _usage(self, ev: schemas.Event) -> Check:
        if ev.volume_mb is None or ev.charged_mb is None:
            return Check("usage", None, note="missing volume")
        num, den = 1, 1
        if ev.service_id:
            svc = self.ref.services.get(ev.service_id)
            if svc is None:
                return Check("usage", None, note="unknown service")
            num, den = (int(x) for x in svc.rate_ratio.split("/"))
        expected = -(-ev.volume_mb * num // den)
        ok = ev.charged_mb == expected
        delta = 0
        if not ok:
            pm = self.ref.price_per_mb(ev.sku, ev.occurred_at) if ev.sku else None
            delta = (ev.charged_mb - expected) * pm[0] // pm[1] if pm else 0
        return Check("usage", ok, expected, ev.charged_mb, delta, "" if ok else "charged MB != volume x approved ratio")

    def _callback(self, ev: schemas.Event) -> Check:
        pid = ev.payment_id
        if not pid:
            return Check("payment", None, note="no payment id")
        n = self.callbacks[pid] = self.callbacks.get(pid, 0) + 1
        if n > 1:
            return Check("payment", False, 0, ev.charged_irr, ev.charged_irr, "second debit for one payment")
        sale = self.sales.get(pid)
        if sale is None:
            return Check("payment", None, note="sale not seen yet")
        ok = ev.charged_irr == sale
        return Check("payment", ok, sale, ev.charged_irr, ev.charged_irr - sale, "" if ok else "debit != sale amount")

    def _refund(self, ev: schemas.Event) -> Check:
        sale = self.sales.get(ev.payment_id or "")
        if sale is None:
            return Check("price", None, note="refund of unseen sale")
        ok = ev.charged_irr == -sale
        return Check("price", ok, -sale, ev.charged_irr, ev.charged_irr + sale, "" if ok else "refund != sale amount")
