"""Layer-2 synthetic data generator (WS4) — `make seed`.

Deterministic: the same --seed always gives byte-identical files.

    python -m sim.generate --seed 42            # demo set: normal + F1..F5, seed 42 -> data/generated/demo/
    python -m sim.generate --bench              # seeds 42..46 x (normal + F1..F5), opaque dirs -> data/generated/bench/

Each scenario directory holds what a monitoring system could legitimately see:
    catalog.jsonl            CatalogItem at window start (prices in rial, excl. VAT)
    catalog_changes.jsonl    {"effective_at", "change", "item": CatalogItem} published during the window
    campaigns.json           campaign config (dates, discounts, SKUs)
    domestic_services.jsonl  DomesticService: rate_ratio = regulatory eligibility, registered_at = operator registry state
    tariff_bands.jsonl       TariffBand (assumed band, see data/DATA_CARD.md)
    events.jsonl             Event, in ingestion order, including re-sent duplicates
    tickets.jsonl            Ticket (only when every template category exists in sim/tickets/)
    manifest.json            seed, window, counts, sha256 — never the fault family

`ground_truth.jsonl` (and ticket labels) are written NEXT TO the scenario dirs, never inside them,
and are read only by bench/. Detection code must never open them.

Billing here is a STUB of the simulated sales system so the generator can run before WS1's
`sim/sut/` lands. It imports nothing from `sim/oracle.py` or `sim/sut/`. When the SUT is ready the
`Billing` class is the only part to swap.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import random
import sys
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "data" / "public"
DEFAULT_OUT = ROOT / "data" / "generated"
GENERATOR_VERSION = "0.1.0"

try:
    from app import schemas
except ImportError:  # `make seed` runs from the repo root; the contracts live in api/
    sys.path.insert(0, str(ROOT / "api"))
    from app import schemas

from sim.tickets import CATEGORIES, fa_amount, fa_digits, fill, load_templates, missing_categories

TEHRAN = timezone(timedelta(hours=3, minutes=30), "Asia/Tehran")  # Iran has had no DST since 1402 (2022)

FAMILIES = ("F1", "F2", "F3", "F4", "F5")
SCENARIOS = ("normal",) + FAMILIES
BENCH_SEEDS = (42, 43, 44, 45, 46)

# ------------------------------------------------------------------ behaviour parameters
# Every number below is an ASSUMPTION of the simulation (no public statistic exists for it),
# documented in data/DATA_CARD.md "لایه ۲". Prices are never set here; they come from data/public/.
P: dict = {
    "window_start_local": datetime(2026, 11, 1, tzinfo=TEHRAN),  # = 1405-08-10
    "days": 30,
    "subscribers": 2200,
    "initial_active_share": 0.75,  # share of subscribers holding a bundle bought before the window
    "sessions_per_day": 0.95,  # mean usage records per subscriber per day (lognormal activity multiplier)
    "activity_sigma": 0.5,
    "consumption_factor": (0.6, 1.4),  # bundle volume consumed per day relative to data_mb/days
    "p_renew_on_expiry": 0.55,
    "p_switch_on_expiry": 0.25,  # buy another package later; the rest churn
    "p_renew_when_depleted": 0.6,
    "p_switch_when_depleted": 0.15,
    "p_refund": 0.003,
    "p_resend_duplicate": 0.002,  # same event re-sent by the feed (tests ingestion dedup)
    "p_late_ingest": 0.01,  # arrives 1-3 h late
    "channel_mix": {"app": 0.55, "ussd": 0.25, "web": 0.12, "dealer": 0.08},
    "channel_stickiness": 0.8,
    "campaign_item_weight": 2.5,
    "launch_weight_boost": 8.0,  # a newly launched SKU is promoted for its first days
    "launch_boost_days": 3,
    # usage service mix: general traffic, domestic messengers (1/3), domestic sites (1/2)
    "service_mix": {"general": 0.55, "messenger": 0.30, "site": 0.15},
    "new_service_share": 0.45,  # share of messenger traffic that moves to the new service after launch
    "new_service_ramp_h": 48,
    # Tehran local hour weights (traffic), 0..23
    "hour_weight": [0.6, 0.35, 0.2, 0.15, 0.12, 0.15, 0.3, 0.55, 0.8, 0.95, 1.0, 1.0,
                    1.0, 0.95, 0.9, 0.9, 0.95, 1.0, 1.1, 1.25, 1.35, 1.4, 1.3, 0.95],
    "ticket_hour_weight": [0.05, 0.02, 0.0, 0.0, 0.0, 0.0, 0.05, 0.3, 0.8, 1.0, 1.0, 1.0,
                           0.9, 0.9, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.9, 0.7, 0.4, 0.15],
    "holiday_usage_factor": 1.05,
    "holiday_purchase_factor": 0.8,
    "holiday_ticket_factor": 0.6,
    # Official holidays in the window besides Fridays, as Jalali (month, day). Left EMPTY on purpose:
    # to be filled by the WS4 owner from the official 1405 calendar (do not guess religious dates).
    "official_holidays_1405": [],
    "tickets_per_day": 100,
    "ticket_mix": {"coverage": 0.25, "speed": 0.22, "activation": 0.14, "billing_general": 0.2, "other": 0.13,
                   "price_too_low": 0.005, "domestic_traffic_charged": 0.015, "renewal_price": 0.01,
                   "double_charge": 0.02, "channel_price_mismatch": 0.01},
    # per affected subscriber, probability of writing a ticket, and its category
    "complain": {"F1": ("price_too_low", 0.01), "F2": ("domestic_traffic_charged", 0.12), "F3": ("renewal_price", 0.02),
                 "F4": ("double_charge", 0.3), "F5": ("channel_price_mismatch", 0.03)},
    "complain_delay_mean_h": 2.0,
    # campaign config
    "campaign_sizes": [17, 17, 16, 16, 16, 16],  # + 101 public items + 1 launched in-window = 200
    "campaign_discount_bp": [1000, 1500, 2000, 2500, 3000],
    "first_purchase_discount_bp": [3000, 5000],
    "first_purchase_campaigns": 2,
    # fault parameters
    "fault_day_range": (9, 24),  # leaves >= 7 days of baseline before every fault
    "fault_hour_range": (10, 20),
    "f4_duplicate_rate": 0.08,
    "f5_price_increase_bp": 2000,  # within the public 40% cap (data/public/tariff_rules_public.csv TR-03)
    "f5_channels": ["ussd", "web"],
    # assumed price band per GB, derived from the public catalog (no published number exists, TR-06)
    "band_floor_factor": 0.5,
    "band_ceiling_factor": 1.5,
}

OPERATOR_CODE = {"همراه اول": "MCI", "ایرانسل": "MTN", "رایتل": "RTL"}
SIM_OPERATOR = "همراه اول"
CHANNEL_FA = {"app": "اپلیکیشن", "ussd": "کد دستوری", "web": "سایت", "dealer": "نمایندگی"}
MONTHS_FA = ["فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور", "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند"]

CAUSE = {
    "F1": ("price_missing_zero", "قیمت بسته جدید با یک صفر کمتر در کاتالوگ ثبت شده است", "rehearsal"),
    "F2": ("domestic_service_unregistered", "سرویس داخلی جدید در فهرست تعرفه ترجیحی ثبت نشده و با تعرفه عادی کسر می‌شود", "monitor"),
    "F3": ("first_purchase_discount_on_renewal", "تخفیف خرید اول در تمدید زودهنگام دوباره اعمال می‌شود", "monitor"),
    "F4": ("duplicate_payment_callback", "callback پرداخت تکراری دو بار مبلغ را کسر می‌کند", "rehearsal"),
    "F5": ("tariff_change_missing_in_channel", "تغییر تعرفه در یک کانال فروش اعمال نشده است", "monitor"),
}


# ------------------------------------------------------------------ calendar

_FARVARDIN_1_1405 = date(2026, 3, 21)  # Nowruz 1405 (equinox 20 Mar 2026 after Tehran noon)


def jalali_1405(d: date) -> tuple[int, int, int]:
    """Gregorian -> Jalali, valid for the year 1405 only (all this generator needs)."""
    n = (d - _FARVARDIN_1_1405).days
    if not 0 <= n < 365:
        raise ValueError(f"{d} is outside 1405")
    for month, length in enumerate([31] * 6 + [30] * 5 + [29], start=1):
        if n < length:
            return 1405, month, n + 1
        n -= length
    raise AssertionError


def is_holiday(local: datetime) -> bool:
    if local.weekday() == 4:  # Friday
        return True
    _, m, d = jalali_1405(local.date())
    return (m, d) in {tuple(x) for x in P["official_holidays_1405"]}


def date_fa(local: datetime) -> str:
    _, m, d = jalali_1405(local.date())
    return f"{fa_digits(d)} {MONTHS_FA[m - 1]}"


# ------------------------------------------------------------------ world (catalog, campaigns, services)

@dataclass
class Item:
    sku: str
    operator: str
    name_fa: str
    data_mb: int | None
    days: int
    price_irr: int
    kind: str
    campaign_id: str | None = None
    source: str = ""  # provenance: public row or derivation

    def to_schema(self, price_irr: int | None = None, version: int = 1) -> dict:
        return schemas.CatalogItem(sku=self.sku, operator=self.operator, name_fa=self.name_fa, data_mb=self.data_mb,
                                   days=self.days, price_irr=self.price_irr if price_irr is None else price_irr,
                                   kind=self.kind, version=version).model_dump(mode="json")


@dataclass
class Campaign:
    campaign_id: str
    name_fa: str
    starts_at: datetime
    discount_bp: int
    first_purchase_discount_bp: int
    skus: list[str] = field(default_factory=list)


@dataclass
class World:
    seed: int
    start: datetime  # UTC
    end: datetime
    items: dict[str, Item]
    base_skus: list[str]  # purchasable non-campaign items (simulated operator, standard)
    campaigns: dict[str, Campaign]
    services: dict[str, dict]  # service_id -> {name_fa, rate_ratio, group, registered_at}
    fault_at: dict[str, datetime]  # trigger time of each family's change (happens in EVERY scenario)
    f1_sku: str
    f3_campaigns: list[str]
    f5_campaign: str
    f5_channel: str
    band: dict
    f2_service: str = "DS-MSG-NEW"  # the domestic service the F2 fault drops from the operator registry


def _read_csv(name: str) -> list[dict]:
    with open(PUBLIC / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def build_world(seed: int) -> World:
    rng = random.Random(f"{seed}:world")
    start = P["window_start_local"].astimezone(UTC)
    end = start + timedelta(days=P["days"])

    items: dict[str, Item] = {}
    counters: dict[str, int] = {}
    for row in _read_csv("catalog_public_1405-08.csv"):
        code = OPERATOR_CODE[row["operator"]]
        counters[code] = counters.get(code, 0) + 1
        sku = f"PUB-{code}-{counters[code]:03d}"
        gb = row["data_gb"].strip()
        items[sku] = Item(sku=sku, operator=row["operator"], name_fa=f"{row['package']} {fa_digits(row['days'])} روزه",
                          data_mb=round(float(gb) * 1024) if gb else None, days=int(row["days"]),
                          price_irr=int(row["price_toman_excl_vat"]) * 10, kind=row["kind"],
                          source=f"data/public/catalog_public_1405-08.csv row {row['operator']} {row['package']} {row['days']}d")
    base_skus = [s for s, it in items.items() if it.operator == SIM_OPERATOR and it.kind == "standard"]

    # assumed price band per GB (TR-06: band exists, numbers not public)
    per_gb = [it.price_irr * 1024 // it.data_mb for it in items.values() if it.kind == "standard" and it.data_mb]
    band = schemas.TariffBand(band_id="BAND-DATA", floor_per_gb_irr=int(min(per_gb) * P["band_floor_factor"]),
                              ceiling_per_gb_irr=int(max(per_gb) * P["band_ceiling_factor"]), assumed=True).model_dump(mode="json")

    # six campaigns; ids follow the circular naming used in contracts/fixtures
    start_days = [-20, -5] + sorted(rng.sample(range(2, 20), 4))
    fp_idx = set(rng.sample(range(6), P["first_purchase_campaigns"]))
    campaigns: dict[str, Campaign] = {}
    for k in range(6):
        cid = f"CIRC-1405-{k + 1:02d}"
        c = Campaign(campaign_id=cid, name_fa=f"کمپین {fa_digits(f'{k + 1:02d}')}",
                     starts_at=(P["window_start_local"] + timedelta(days=start_days[k], hours=rng.choice([6, 7, 8]))).astimezone(UTC),
                     discount_bp=rng.choice(P["campaign_discount_bp"]),
                     first_purchase_discount_bp=rng.choice(P["first_purchase_discount_bp"]) if k in fp_idx else 0)
        for base in sorted(rng.sample(base_skus, P["campaign_sizes"][k])):
            b = items[base]
            sku = f"{cid}-{base[4:]}"
            items[sku] = Item(sku=sku, operator=SIM_OPERATOR, name_fa=b.name_fa, data_mb=b.data_mb, days=b.days,
                              price_irr=b.price_irr * (10000 - c.discount_bp) // 10000, kind="standard", campaign_id=cid,
                              source=f"{base} with campaign discount {c.discount_bp} bp")
            c.skus.append(sku)
        campaigns[cid] = c

    # trigger times: each family's change happens in every scenario; only the fault scenario gets it wrong
    srng = random.Random(f"{seed}:schedule")
    fault_at = {}
    for fam in FAMILIES:
        d = srng.randint(*P["fault_day_range"])
        h = srng.randint(*P["fault_hour_range"])
        local = P["window_start_local"] + timedelta(days=d, hours=h, minutes=srng.choice([0, 15, 30, 45]))
        fault_at[fam] = local.astimezone(UTC)

    def active_at(t: datetime) -> list[str]:
        return [cid for cid, c in campaigns.items() if c.starts_at <= t]

    # F1: a new big bundle is launched in an active campaign (in F1 its price misses a zero)
    f1_camp = srng.choice(active_at(fault_at["F1"]))
    big = max(base_skus, key=lambda s: items[s].data_mb or 0)
    c = campaigns[f1_camp]
    f1_sku = f"{f1_camp}-{big[4:]}-NEW"
    items[f1_sku] = Item(sku=f1_sku, operator=SIM_OPERATOR, name_fa=items[big].name_fa, data_mb=items[big].data_mb,
                         days=items[big].days, price_irr=items[big].price_irr * (10000 - c.discount_bp) // 10000,
                         kind="standard", campaign_id=f1_camp, source=f"{big} with campaign discount {c.discount_bp} bp; launched in window")
    f3_campaigns = [cid for cid, c in campaigns.items() if c.first_purchase_discount_bp]
    f5_campaign = srng.choice(active_at(fault_at["F5"]))
    f5_channel = srng.choice(P["f5_channels"])

    reg = datetime(2026, 10, 23, tzinfo=TEHRAN).astimezone(UTC)  # 1405-08-01, TR-01/TR-02 effective date
    services = {
        "DS-MSG-A": {"name_fa": "پیام‌رسان داخلی الف", "rate_ratio": "1/3", "group": "messenger", "registered_at": reg},
        "DS-MSG-B": {"name_fa": "پیام‌رسان داخلی ب", "rate_ratio": "1/3", "group": "messenger", "registered_at": reg},
        "DS-WEB-A": {"name_fa": "وب‌سایت داخلی الف", "rate_ratio": "1/2", "group": "site", "registered_at": reg},
        "DS-WEB-B": {"name_fa": "وب‌سایت داخلی ب", "rate_ratio": "1/2", "group": "site", "registered_at": reg},
        "DS-MSG-NEW": {"name_fa": "پیام‌رسان داخلی جدید", "rate_ratio": "1/3", "group": "new", "registered_at": fault_at["F2"]},
    }
    return World(seed=seed, start=start, end=end, items=items, base_skus=base_skus, campaigns=campaigns, services=services,
                 fault_at=fault_at, f1_sku=f1_sku, f3_campaigns=f3_campaigns, f5_campaign=f5_campaign, f5_channel=f5_channel, band=band)


# ------------------------------------------------------------------ billing stub (simulated sales system)

class Billing:
    """Stub of the simulated sales/billing system. fault=None is correct behaviour.

    Price changes published at F5 time raise the F5 campaign's prices; F2 time launches a new
    domestic service; F1 time launches a new SKU. With a fault, exactly one of these goes wrong.
    """

    def __init__(self, world: World, fault: str | None):
        self.w = world
        self.fault = fault

    def list_price(self, sku: str, at: datetime, channel: str | None) -> int:
        it = self.w.items[sku]
        price = it.price_irr
        if self.fault == "F1" and sku == self.w.f1_sku:
            price //= 10
        missed = self.fault == "F5" and channel == self.w.f5_channel  # the channel that never got the new tariff
        if it.campaign_id == self.w.f5_campaign and at >= self.w.fault_at["F5"] and not missed:
            price = price * (10000 + P["f5_price_increase_bp"]) // 10000
        return price

    def price(self, sku: str, at: datetime, channel: str, *, first_purchase: bool, early_renewal: bool) -> int:
        price = self.list_price(sku, at, channel)
        camp = self.w.items[sku].campaign_id
        fp = self.w.campaigns[camp].first_purchase_discount_bp if camp else 0
        f3 = self.fault == "F3" and early_renewal and at >= self.w.fault_at["F3"]
        if fp and (first_purchase or f3):
            price = price * (10000 - fp) // 10000
        return price

    def registered_at(self, service_id: str) -> datetime | None:
        """Operator registry state at the end of the window (what an investigator can look up)."""
        if self.fault == "F2" and service_id == self.w.f2_service:
            return None
        return self.w.services[service_id]["registered_at"]

    def charged_mb(self, volume_mb: int, service_id: str | None, at: datetime) -> int:
        if service_id is None:
            return volume_mb
        dropped = self.fault == "F2" and service_id == self.w.f2_service and at >= self.w.fault_at["F2"]
        if dropped or self.w.services[service_id]["registered_at"] > at:
            return volume_mb
        num, den = (int(x) for x in self.w.services[service_id]["rate_ratio"].split("/"))
        return -(-volume_mb * num // den)  # ceil

    def duplicate_callback(self, at: datetime, draw: float) -> bool:
        return self.fault == "F4" and at >= self.w.fault_at["F4"] and draw < P["f4_duplicate_rate"]


# ------------------------------------------------------------------ behaviour simulation

def _weighted(rng: random.Random, weights: dict[str, float]) -> str:
    keys = list(weights)
    return rng.choices(keys, weights=[weights[k] for k in keys])[0]


def _poisson(rng: random.Random, lam: float) -> int:
    limit, k, p = math.exp(-lam), 0, 1.0
    while True:
        p *= rng.random()
        if p <= limit:
            return k
        k += 1


def _day_factor(local: datetime, kind: str) -> float:
    return P[f"holiday_{kind}_factor"] if is_holiday(local) else 1.0


_HW = P["hour_weight"]
_HW_MEAN = sum(_HW) / 24
_LAMBDA_PEAK = max(_HW) / _HW_MEAN * max(1.0, P["holiday_usage_factor"])


def next_session(rng: random.Random, t: datetime, rate_per_day: float) -> datetime:
    """Next usage time after t: non-homogeneous Poisson process by thinning (Tehran diurnal shape)."""
    lam_max = rate_per_day / 24 * _LAMBDA_PEAK  # per hour
    while True:
        t = t + timedelta(hours=rng.expovariate(lam_max))
        local = t.astimezone(TEHRAN)
        lam = rate_per_day / 24 * _HW[local.hour] / _HW_MEAN * _day_factor(local, "usage")
        if rng.random() * lam_max <= lam:
            return t


def daytime(rng: random.Random, day_start_local: datetime, weights: list[float]) -> datetime:
    hour = rng.choices(range(24), weights=weights)[0]
    return (day_start_local + timedelta(hours=hour, seconds=rng.randrange(3600))).astimezone(UTC)


@dataclass
class Bundle:
    sku: str
    expires_at: datetime
    remaining_mb: int


class Sim:
    """Generates one scenario. `truth` is the correct billing, used only for ground truth."""

    def __init__(self, world: World, fault: str | None):
        self.w = world
        self.fault = fault
        self.bill = Billing(world, fault)
        self.truth = Billing(world, None)
        self.events: list[dict] = []
        self.affected: list[dict] = []  # internal; feeds ground truth and fault tickets

    # --- helpers
    def _emit(self, ev: dict, truth_irr: int | None = None, truth_mb: int | None = None, dup: bool = False) -> None:
        self.events.append(ev)
        delta_irr = 0
        if dup:
            delta_irr = ev["charged_irr"]
        elif truth_irr is not None:
            delta_irr = ev["charged_irr"] - truth_irr
        elif truth_mb is not None and ev["charged_mb"] != truth_mb:
            it = self.w.items[ev["sku"]]  # data valued at the bundle's approved price at that moment
            delta_irr = (ev["charged_mb"] - truth_mb) * self.truth.list_price(it.sku, ev["occurred_at"], None) // it.data_mb
        if delta_irr or (truth_mb is not None and ev["charged_mb"] != truth_mb):
            self.affected.append({"ev": ev, "delta_irr": delta_irr})

    def _candidates(self, t: datetime) -> tuple[list[str], list[float]]:
        skus, weights = [], []
        for s in self.w.base_skus:
            skus.append(s)
            weights.append(1 / math.sqrt(self.w.items[s].data_mb / 1024))
        for c in self.w.campaigns.values():
            if c.starts_at <= t:
                for s in c.skus:
                    skus.append(s)
                    weights.append(P["campaign_item_weight"] / math.sqrt(self.w.items[s].data_mb / 1024))
        launch, new = self.w.fault_at["F1"], self.w.f1_sku
        if t >= launch:
            boost = P["launch_weight_boost"] if t < launch + timedelta(days=P["launch_boost_days"]) else 1.0
            skus.append(new)
            weights.append(boost * P["campaign_item_weight"] / math.sqrt(self.w.items[new].data_mb / 1024))
        return skus, weights

    def _ingest(self, rng: random.Random, occurred: datetime, channel: str | None, kind: str) -> datetime:
        if rng.random() < P["p_late_ingest"]:
            return occurred + timedelta(seconds=rng.randint(3600, 3 * 3600))
        if channel == "dealer":  # dealer systems upload in 15-minute batches
            nxt = occurred.replace(minute=occurred.minute - occurred.minute % 15, second=0, microsecond=0) + timedelta(minutes=15)
            return nxt + timedelta(seconds=rng.randint(5, 120))
        mean = 300 if kind == "usage" else 20  # network CDR vs sales system
        return occurred + timedelta(seconds=max(1, int(rng.expovariate(1 / mean))))

    # --- one subscriber
    def subscriber(self, i: int) -> None:
        w, seed = self.w, self.w.seed
        rng = random.Random(f"{seed}:sub:{i}")
        aux = random.Random(f"{seed}:aux:{i}")  # ingestion delays, duplicates, refunds: never shifts behaviour
        sub = f"SUB-{i:06d}"
        rate = P["sessions_per_day"] * rng.lognormvariate(-P["activity_sigma"] ** 2 / 2, P["activity_sigma"])
        pref = _weighted(rng, P["channel_mix"])
        used_fp: set[str] = set()
        pay_n = 0

        def channel() -> str:
            return pref if rng.random() < P["channel_stickiness"] else _weighted(rng, P["channel_mix"])

        def transact(kind: str, t: datetime, sku: str, early: bool = False) -> Bundle:
            nonlocal pay_n
            it = w.items[sku]
            ch = channel()
            camp = it.campaign_id
            first = kind == "purchase" and camp is not None and camp not in used_fp
            if camp:
                used_fp.add(camp)
            price = self.bill.price(sku, t, ch, first_purchase=first, early_renewal=early)
            truth = self.truth.price(sku, t, ch, first_purchase=first, early_renewal=early)
            pay_n += 1
            pay = f"PAY-{i:06d}-{pay_n:03d}"
            ev = {"kind": kind, "subscriber_id": sub, "sku": sku, "channel": ch, "charged_irr": price,
                  "occurred_at": t, "ingested_at": self._ingest(aux, t, ch, kind), "payment_id": pay}
            self._emit(ev, truth_irr=truth)
            tc = t + timedelta(seconds=aux.randint(2, 40))
            cb = {"kind": "payment_callback", "subscriber_id": sub, "sku": sku, "channel": ch, "charged_irr": price,
                  "occurred_at": tc, "ingested_at": self._ingest(aux, tc, ch, "payment_callback"), "payment_id": pay}
            self._emit(cb, truth_irr=price)  # a wrong price is counted once, on the sale; the callback just settles it
            if self.bill.duplicate_callback(t, aux.random()):
                td = tc + timedelta(seconds=aux.randint(1, 90))
                self._emit({**cb, "occurred_at": td, "ingested_at": self._ingest(aux, td, ch, "payment_callback")}, dup=True)
            if aux.random() < P["p_refund"]:
                tr = t + timedelta(hours=aux.uniform(1, 24))
                if tr < w.end:
                    self._emit({"kind": "refund", "subscriber_id": sub, "sku": sku, "channel": ch, "charged_irr": -price,
                                "occurred_at": tr, "ingested_at": self._ingest(aux, tr, ch, "refund"), "payment_id": pay},
                               truth_irr=-truth)
            return Bundle(sku, t + timedelta(days=it.days), it.data_mb)

        def pick(t: datetime) -> str:
            skus, weights = self._candidates(t)
            return rng.choices(skus, weights=weights)[0]

        # initial state
        if rng.random() < P["initial_active_share"]:
            sku = pick(w.start)
            it = w.items[sku]
            if it.campaign_id:
                used_fp.add(it.campaign_id)
            bundle = Bundle(sku, w.start + timedelta(days=rng.uniform(0.05, 1) * it.days), int(it.data_mb * rng.uniform(0.2, 1)))
            t = w.start
        else:
            local_day = P["window_start_local"] + timedelta(days=rng.randrange(P["days"]))
            t = daytime(rng, local_day, _HW)
            bundle = transact("purchase", t, pick(t))

        while t < w.end:
            nxt = next_session(rng, t, rate)
            if nxt >= bundle.expires_at:  # bundle runs out of time first
                t = bundle.expires_at
                if t >= w.end:
                    return
                r = rng.random()
                if r < P["p_renew_on_expiry"]:
                    t += timedelta(minutes=rng.uniform(1, 180))
                    if t >= w.end:
                        return
                    bundle = transact("renewal", t, bundle.sku)
                elif r < P["p_renew_on_expiry"] + P["p_switch_on_expiry"]:
                    t += timedelta(hours=rng.uniform(0.5, 72))
                    if t >= w.end:
                        return
                    bundle = transact("purchase", t, pick(t))
                else:
                    return  # churn
                continue
            t = nxt
            if t >= w.end:
                return
            it = w.items[bundle.sku]
            per_day = it.data_mb / it.days * rng.uniform(*P["consumption_factor"])
            vol = max(1, int(per_day / rate * rng.lognormvariate(-0.245, 0.7)))
            service = self._service(rng, t)
            charged = self.bill.charged_mb(vol, service, t)
            truth_mb = self.truth.charged_mb(vol, service, t)
            ev = {"kind": "usage", "subscriber_id": sub, "sku": bundle.sku, "service_id": service, "volume_mb": vol,
                  "charged_mb": charged, "charged_irr": 0, "occurred_at": t, "ingested_at": self._ingest(aux, t, None, "usage")}
            self._emit(ev, truth_mb=truth_mb)
            bundle.remaining_mb -= charged
            if bundle.remaining_mb <= 0:
                r = rng.random()
                if r < P["p_renew_when_depleted"]:
                    t += timedelta(minutes=rng.uniform(10, 180))
                    if t >= w.end:
                        return
                    bundle = transact("renewal", t, bundle.sku, early=t < bundle.expires_at)
                elif r < P["p_renew_when_depleted"] + P["p_switch_when_depleted"]:
                    t += timedelta(minutes=rng.uniform(10, 600))
                    if t >= w.end:
                        return
                    bundle = transact("purchase", t, pick(t))
                else:
                    t = bundle.expires_at - timedelta(microseconds=1)  # idle until it expires

    def _service(self, rng: random.Random, t: datetime) -> str | None:
        group = _weighted(rng, P["service_mix"])
        if group == "general":
            return None
        if group == "site":
            return rng.choice(["DS-WEB-A", "DS-WEB-B"])
        launch = self.w.fault_at["F2"]
        if t >= launch:
            ramp = min(1.0, (t - launch).total_seconds() / 3600 / P["new_service_ramp_h"])
            if rng.random() < P["new_service_share"] * ramp:
                return "DS-MSG-NEW"
        return "DS-MSG-A" if rng.random() < 0.6 else "DS-MSG-B"

    def run(self) -> None:
        for i in range(1, P["subscribers"] + 1):
            self.subscriber(i)


# ------------------------------------------------------------------ tickets

def make_tickets(world: World, sim: Sim, templates: dict[str, list[str]]) -> tuple[list[dict], list[dict]]:
    """Background tickets + tickets from affected subscribers. Returns (tickets, labels)."""
    rng = random.Random(f"{world.seed}:tickets")
    frng = random.Random(f"{world.seed}:fault-tickets")
    raw: list[tuple[datetime, str, str | None, dict, bool]] = []

    def values(r: random.Random, sku: str, at: datetime, channel: str | None, service: str | None, amount: int | None) -> dict:
        it = world.items[sku]
        local = at.astimezone(TEHRAN)
        return {"package": it.name_fa, "amount_toman": fa_amount((amount if amount is not None else it.price_irr) // 10),
                "volume_gb": fa_digits(round(it.data_mb / 1024, 1)).replace(".", "٫").removesuffix("٫۰"),
                "days": fa_digits(it.days), "date_fa": date_fa(local), "time_fa": fa_digits(local.strftime("%H:%M")),
                "service": world.services[service or r.choice(sorted(world.services))]["name_fa"],
                "channel_fa": CHANNEL_FA[channel or _weighted(r, P["channel_mix"])]}

    for d in range(P["days"]):
        day_local = P["window_start_local"] + timedelta(days=d)
        for _ in range(_poisson(rng, P["tickets_per_day"] * _day_factor(day_local, "ticket"))):
            at = daytime(rng, day_local, P["ticket_hour_weight"])
            cat = _weighted(rng, P["ticket_mix"])
            active = [c for c in world.campaigns.values() if c.starts_at <= at]
            camp = rng.choice(active) if active and rng.random() < 0.8 else None
            sku = rng.choice(camp.skus) if camp else rng.choice(world.base_skus)
            raw.append((at, cat, camp.campaign_id if camp else None, values(rng, sku, at, None, None, None), False))

    if sim.fault:
        cat, p = P["complain"][sim.fault]
        first: dict[str, dict] = {}
        for a in sim.affected:
            first.setdefault(a["ev"]["subscriber_id"], a["ev"])
        for sub in sorted(first):
            ev = first[sub]
            if frng.random() >= p:
                continue
            at = ev["occurred_at"] + timedelta(minutes=10) + timedelta(hours=frng.expovariate(1 / P["complain_delay_mean_h"]))
            if at >= world.end:
                continue
            amount = ev["charged_irr"] if ev["kind"] != "usage" else None
            raw.append((at, cat, world.items[ev["sku"]].campaign_id,
                        values(frng, ev["sku"], ev["occurred_at"], ev.get("channel"), ev.get("service_id"), amount), True))

    raw.sort(key=lambda x: (x[0], x[1], x[2] or ""))
    tickets, labels = [], []
    for n, (at, cat, camp, vals, from_fault) in enumerate(raw, start=1):
        tid = f"TK-{n:05d}"
        text = fill(rng, templates, cat, vals)
        tickets.append(schemas.Ticket(ticket_id=tid, text_fa=text, campaign_id=camp, created_at=at.replace(microsecond=0)).model_dump(mode="json"))
        labels.append({"ticket_id": tid, "category": cat, "family": CATEGORIES[cat], "from_fault": from_fault})
    return tickets, labels


# ------------------------------------------------------------------ output

def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), default=_default)


def _default(o):
    if isinstance(o, datetime):
        return o.astimezone(UTC).isoformat().replace("+00:00", "Z")
    raise TypeError(type(o))


def _write_jsonl(path: Path, rows: list) -> str:
    data = "".join(_dumps(r) + "\n" for r in rows).encode("utf-8")
    path.write_bytes(data)
    return hashlib.sha256(data).hexdigest()


def finalize_events(sim: Sim) -> list[dict]:
    """Assign ids in occurrence order, add feed re-sends, validate, sort by ingestion."""
    evs = sorted(sim.events, key=lambda e: (e["occurred_at"], e["subscriber_id"], e["kind"], e.get("payment_id") or ""))
    rng = random.Random(f"{sim.w.seed}:resend")
    out = []
    for n, e in enumerate(evs, start=1):
        e["event_id"] = f"EV-{n:06d}"
        e["occurred_at"] = e["occurred_at"].replace(microsecond=0)
        e["ingested_at"] = max(e["ingested_at"].replace(microsecond=0), e["occurred_at"])
        rec = schemas.Event.model_validate(e).model_dump(mode="json")
        out.append((e["ingested_at"], rec))
        if rng.random() < P["p_resend_duplicate"]:
            later = e["ingested_at"] + timedelta(seconds=rng.randint(60, 600))
            out.append((later, {**rec, "ingested_at": _default(later)}))
    out.sort(key=lambda x: (x[0], x[1]["event_id"]))
    return [r for _, r in out]


def ground_truth(world: World, sim: Sim, scenario_id: str) -> dict:
    fam = sim.fault
    rec = {"scenario_id": scenario_id, "seed": world.seed, "family": fam, "generator_version": GENERATOR_VERSION}
    if fam is None:
        rec.update({"fault_start": None, "affected_events": 0, "impact_irr": 0})
        return rec
    key, cause_fa, where = CAUSE[fam]
    target = {"F1": {"sku": world.f1_sku}, "F2": {"service_id": world.f2_service}, "F3": {"campaign_ids": world.f3_campaigns},
              "F4": {"event_kind": "payment_callback"}, "F5": {"campaign_id": world.f5_campaign, "channel": world.f5_channel}}[fam]
    aff = sim.affected
    rec.update({
        "fault_start": world.fault_at[fam],
        "first_affected_at": min((a["ev"]["occurred_at"] for a in aff), default=None),
        "phase": "pre_launch" if where == "rehearsal" else "post_launch",
        "expected_where": where, "cause_key": key, "cause_fa": cause_fa, "target": target,
        "affected_events": len(aff), "affected_subscribers": len({a["ev"]["subscriber_id"] for a in aff}),
        "impact_irr": sum(abs(a["delta_irr"]) for a in aff),
        "impact_direction": "customer_overcharged" if sum(a["delta_irr"] for a in aff) > 0 else "revenue_loss",
    })
    return rec


OVERRIDABLE = {"f2_service", "f5_channel"}  # targets a person may choose in the fault panel


def apply_overrides(world: World, overrides: dict[str, str] | None) -> None:
    for key, value in (overrides or {}).items():
        if key not in OVERRIDABLE:
            raise ValueError(f"cannot override {key}; allowed: {sorted(OVERRIDABLE)}")
        if key == "f2_service" and value not in world.services:
            raise ValueError(f"unknown domestic service {value}; known: {sorted(world.services)}")
        if key == "f5_channel" and value not in CHANNEL_FA:
            raise ValueError(f"unknown channel {value}; known: {sorted(CHANNEL_FA)}")
        setattr(world, key, value)


def generate_scenario(seed: int, fault: str | None, out_dir: Path, templates: dict[str, list[str]],
                      overrides: dict[str, str] | None = None) -> tuple[dict, list[dict]]:
    """Write one scenario dir. Returns (ground truth record without scenario_id, ticket labels)."""
    world = build_world(seed)
    apply_overrides(world, overrides)
    sim = Sim(world, fault)
    sim.run()
    out_dir.mkdir(parents=True, exist_ok=True)
    bill = sim.bill

    catalog = [it.to_schema(price_irr=bill.list_price(s, world.start, None)) for s, it in sorted(world.items.items()) if s != world.f1_sku]
    f1 = world.items[world.f1_sku]
    changes = [{"effective_at": world.fault_at["F1"], "change": "launch", "item": f1.to_schema(price_irr=bill.list_price(f1.sku, world.end, None))}]
    for s in world.campaigns[world.f5_campaign].skus:  # the announced change is correct even when one channel misses it
        changes.append({"effective_at": world.fault_at["F5"], "change": "price",
                        "item": world.items[s].to_schema(price_irr=sim.truth.list_price(s, world.fault_at["F5"], None), version=2)})
    changes.sort(key=lambda c: (c["effective_at"], c["item"]["sku"]))
    services = [schemas.DomesticService(service_id=k, name_fa=v["name_fa"], rate_ratio=v["rate_ratio"],
                                        registered_at=bill.registered_at(k)).model_dump(mode="json") for k, v in world.services.items()]
    campaigns = [{"campaign_id": c.campaign_id, "name_fa": c.name_fa, "starts_at": c.starts_at, "ends_at": None,
                  "discount_bp": c.discount_bp, "first_purchase_discount_bp": c.first_purchase_discount_bp,
                  "skus": c.skus + ([world.f1_sku] if f1.campaign_id == c.campaign_id else [])} for c in world.campaigns.values()]

    hashes = {
        "catalog.jsonl": _write_jsonl(out_dir / "catalog.jsonl", catalog),
        "catalog_changes.jsonl": _write_jsonl(out_dir / "catalog_changes.jsonl", changes),
        "domestic_services.jsonl": _write_jsonl(out_dir / "domestic_services.jsonl", services),
        "tariff_bands.jsonl": _write_jsonl(out_dir / "tariff_bands.jsonl", [world.band]),
        "events.jsonl": _write_jsonl(out_dir / "events.jsonl", events := finalize_events(sim)),
    }
    (out_dir / "campaigns.json").write_text(json.dumps(campaigns, ensure_ascii=False, indent=1, default=_default) + "\n", encoding="utf-8")

    missing = missing_categories(templates)
    labels: list[dict] = []
    tickets_note = None
    if missing:
        tickets_note = f"skipped: missing ticket templates in sim/tickets/: {missing}"
        (out_dir / "tickets.jsonl").unlink(missing_ok=True)
    else:
        tickets, labels = make_tickets(world, sim, templates)
        hashes["tickets.jsonl"] = _write_jsonl(out_dir / "tickets.jsonl", tickets)

    counts = {k: sum(1 for e in events if e["kind"] == k) for k in ("purchase", "renewal", "usage", "refund", "payment_callback")}
    manifest = {"generator_version": GENERATOR_VERSION, "seed": seed, "subscribers": P["subscribers"], "window_start": world.start, "window_end": world.end,
                "events": len(events), "event_kinds": counts, "tickets": len(labels) if not missing else 0,
                "tickets_note": tickets_note, "catalog_items": len(catalog) + 1, "sha256": hashes}
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1, default=_default) + "\n", encoding="utf-8")
    return ground_truth(world, sim, ""), labels


def _write_truth(path: Path, truth: list[dict], labels: dict[str, list[dict]]) -> None:
    _write_jsonl(path / "ground_truth.jsonl", truth)
    if any(labels.values()):
        _write_jsonl(path / "ticket_labels.jsonl", [{"scenario_id": sid, **lab} for sid, ls in labels.items() for lab in ls])


def generate_demo(seed: int, out: Path, templates: dict[str, list[str]]) -> list[dict]:
    root = out / "demo"
    truth, labels = [], {}
    for sc in SCENARIOS:
        rec, labels[sc] = generate_scenario(seed, None if sc == "normal" else sc, root / sc, templates)
        rec["scenario_id"] = sc
        truth.append(rec)
    _write_truth(root, truth, labels)
    return truth


def generate_bench(out: Path, templates: dict[str, list[str]]) -> list[dict]:
    """Scenario dirs get opaque names so nothing but ground_truth.jsonl says which fault is where."""
    root = out / "bench"
    combos = [(s, sc) for s in BENCH_SEEDS for sc in SCENARIOS]
    random.Random("bench-order").shuffle(combos)
    truth, labels = [], {}
    for n, (seed, sc) in enumerate(combos, start=1):
        sid = f"S{n:02d}"
        rec, labels[sid] = generate_scenario(seed, None if sc == "normal" else sc, root / sid, templates)
        rec["scenario_id"] = sid
        truth.append(rec)
    _write_truth(root, truth, labels)
    return truth


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--bench", action="store_true", help="25 fault scenarios + 5 normal, seeds 42..46")
    ap.add_argument("--templates", type=Path, default=None, help="ticket template dir (default sim/tickets/)")
    ap.add_argument("--subscribers", type=int, default=None,
                    help=f"synthetic subscribers per scenario (default {P['subscribers']}; other values make a different data set)")
    args = ap.parse_args(argv)
    if args.subscribers is not None:
        if args.subscribers < 1:
            ap.error("--subscribers must be at least 1")
        P["subscribers"] = args.subscribers
    templates = load_templates(args.templates) if args.templates else load_templates()
    missing = missing_categories(templates)
    if missing:
        print(f"warning: no tickets generated, template files missing in sim/tickets/: {missing}", file=sys.stderr)
    truth = generate_bench(args.out, templates) if args.bench else generate_demo(args.seed, args.out, templates)
    for r in truth:
        print(f"{r['scenario_id']}: family={r['family'] or '-'} affected={r['affected_events']} impact_irr={r['impact_irr']}")


if __name__ == "__main__":
    main()
