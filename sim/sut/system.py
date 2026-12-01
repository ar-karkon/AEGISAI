"""Simulated sales/billing system (SUT). Three versions: normal, buggy, fixed.

This is the system AEGIS tests — written like an operator's sales system would be, NOT like the
oracle: it keeps a catalog it imported, a registry of preferential services, a tariff table and a
payment ledger, and it reads `data/public/` through its own loader (config.py). It never imports
`sim/oracle.py`; the oracle never imports this package (test: sim/tests/test_independence.py).

Version behaviour comes only from `sim.faults.FaultConfig`:
- normal: switches off.
- buggy:  the same code with one or more switches on (all five by default).
- fixed:  the same code with switches off — the state after the fix is deployed.

Money is integer rials excl. VAT; times are UTC-aware.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from app.schemas import CatalogItem, Event, FaultFamily
from sim.faults import FaultConfig

from . import config


@dataclass
class ChargeResult:
    amount_irr: int | None = None  # amount billed for a sale/renewal
    charged_mb: int | None = None  # MB taken from the bundle for usage
    rate: str | None = None  # rating ratio applied to usage
    debits: int | None = None  # debits made so far for this payment id
    debit_total_irr: int | None = None  # rials debited so far for this payment id


@dataclass
class _Payment:
    amount_irr: int
    debits: int = 0
    total_irr: int = 0


@dataclass
class SalesSystem:
    faults: FaultConfig
    catalog: dict[str, CatalogItem] = field(default_factory=dict)
    registry: dict[str, tuple[str, datetime]] = field(default_factory=dict)  # service_id -> (group, registered_at)
    payments: dict[str, _Payment] = field(default_factory=dict)

    @property
    def version(self) -> str:
        return self.faults.version.value

    # ---------------------------------------------------------------- catalog

    def import_item(self, item: CatalogItem) -> CatalogItem:
        """Load a catalog record into the sales system (the step where 1397's zero went missing)."""
        price = item.price_irr
        if self.faults.on(FaultFamily.F1) and item.sku == self.faults.target(FaultFamily.F1):
            price = int(str(price)[:-1] or "0")  # one zero dropped while keying the price in
        stored = item.model_copy(update={"price_irr": price})
        self.catalog[item.sku] = stored
        return stored

    def price(self, item: CatalogItem, channel: str | None = None, at: datetime | None = None) -> int:
        """List price the system sells `item` at, on `channel`, at time `at` (rials excl. VAT)."""
        stored = self.catalog.get(item.sku) or self.import_item(item)
        price = stored.price_irr
        at = at or config.DEFAULT_SALE_AT
        missed = self.faults.on(FaultFamily.F5) and channel == self.faults.target(FaultFamily.F5)
        if at >= config.TARIFF_EFFECTIVE_AT and not missed and stored.data_mb:
            price = config.tariff_changes().get((stored.operator, stored.days, stored.data_mb, price), price)
        return price

    # ---------------------------------------------------------------- domestic registry

    def register_service(self, service_id: str, group: str, at: datetime) -> None:
        """Add a launched domestic service to the operator's preferential registry."""
        if self.faults.on(FaultFamily.F2) and service_id == self.faults.target(FaultFamily.F2):
            return  # launch announced, registry entry never made
        self.registry[service_id] = (group, at)

    def registered(self, at: datetime) -> list[str]:
        """Service ids in the operator's preferential registry at `at` (what an operator report would list)."""
        return sorted(sid for sid, (_, since) in self.registry.items() if since <= at)

    def _usage_rate(self, service_id: str | None, at: datetime) -> str:
        if not service_id or at < config.TARIFF_EFFECTIVE_AT:
            return "1/1"
        entry = self.registry.get(service_id)
        if entry is None or entry[1] > at:
            return "1/1"
        return config.domestic_ratios().get(entry[0], "1/1")

    # ---------------------------------------------------------------- charging

    def charge(self, event: Event, *, item: CatalogItem | None = None, first_purchase: bool = False,
               early_renewal: bool = False, first_purchase_discount_bp: int = 0) -> ChargeResult:
        if event.kind in ("purchase", "renewal"):
            if item is None:
                raise ValueError("a sale needs the catalog item")
            amount = self.price(item, event.channel.value if event.channel else None, event.occurred_at)
            reapply = self.faults.on(FaultFamily.F3) and event.kind == "renewal" and early_renewal
            if first_purchase_discount_bp and ((first_purchase and event.kind == "purchase") or reapply):
                amount = amount * (10000 - first_purchase_discount_bp) // 10000
            if event.payment_id:
                self.payments[event.payment_id] = _Payment(amount)
            return ChargeResult(amount_irr=amount)
        if event.kind == "usage":
            if event.volume_mb is None:
                raise ValueError("usage without volume")
            rate = self._usage_rate(event.service_id, event.occurred_at)
            num, den = (int(x) for x in rate.split("/"))
            return ChargeResult(charged_mb=-(-event.volume_mb * num // den), rate=rate)
        if event.kind == "payment_callback":
            return self._callback(event)
        raise ValueError(f"unsupported event kind {event.kind}")

    def _callback(self, event: Event) -> ChargeResult:
        pay = self.payments.get(event.payment_id or "")
        if pay is None:
            raise ValueError("callback for an unknown payment")
        if pay.debits == 0 or self.faults.on(FaultFamily.F4):  # without F4 the payment id is an idempotency key
            pay.debits += 1
            pay.total_irr += pay.amount_irr
        return ChargeResult(debits=pay.debits, debit_total_irr=pay.total_irr)
