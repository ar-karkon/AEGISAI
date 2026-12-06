"""Synthetic society of Iranian mobile-internet subscribers (prototype, uncalibrated).

Deterministic and LLM-free: every number on the /society page comes from here.

1. Population: agents sampled (seeded) from public statistics in data/public/society_params.csv — age groups and
   urban share from the Statistical Centre of Iran, household expenditure from the HIES 1404, operator share and
   subscriber count from the regulator. Parameters without a public source are marked `assumption` in that file.
2. Current package: each agent's operator catalogue (data/public/catalog_public_1405-08.csv, 30-day or longer standard
   packages, compared per month) and a multinomial logit over cost-to-budget, useful volume and shortfall.
3. Offer: the same logit with the new offer added (plus inertia for the current package) → probability per agent.
4. Diffusion: the Bass model with the meta-analysis averages, scaled to the logit's final adoption.

Money is integer rial, shares are basis points. Nothing here is a forecast: it is a scenario under stated assumptions.
"""

from __future__ import annotations

import csv
import math
import random
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..schemas import (
    SocietyAgent,
    SocietyOffer,
    SocietyPackageShift,
    SocietyParam,
    SocietyPoint,
    SocietyRun,
    SocietyRunRequest,
    SocietyScenario,
    SocietyShare,
)

REPO = Path(__file__).resolve().parents[3]
PARAMS_CSV = REPO / "data" / "public" / "society_params.csv"
CATALOG_CSV = REPO / "data" / "public" / "catalog_public_1405-08.csv"

AGE_GROUPS = ("15-29", "30-64", "65+")
FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa(x: object) -> str:
    return str(x).translate(FA_DIGITS)

MONTHS = 12
CAVEATS = [
    "نمونه اولیه و کالیبره‌نشده: این سناریو است، نه پیش‌بینی فروش.",
    "جمعیت از آمار عمومی مرکز آمار و رگولاتوری ساخته شده؛ نیاز حجم، حساسیت قیمت و سهم بودجه فرض‌اند و در جدول پارامترها علامت خورده‌اند.",
    "عددها از مدل انتخاب قطعی (logit) و مدل Bass می‌آیند؛ متن واکنش ایجنت‌ها را مدل زبانی می‌نویسد و در هیچ عددی شمرده نمی‌شود.",
    "برای استفاده واقعی باید با داده فروش اپراتور و یک کمپین گذشته آزموده و کالیبره شود.",
]


# ---------------------------------------------------------------- inputs

@lru_cache(maxsize=1)
def load_params() -> tuple[SocietyParam, ...]:
    with PARAMS_CSV.open(encoding="utf-8-sig") as f:
        return tuple(SocietyParam(**{k: (v or "") for k, v in row.items()}) for row in csv.DictReader(f))


def _p(name: str) -> str:
    for p in load_params():
        if p.param == name:
            return p.value
    raise KeyError(name)


def pf(name: str) -> float:
    return float(_p(name))


@dataclass(frozen=True)
class Package:
    name: str
    gb_month: float  # volume per 30 days
    cost_month_irr: int  # price per 30 days, incl. VAT
    is_offer: bool = False


def per_month(gb: float, days: int, price_irr: int) -> tuple[float, int]:
    k = 30 / days
    return gb * k, round(price_irr * k)


