"""Synthetic society of Iranian mobile-internet subscribers (prototype, uncalibrated).

Deterministic and LLM-free: every number on the /society page comes from here.

1. Population: agents sampled (seeded) from public statistics in data/public/society_params.csv — age groups and
   urban share from the Statistical Centre of Iran, household expenditure from the HIES 1404, operator share and
   subscriber count from the regulator. Parameters without a public source are marked `assumption` in that file.
2. Current package: each agent's operator catalogue (data/public/catalog_public_1405-08.csv, 30-day or longer standard
   packages, compared per month) and a multinomial logit over cost-to-budget, useful volume and shortfall.
3. Offer: the same logit, with inertia for the current package, once without the offer and once with it. The effect
   of the offer is the difference between the two, so an offer nobody takes changes nothing.
4. Diffusion: the Bass model with the meta-analysis averages, scaled to the logit's final adoption.
5. Sensitivity: every scalar parameter marked `assumption` is halved and doubled, one at a time, on the same seeded
   population. The spread of the results is reported next to each headline number. It is not a confidence interval.

Money is integer rial, shares are basis points. Nothing here is a forecast: it is a scenario under stated assumptions.
"""

from __future__ import annotations

import csv
import math
import random
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from ..schemas import (
    SocietyAgent,
    SocietyOffer,
    SocietyPackageShift,
    SocietyParam,
    SocietyPoint,
    SocietyRange,
    SocietyRun,
    SocietyRunRequest,
    SocietyScenario,
    SocietySensitivity,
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
SENSITIVITY_FACTORS = (0.5, 2.0)  # each assumed parameter is tried at half and at double its value, one at a time
CAVEATS = [
    "نمونه اولیه و کالیبره‌نشده: این سناریو است، نه پیش‌بینی فروش.",
    "جمعیت از آمار عمومی مرکز آمار و رگولاتوری ساخته شده؛ نیاز حجم، حساسیت قیمت و سهم بودجه فرض‌اند و در جدول پارامترها علامت خورده‌اند.",
    "عددها از مدل انتخاب قطعی (logit) و مدل Bass می‌آیند؛ متن واکنش ایجنت‌ها را مدل زبانی می‌نویسد و در هیچ عددی شمرده نمی‌شود.",
    "بازه کنار هر عدد، حساسیت به فرض‌هاست (هر فرض جداگانه نصف و دو برابر)، نه بازه اطمینان آماری؛ اگر چند فرض با هم غلط باشند نتیجه می‌تواند بیرون از آن بیفتد.",
    "برای استفاده واقعی باید با داده فروش اپراتور و یک کمپین گذشته آزموده و کالیبره شود.",
]


# ---------------------------------------------------------------- inputs

@lru_cache(maxsize=1)
def load_params() -> tuple[SocietyParam, ...]:
    with PARAMS_CSV.open(encoding="utf-8-sig") as f:
        return tuple(SocietyParam(**{k: (v or "") for k, v in row.items()}) for row in csv.DictReader(f))


@lru_cache(maxsize=1)
def _values() -> dict[str, str]:
    return {p.param: p.value for p in load_params()}


def _p(name: str) -> str:
    return _values()[name]


_OVERRIDE: ContextVar[dict[str, float] | None] = ContextVar("society_param_override", default=None)


def pf(name: str) -> float:
    o = _OVERRIDE.get()
    return o[name] if o and name in o else float(_p(name))


@contextmanager
def assuming(name: str, value: float) -> Iterator[None]:
    """Run the model with one parameter replaced (sensitivity only; the CSV stays the single source of the values)."""
    token = _OVERRIDE.set({**(_OVERRIDE.get() or {}), name: value})
    try:
        yield
    finally:
        _OVERRIDE.reset(token)


def assumed_scalars() -> list[str]:
    """Assumed parameters of this model that are a single number.

    Left out: the decile ratios (a list), and the `persona_` / `panel_` rows, which only the AI panel reads (panel.py).
    """
    out = []
    for p in load_params():
        if p.status != "assumption" or p.param.startswith(("persona_", "panel_")):
            continue
        try:
            float(p.value)
        except ValueError:
            continue
        out.append(p.param)
    return out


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


def choice(p: Person, pkgs: tuple[Package, ...], new: Package) -> tuple[Package, list[float], list[float]]:
    """The agent's current package, and its choice probabilities without the offer and with it (offer last).

    Both come from the same utilities, so the two differ only by the offer: P_with(k) = P_without(k) × (1 − P(offer)).
    """
    us = [utility(p, k, None) for k in pkgs]
    i = max(range(len(pkgs)), key=us.__getitem__)  # the current package, as in current_package()
    us[i] += pf("inertia")
    return pkgs[i], softmax(us), softmax([*us, utility(p, new, None)])


def expected_cost(pkgs: tuple[Package, ...], probs: list[float]) -> float:
    return sum(k.cost_month_irr * pr for k, pr in zip(pkgs, probs, strict=True))


def headline(people: list[Person], pkgs: tuple[Package, ...], new: Package) -> tuple[float, float]:
    """(share choosing the offer, expected monthly revenue change per agent in rial) — the two numbers on the cards."""
    adoption = delta = 0.0
    for person in people:
        _, without, with_offer = choice(person, pkgs, new)
        adoption += with_offer[-1]
        delta += expected_cost((*pkgs, new), with_offer) - expected_cost(pkgs, without)
    return adoption / len(people), delta / len(people)


def bass(p: float, q: float, months: int) -> list[float]:
    """Closed-form Bass cumulative adoption F(t), t = 1..months (fraction of eventual adopters)."""
    out = []
    for t in range(1, months + 1):
        e = math.exp(-(p + q) * t)
        out.append((1 - e) / (1 + (q / p) * e))
    return out


def bp(x: float) -> int:
    return max(0, min(10000, round(x * 10000)))


def sensitivity(n: int, seed: int, pkgs: tuple[Package, ...], new: Package, scale: int,
                central: tuple[float, float]) -> SocietyRange:
    """Halve and double each assumed parameter on its own, same seed (so the same random draws), and report the spread."""
    lo, hi = SENSITIVITY_FACTORS
    rows = []
    adoptions, revenues = [central[0]], [central[1]]
    for name in assumed_scalars():
        base = float(_p(name))
        at = []
        for f in (lo, hi):
            with assuming(name, base * f):
                at.append(headline(population(n, seed), pkgs, new))
        adoptions += [a for a, _ in at]
        revenues += [r for _, r in at]
        rows.append(SocietySensitivity(param=name, low_factor=lo, high_factor=hi,
                                       adoption_at_low_bp=bp(at[0][0]), adoption_at_high_bp=bp(at[1][0]),
                                       revenue_at_low_irr_scaled=round(at[0][1] * scale), revenue_at_high_irr_scaled=round(at[1][1] * scale)))
    return SocietyRange(adoption_min_bp=bp(min(adoptions)), adoption_max_bp=bp(max(adoptions)),
                        revenue_min_irr_scaled=round(min(revenues) * scale), revenue_max_irr_scaled=round(max(revenues) * scale), rows=rows)


def scenario(people: list[Person], offer: SocietyOffer, price_irr: int, seed: int, scale: int, with_sensitivity: bool = True) -> SocietyScenario:
    pkgs = catalog(offer.operator)
    if not pkgs:
        raise ValueError(f"no 30-day or longer standard packages for {offer.operator} in the catalogue")
    new = offer_package(offer, price_irr)
    rng = random.Random(seed + 1)
    agents: list[SocietyAgent] = []
    before: dict[str, float] = {k.name: 0.0 for k in pkgs}
    after: dict[str, float] = {k.name: 0.0 for k in (*pkgs, new)}
    groups: dict[str, dict[str, list[float]]] = {"decile": {}, "age": {}, "area": {}}
    for person in people:
        cur, without, with_offer = choice(person, pkgs, new)
        p_new = with_offer[-1]
        for k, pr in zip(pkgs, without, strict=True):
            before[k.name] += pr
        for k, pr in zip((*pkgs, new), with_offer, strict=True):
            after[k.name] += pr
        agents.append(SocietyAgent(id=person.id, age_group=person.age_group, area=person.area, decile=person.decile,
                                   need_gb=person.need_gb, budget_irr=person.budget_irr, current_package=cur.name,
                                   p_offer_bp=bp(p_new), chooses_offer=rng.random() < p_new))
        groups["decile"].setdefault(f"دهک {fa(person.decile)}", []).append(p_new)
        groups["age"].setdefault(person.age_group, []).append(p_new)
        groups["area"].setdefault("شهری" if person.area == "urban" else "روستایی", []).append(p_new)
    n = len(people)
    adoption, per_agent = headline(people, pkgs, new)

    def shares(g: dict[str, list[float]], order: Callable[[str], object]) -> list[SocietyShare]:
        return [SocietyShare(label=k, n_agents=len(v), adoption_bp=bp(sum(v) / len(v))) for k, v in sorted(g.items(), key=lambda kv: order(kv[0]))]

    shifts = [SocietyPackageShift(package=k, share_before_bp=bp(before.get(k, 0) / n), share_after_bp=bp(after[k] / n))
              for k in after if k == new.name or max(before.get(k, 0), after[k]) / n >= 0.005]
    shifts.sort(key=lambda s: s.share_after_bp - s.share_before_bp)
    curve = bass(pf("bass_p"), pf("bass_q"), MONTHS)
    return SocietyScenario(
        price_irr=price_irr, adoption_bp=bp(adoption), revenue_delta_irr_per_agent=round(per_agent),
        revenue_delta_irr_scaled=round(per_agent * scale),
        by_decile=shares(groups["decile"], lambda k: int(k.split()[-1].translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))),
        by_age=shares(groups["age"], AGE_GROUPS.index),
        by_area=shares(groups["area"], lambda k: k != "شهری"),
        shifts=shifts,
        diffusion=[SocietyPoint(month=i + 1, cumulative_adoption_bp=bp(adoption * f)) for i, f in enumerate(curve)],
        agents=agents,
        sensitivity=sensitivity(n, seed, pkgs, new, scale, (adoption, per_agent)) if with_sensitivity else None,
    )


def scaled_subscribers(operator: str) -> int:
    key = {"همراه اول": "operator_share_hamrah_aval", "ایرانسل": "operator_share_irancell", "رایتل": "operator_share_rightel"}[operator]
    return round(pf("mobile_internet_users") * pf(key) / 100)


def run(req: SocietyRunRequest, with_sensitivity: bool = True) -> SocietyRun:
    people = population(req.n_agents, req.seed)
    scale = scaled_subscribers(req.offer.operator)
    base = scenario(people, req.offer, req.offer.price_irr, req.seed, scale, with_sensitivity)
    alt = scenario(people, req.offer, req.alt_price_irr, req.seed, scale, with_sensitivity) if req.alt_price_irr else None
    return SocietyRun(offer=req.offer, n_agents=req.n_agents, seed=req.seed, scaled_subscribers=scale, base=base, alt=alt,
                      params=list(load_params()), caveats=CAVEATS)
