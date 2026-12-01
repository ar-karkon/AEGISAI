"""Oracle: the correct amount for a case, computed from approved rules and data/public/ only.

Independence (docs/PLAN.md, sim/CLAUDE.md): this module never imports `sim/sut/` and shares no
calculation code with it. It reads the public CSVs with its own loader, converts the Jalali
effective date itself, and maps tariff rules to service groups by their text — the SUT does each
of these differently, so a mistake in one does not silently repeat in the other.
sim/tests/test_independence.py enforces the import boundary in both directions.

What it decides
- price(item, at)         approved list price: the catalog price, moved by a published tariff change
                          (Irancell table of 1405-08-01) once it is in force. Channel never matters:
                          a change applies in every channel (TR-03 «در همه کانال‌های فروش»).
- sale_amount(...)        price minus the first-purchase discount, only on a first purchase.
- usage(service, ...)     MB to deduct: ceil(volume x ratio) for a service ELIGIBLE under the regulator's
                          rule (TR-01 messengers 1/3, TR-02 sites 1/2) from 1405-08-01 — eligibility,
                          not the operator's registry, which is what may be wrong (F2).
- debits(sale_amount)     one debit of the sale amount per payment id, however many callbacks arrive.
- band(extra)             assumed price band per GB (see `band`).
- violations(ruleset,ctx) approved rules whose `when` holds and whose `assert` fails.

Money: integer rials excl. VAT. Price per GB = price_irr * 1024 // data_mb (same convention as the
public catalog and data/DATA_CARD.md).
"""

from __future__ import annotations

import csv
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from functools import cache
from pathlib import Path
from typing import Any

from app.rules import MissingData, approved, evaluate
from app.schemas import CatalogItem, Event, RuleSet, TariffBand

PUBLIC = Path(__file__).resolve().parents[1] / "data" / "public"
TEHRAN = timezone(timedelta(hours=3, minutes=30))
BAND_FLOOR_FACTOR_BP = 5000  # 0.5 x lowest price per GB  (same factors as data/DATA_CARD.md)
BAND_CEILING_FACTOR_BP = 15000  # 1.5 x highest price per GB


# ------------------------------------------------------------------ public data (own loader)