@lru_cache(maxsize=4)
def catalog(operator: str) -> tuple[Package, ...]:
    """Standard packages of 30 days or more, as monthly equivalents (the shorter ones are top-ups, not plans)."""
    out = []
    with CATALOG_CSV.open(encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            if r["operator"] != operator or r["kind"] != "standard" or not r["data_gb"]:
                continue
            days = int(r["days"])
            if days < 30:
                continue
            gb, cost = per_month(float(r["data_gb"]), days, int(r["price_toman_incl_vat"]) * 10)
            label = r["package"] if days == 30 else f"{r['package']} {fa(days)} روزه"
            out.append(Package(label, gb, cost))
    return tuple(out)


def offer_package(o: SocietyOffer, price_irr: int | None = None) -> Package:
    gb, cost = per_month(o.data_gb, o.days, price_irr or o.price_irr)
    return Package(f"{o.name} (پیشنهاد)", gb, cost, is_offer=True)


# ---------------------------------------------------------------- population

@dataclass(frozen=True)
class Person:
    id: int
    age_group: str
    area: str
    decile: int
    need_gb: float
    budget_irr: int


def population(n: int, seed: int) -> list[Person]:
    rng = random.Random(seed)
    adult = [pf("age_share_15_29"), pf("age_share_30_64"), pf("age_share_65_plus")]
    urban = pf("urban_share") / 100
    mult = [float(x) for x in _p("decile_multipliers").split("|")]
    mean_mult = sum(mult) / len(mult)
    share = pf("telecom_budget_share") / 100
    exp_month = {"urban": pf("hh_expenditure_urban") * 10 / 12, "rural": pf("hh_expenditure_rural") * 10 / 12}  # rial
    med = {"15-29": pf("need_gb_median_15_29"), "30-64": pf("need_gb_median_30_64"), "65+": pf("need_gb_median_65_plus")}
    sigma = pf("need_gb_sigma")
    people = []
    for i in range(n):
        age = rng.choices(AGE_GROUPS, weights=adult)[0]
        area = "urban" if rng.random() < urban else "rural"
        decile = rng.randint(1, 10)  # deciles are tenths by definition
        need = round(med[age] * math.exp(rng.gauss(0, sigma)), 2)
        budget = round(exp_month[area] * mult[decile - 1] / mean_mult * share)
        people.append(Person(i, age, area, decile, max(need, 0.2), int(budget)))
    return people


# ---------------------------------------------------------------- choice

def utility(p: Person, pkg: Package, current: Package | None) -> float:
    useful = min(pkg.gb_month, p.need_gb)
    shortfall = max(0.0, p.need_gb - pkg.gb_month) / p.need_gb
    u = (-pf("price_weight") * pkg.cost_month_irr / max(p.budget_irr, 1)
         + pf("fit_weight") * math.log1p(useful)
         - pf("shortfall_weight") * shortfall)
    if current is not None and pkg == current:
        u += pf("inertia")
    return u


def softmax(us: list[float]) -> list[float]:
    m = max(us)
    e = [math.exp(u - m) for u in us]
    s = sum(e)
    return [x / s for x in e]


def current_package(p: Person, pkgs: tuple[Package, ...]) -> Package:
    """The most likely package before the offer (deterministic: argmax of the logit, no inertia)."""
    us = [utility(p, k, None) for k in pkgs]
    return pkgs[max(range(len(pkgs)), key=us.__getitem__)]


def bass(p: float, q: float, months: int) -> list[float]:
    """Closed-form Bass cumulative adoption F(t), t = 1..months (fraction of eventual adopters)."""
    out = []
    for t in range(1, months + 1):
        e = math.exp(-(p + q) * t)
        out.append((1 - e) / (1 + (q / p) * e))
    return out


def bp(x: float) -> int:
    return max(0, min(10000, round(x * 10000)))


def scenario(people: list[Person], offer: SocietyOffer, price_irr: int, seed: int, scale: int) -> SocietyScenario:
    pkgs = catalog(offer.operator)
    if not pkgs:
        raise ValueError(f"no 30-day or longer standard packages for {offer.operator} in the catalogue")
    new = offer_package(offer, price_irr)
    rng = random.Random(seed + 1)
    agents: list[SocietyAgent] = []
    before: dict[str, float] = {k.name: 0.0 for k in pkgs}
    after: dict[str, float] = {k.name: 0.0 for k in (*pkgs, new)}
    rev_delta = 0.0
    groups: dict[str, dict[str, list[float]]] = {"decile": {}, "age": {}, "area": {}}
    for person in people:
        cur = current_package(person, pkgs)
        choice = (*pkgs, new)
        probs = softmax([utility(person, k, cur) for k in choice])
        p_new = probs[-1]
        before[cur.name] += 1
        for k, pr in zip(choice, probs, strict=True):
            after[k.name] += pr
        rev_delta += sum(k.cost_month_irr * pr for k, pr in zip(choice, probs, strict=True)) - cur.cost_month_irr
        agents.append(SocietyAgent(id=person.id, age_group=person.age_group, area=person.area, decile=person.decile,
                                   need_gb=person.need_gb, budget_irr=person.budget_irr, current_package=cur.name,
                                   p_offer_bp=bp(p_new), chooses_offer=rng.random() < p_new))
        groups["decile"].setdefault(f"دهک {fa(person.decile)}", []).append(p_new)
        groups["age"].setdefault(person.age_group, []).append(p_new)
        groups["area"].setdefault("شهری" if person.area == "urban" else "روستایی", []).append(p_new)
    n = len(people)
    adoption = sum(a.p_offer_bp for a in agents) / 10000 / n

    def shares(g: dict[str, list[float]], order: Callable[[str], object]) -> list[SocietyShare]:
        return [SocietyShare(label=k, n_agents=len(v), adoption_bp=bp(sum(v) / len(v))) for k, v in sorted(g.items(), key=lambda kv: order(kv[0]))]

    shifts = [SocietyPackageShift(package=k, share_before_bp=bp(before.get(k, 0) / n), share_after_bp=bp(after[k] / n))
              for k in after if before.get(k, 0) or after[k] / n >= 0.005]
    shifts.sort(key=lambda s: s.share_after_bp - s.share_before_bp)
    curve = bass(pf("bass_p"), pf("bass_q"), MONTHS)
    per_agent = rev_delta / n
    return SocietyScenario(
        price_irr=price_irr, adoption_bp=bp(adoption), revenue_delta_irr_per_agent=round(per_agent),
        revenue_delta_irr_scaled=round(per_agent * scale),
        by_decile=shares(groups["decile"], lambda k: int(k.split()[-1].translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))),
        by_age=shares(groups["age"], AGE_GROUPS.index),
        by_area=shares(groups["area"], lambda k: k != "شهری"),
        shifts=shifts,
        diffusion=[SocietyPoint(month=i + 1, cumulative_adoption_bp=bp(adoption * f)) for i, f in enumerate(curve)],
        agents=agents,
    )


def scaled_subscribers(operator: str) -> int:
    key = {"همراه اول": "operator_share_hamrah_aval", "ایرانسل": "operator_share_irancell", "رایتل": "operator_share_rightel"}[operator]
    return round(pf("mobile_internet_users") * pf(key) / 100)


def run(req: SocietyRunRequest) -> SocietyRun:
    people = population(req.n_agents, req.seed)
    scale = scaled_subscribers(req.offer.operator)
    base = scenario(people, req.offer, req.offer.price_irr, req.seed, scale)
    alt = scenario(people, req.offer, req.alt_price_irr, req.seed, scale) if req.alt_price_irr else None
    return SocietyRun(offer=req.offer, n_agents=req.n_agents, seed=req.seed, scaled_subscribers=scale, base=base, alt=alt,
                      params=list(load_params()), caveats=CAVEATS)
