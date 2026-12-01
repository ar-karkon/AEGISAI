"""Inputs of a rehearsal: the campaign catalog, pre-change items and domestic services.

These are TEST INPUTS (what the operator is about to launch), not expectations. Expectations come
from sim/oracle.py; behaviour from sim/sut/.

- Public 1405 catalog: data/public/catalog_public_1405-08.csv, rials excl. VAT
  (price_toman_excl_vat x 10), MB = GB x 1024.
- Campaign SKU DATA-48G-180D: the 48 GB / 6-month bundle of the Irancell 1397 incident
  (INC-PUB-01, data/public/incidents_public.csv: «بسته ۴۸ گیگ شش‌ماهه با ۱۱۵٬۰۰۰ ریال به‌جای ۱٬۱۵۰٬۰۰۰ ریال»;
  گجت‌نیوز ۳ مهر ۱۳۹۷، باشگاه خبرنگاران جوان). Not in today's public catalog; added here with its documented
  approved price of 1,150,000 rials.
- Pre-change items: Irancell bundles at their price before 1405-08-01
  (data/public/irancell_tariff_change_1405-08-01.csv) — inputs for «tariff change applied in every channel».
- Domestic services: synthetic, no public names (same ids as sim/generate.py, WS4). DS-MSG-NEW is
  launched together with the campaign.
- FIRST_PURCHASE_DISCOUNT_BP: campaign parameter used as test input (no public number exists;
  the generator's assumed range is 30% or 50%).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

from app.schemas import CatalogItem, Channel

PUBLIC = Path(__file__).resolve().parents[3] / "data" / "public"
LAUNCH_AT = datetime(2026, 12, 10, 8, 30, tzinfo=UTC)  # 1405-09-19 12:00 Tehran, the rehearsed go-live moment
CHANNELS = [c.value for c in Channel]
FIRST_PURCHASE_DISCOUNT_BP = 3000

INCIDENT_SKU = CatalogItem(sku="DATA-48G-180D", operator="ایرانسل", name_fa="بسته ۴۸ گیگ شش‌ماهه", data_mb=48 * 1024,
                           days=180, price_irr=1_150_000, kind="standard")
INCIDENT_SKU_SOURCE = "INC-PUB-01 (data/public/incidents_public.csv): Irancell 1397-07, 1,150,000 rials"


@dataclass(frozen=True)
class Service:
    service_id: str
    name_fa: str
    group: str  # "messenger" | "site"
    launched_at: datetime


DOMESTIC_SERVICES = [
    Service("DS-MSG-A", "پیام‌رسان داخلی الف", "messenger", datetime(2026, 10, 22, 20, 30, tzinfo=UTC)),
    Service("DS-MSG-B", "پیام‌رسان داخلی ب", "messenger", datetime(2026, 10, 22, 20, 30, tzinfo=UTC)),
    Service("DS-WEB-A", "وب‌سایت داخلی الف", "site", datetime(2026, 10, 22, 20, 30, tzinfo=UTC)),
    Service("DS-WEB-B", "وب‌سایت داخلی ب", "site", datetime(2026, 10, 22, 20, 30, tzinfo=UTC)),
    Service("DS-MSG-NEW", "پیام‌رسان داخلی جدید", "messenger", LAUNCH_AT),
]


def _rows(name: str) -> list[dict[str, str]]:
    with open(PUBLIC / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@cache
def campaign_catalog() -> tuple[CatalogItem, ...]:
    """Public 1405 catalog + the campaign SKU."""
    items = []
    for n, r in enumerate(_rows("catalog_public_1405-08.csv"), 1):
        gb = r["data_gb"].strip()
        items.append(CatalogItem(sku=f"PUB-{n:03d}", operator=r["operator"], name_fa=f"{r['package']} {r['days']} روزه",
                                 data_mb=round(float(gb) * 1024) if gb else None, days=int(r["days"]),
                                 price_irr=int(r["price_toman_excl_vat"]) * 10, kind=r["kind"]))
    items.append(INCIDENT_SKU)
    return tuple(items)


@cache
def pre_change_items() -> tuple[CatalogItem, ...]:
    out = []
    for r in _rows("irancell_tariff_change_1405-08-01.csv"):
        before = r["price_rial_before_1405_08_01"].strip()
        if not before:
            continue
        mb = round(float(r["data_gb"]) * 1024)
        out.append(CatalogItem(sku=f"IRC-PRE-{r['days']}D-{mb}MB", operator=r["operator"], name_fa=f"{r['data_gb']} گیگ {r['days']} روزه",
                               data_mb=mb, days=int(r["days"]), price_irr=int(before), kind="standard", version=1))
    return tuple(out)


def services_payload() -> list[dict]:
    return [{"service_id": s.service_id, "group": s.group, "launched_at": s.launched_at.isoformat()} for s in DOMESTIC_SERVICES]