def _read(name: str) -> list[dict[str, str]]:
    with open(PUBLIC / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def jalali_to_gregorian(jy: int, jm: int, jd: int) -> date:
    """Arithmetic Jalali -> Gregorian (33-year cycle), valid for 1300..1500."""
    jy += 1595
    days = -355668 + 365 * jy + (jy // 33) * 8 + ((jy % 33) + 3) // 4 + jd
    days += (jm - 1) * 31 if jm < 7 else (jm - 7) * 30 + 186
    gy = 400 * (days // 146097)
    days %= 146097
    if days > 36524:
        days -= 1
        gy += 100 * (days // 36524)
        days %= 36524
        if days >= 365:
            days += 1
    gy += 4 * (days // 1461)
    days %= 1461
    if days > 365:
        gy += (days - 1) // 365
        days = (days - 1) % 365
    return date(gy, 1, 1) + timedelta(days=days)


def _effective_utc(jalali: str) -> datetime:
    y, m, d = (int(x) for x in jalali.split("-"))
    g = jalali_to_gregorian(y, m, d)
    return datetime(g.year, g.month, g.day, tzinfo=TEHRAN).astimezone(UTC)


@dataclass(frozen=True)
class _Ratio:
    num: int
    den: int
    effective_at: datetime

    @property
    def text(self) -> str:
        return f"{self.num}/{self.den}"


@cache
def domestic_ratios() -> dict[str, _Ratio]:
    """Service group -> preferential ratio, from the ratio rows of tariff_rules_public.csv."""
    out = {}
    for r in _read("tariff_rules_public.csv"):
        if r["type"] != "ratio":
            continue
        group = "messenger" if "پیام‌رسان" in r["rule_fa"] else "site" if "وب‌سایت" in r["rule_fa"] else None
        if group is None:
            raise ValueError(f"ratio rule {r['rule_id']} names no known service group")
        num, den = r["value"].split("/")
        out[group] = _Ratio(int(num), int(den), _effective_utc(r["effective"]))
    return out


@cache
def _price_changes() -> tuple[datetime, dict[tuple[str, int, int, int], int]]:
    name = "irancell_tariff_change_1405-08-01.csv"
    effective = _effective_utc(name.removesuffix(".csv").rsplit("_", 1)[1])
    rows = {}
    for r in _read(name):
        before = r["price_rial_before_1405_08_01"].strip()
        if before:
            key = (r["operator"], int(r["days"]), round(float(r["data_gb"]) * 1024), int(before))
            rows[key] = int(r["price_rial_from_1405_08_01"])
    return effective, rows


@cache
def public_catalog() -> tuple[CatalogItem, ...]:
    """Public catalog in rials excl. VAT (price_toman_excl_vat x 10); MB = GB x 1024."""
    items = []
    for n, r in enumerate(_read("catalog_public_1405-08.csv"), 1):
        gb = r["data_gb"].strip()
        items.append(CatalogItem(sku=f"PUB-{n:03d}", operator=r["operator"], name_fa=f"{r['package']} {r['days']} روزه",
                                 data_mb=round(float(gb) * 1024) if gb else None, days=int(r["days"]),
                                 price_irr=int(r["price_toman_excl_vat"]) * 10, kind=r["kind"]))
    return tuple(items)


# ------------------------------------------------------------------ calculations

def per_gb(item: CatalogItem) -> int | None:
    return item.price_irr * 1024 // item.data_mb if item.data_mb else None


def band(extra: Iterable[CatalogItem] = ()) -> TariffBand:
    """Assumed price band per GB for standard data bundles (assumed=True).

    TR-06 says sales must lie between a floor and a ceiling approved by the regulator, but the
    numbers are not public (data/DATA_CARD.md). The band is therefore derived from real prices:
    floor = 0.5 x the lowest and ceiling = 1.5 x the highest price per GB among the standard bundles
    of the public 1405 catalog AND the documented approved prices of the campaign under rehearsal
    (`extra`, e.g. DATA-48G-180D at 1,150,000 rials from INC-PUB-01). Without the campaign prices the
    correct 1397 price of the 48 GB bundle (23,958 rials/GB) would sit below a floor built from 1405
    prices only and block a correct launch (decision with the WS1 owner, docs/DECISIONS.md).
    Only APPROVED prices go in — never what the system under test charged.
    """
    values = [v for it in (*public_catalog(), *extra) if it.kind == "standard" and (v := per_gb(it)) is not None]
    return TariffBand(band_id="BAND-DATA-ASSUMED", floor_per_gb_irr=min(values) * BAND_FLOOR_FACTOR_BP // 10000,
                      ceiling_per_gb_irr=max(values) * BAND_CEILING_FACTOR_BP // 10000, assumed=True)


def tariff_change(item: CatalogItem, at: datetime) -> int | None:
    """New approved price if a published change applies to this item at `at`, else None."""
    effective, rows = _price_changes()
    if at < effective or not item.data_mb:
        return None
    return rows.get((item.operator, item.days, item.data_mb, item.price_irr))


def price(item: CatalogItem, at: datetime) -> int:
    changed = tariff_change(item, at)
    return item.price_irr if changed is None else changed


def sale_amount(item: CatalogItem, at: datetime, *, kind: str, first_purchase: bool, first_purchase_discount_bp: int = 0) -> int:
    p = price(item, at)
    if kind == "purchase" and first_purchase and first_purchase_discount_bp:
        p -= p * first_purchase_discount_bp // 10000 + (1 if p * first_purchase_discount_bp % 10000 else 0)
    return p


def eligible_ratio(group: str | None, at: datetime) -> _Ratio | None:
    r = domestic_ratios().get(group or "")
    return r if r and at >= r.effective_at else None


def usage(volume_mb: int, group: str | None, at: datetime) -> tuple[int, str]:
    """(MB to deduct, ratio text) for `volume_mb` of traffic to a service of `group`."""
    r = eligible_ratio(group, at)
    if r is None:
        return volume_mb, "1/1"
    q, rem = divmod(volume_mb * r.num, r.den)
    return q + (1 if rem else 0), r.text


def debits(sale_irr: int) -> tuple[int, int]:
    """(debit count, total) for one payment: exactly one debit of the sale amount."""
    return 1, sale_irr


# ------------------------------------------------------------------ rules

def violations(ruleset: RuleSet, ctx: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Approved rules that apply to `ctx` and fail. Rules lacking data for `ctx` are skipped."""
    out = []
    for rule in approved(ruleset):
        try:
            if rule.when is not None and not evaluate(rule.when, ctx):
                continue
            if not evaluate(rule.assert_, ctx):
                out.append(rule.rule_id)
        except MissingData:
            continue
    return out


def item_context(item: CatalogItem, b: TariffBand | None = None) -> dict[str, dict[str, Any]]:
    d = item.model_dump(mode="json")
    d["price_per_gb_irr"] = per_gb(item)
    return {"item": d, "band": (b or band()).model_dump(mode="json")}


@dataclass
class Expected:
    """Oracle verdict for one item or event (all money in rials excl. VAT)."""

    metric: str  # "price" | "usage" | "payment"
    amount_irr: int | None = None
    charged_mb: int | None = None
    rate: str | None = None
    debits: int | None = None
    debit_total_irr: int | None = None
    violations: list[str] = field(default_factory=list)
    note: str = ""


def expected(event_or_item: CatalogItem | Event, ruleset: RuleSet | None = None, *, item: CatalogItem | None = None,
             service_group: str | None = None, sale_irr: int | None = None, first_purchase: bool = False,
             first_purchase_discount_bp: int = 0, at: datetime | None = None, band_: TariffBand | None = None) -> Expected:
    """Public interface (docs/TEAM.md «رابط‌ها»): expected outcome for a catalog item or an event.

    - CatalogItem: approved price at `at` (default: now) + approved-rule violations of the item.
    - Event purchase/renewal: sale amount; needs `item`.
    - Event usage: MB to deduct; `service_group` is the regulator's group of event.service_id
      ("messenger" | "site" | None for non-domestic traffic).
    - Event payment_callback: one debit; needs `sale_irr` (amount of the sale this callback pays).
    Missing inputs give an Expected with None values and a note — never a guess.
    """
    if isinstance(event_or_item, CatalogItem):
        when = at or datetime.now(UTC)
        viol = violations(ruleset, item_context(event_or_item, band_)) if ruleset else []
        return Expected("price", amount_irr=price(event_or_item, when), violations=viol)
    ev = event_or_item
    if ev.kind in ("purchase", "renewal"):
        if item is None:
            return Expected("price", note="catalog item unknown")
        amt = sale_amount(item, ev.occurred_at, kind=ev.kind, first_purchase=first_purchase,
                          first_purchase_discount_bp=first_purchase_discount_bp)
        return Expected("price", amount_irr=amt)
    if ev.kind == "usage":
        if ev.volume_mb is None:
            return Expected("usage", note="volume missing")
        mb, rate = usage(ev.volume_mb, service_group, ev.occurred_at)
        return Expected("usage", charged_mb=mb, rate=rate)
    if ev.kind == "payment_callback":
        if sale_irr is None:
            return Expected("payment", note="sale not known")
        n, total = debits(sale_irr)
        return Expected("payment", debits=n, debit_total_irr=total)
    return Expected(ev.kind, note="no expectation for this event kind")
