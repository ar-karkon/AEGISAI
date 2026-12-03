"""Oracle and DSL boundaries (WS1, لا-۴): one Hypothesis boundary test or more per rule of
data/public/tariff_rules_public.csv — zero, ceiling, rial rounding, 100% discount, VAT.

`RULE_TESTS` maps every rule id of the CSV to the tests that cover it; `test_every_public_rule_is_covered`
fails when a rule is added to the CSV without a test here.
"""

import csv
from datetime import UTC, datetime, timedelta

from hypothesis import given, settings
from hypothesis import strategies as st
from sim import oracle

from app.rules import evaluate
from app.schemas import CatalogItem, Event, TariffBand

EFFECTIVE = oracle._effective_utc("1405-08-01")  # TR-01..TR-05 come into force at Tehran midnight
SEC = timedelta(seconds=1)
money = st.integers(min_value=0, max_value=10**10)
volumes = st.integers(min_value=0, max_value=10**8)


def _rules() -> list[dict[str, str]]:
    with open(oracle.PUBLIC / "tariff_rules_public.csv", encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _ev(**kw) -> Event:
    at = kw.pop("at", EFFECTIVE + timedelta(days=1))
    return Event(**{"event_id": "E", "subscriber_id": "SUB-1", "occurred_at": at, "ingested_at": at, **kw})


def _changed_items() -> list[tuple[CatalogItem, int]]:
    _, rows = oracle._price_changes()
    return [(CatalogItem(sku=f"CH-{n}", operator=op, name_fa="x", data_mb=mb, days=days, price_irr=before), after)
            for n, ((op, days, mb, before), after) in enumerate(rows.items())]


def test_effective_date_is_tehran_midnight():
    assert EFFECTIVE == datetime(2026, 10, 22, 20, 30, tzinfo=UTC)  # 1405-08-01 00:00 +03:30


# ---------------------------------------------------------------- TR-01, TR-02: preferential ratios

def _ceil_ratio(v: int, num: int, den: int) -> int:
    return -(-v * num // den)


@given(volumes, st.sampled_from([("messenger", 1, 3), ("site", 1, 2)]))
def test_ratio_is_ceiled_to_whole_mb(volume, g):
    group, num, den = g
    mb, rate = oracle.usage(volume, group, EFFECTIVE)
    assert rate == f"{num}/{den}"
    assert mb == _ceil_ratio(volume, num, den)
    assert mb * den >= volume * num > (mb - 1) * den  # never under-charge the operator, never a whole MB more
    assert 0 <= mb <= volume


def test_ratio_edges():
    assert oracle.usage(0, "messenger", EFFECTIVE) == (0, "1/3")  # zero traffic deducts nothing
    assert oracle.usage(1, "messenger", EFFECTIVE) == (1, "1/3")  # 1/3 MB rounds up to 1
    assert oracle.usage(3, "messenger", EFFECTIVE) == (1, "1/3")
    assert oracle.usage(4, "messenger", EFFECTIVE) == (2, "1/3")
    assert oracle.usage(1, "site", EFFECTIVE) == (1, "1/2")
    assert oracle.usage(2, "site", EFFECTIVE) == (1, "1/2")


@given(volumes, st.sampled_from(["messenger", "site"]))
def test_ratio_starts_exactly_at_effective_instant(volume, group):
    assert oracle.usage(volume, group, EFFECTIVE - SEC) == (volume, "1/1")
    assert oracle.usage(volume, group, EFFECTIVE)[1] != "1/1"


@given(volumes)
def test_non_domestic_traffic_is_full_rate(volume):
    assert oracle.usage(volume, None, EFFECTIVE + timedelta(days=30)) == (volume, "1/1")


# ---------------------------------------------------------------- TR-03, TR-09: increase caps

def _cap_pct(rule_id: str) -> int:
    return int(next(r["value"] for r in _rules() if r["rule_id"] == rule_id))


def test_published_change_respects_the_40pct_cap():
    cap = _cap_pct("TR-03")
    items = _changed_items()
    assert items
    for item, after in items:
        assert item.price_irr < after <= item.price_irr * (100 + cap) // 100, (item, after)


def test_the_older_20pct_cap_is_superseded_not_applied():
    # TR-09 (1404-09-11) allowed 20%; the 1405-08-01 table goes past it under TR-03. The oracle must take
    # the table as published, not clip it to the older cap.
    cap_old = _cap_pct("TR-09")
    over = [(i, a) for i, a in _changed_items() if a > i.price_irr * (100 + cap_old) // 100]
    assert over
    for item, after in over:
        assert oracle.price(item, EFFECTIVE) == after


@settings(max_examples=50)
@given(st.data(), st.integers(min_value=0, max_value=10**8))
def test_older_cap_period_never_invents_an_increase(data, s):
    # between TR-09 (1404-09-11) and the 1405-08-01 table there is no published price table: the oracle keeps
    # the catalog price instead of applying any cap by itself
    item, _ = data.draw(st.sampled_from(_changed_items()))
    start = oracle._effective_utc("1404-09-11")
    at = min(start + timedelta(seconds=s), EFFECTIVE - SEC)
    assert oracle.price(item, at) == item.price_irr


@settings(max_examples=50)
@given(st.data())
def test_price_change_switches_exactly_at_effective_instant_in_every_channel(data):
    item, after = data.draw(st.sampled_from(_changed_items()))
    assert oracle.price(item, EFFECTIVE - SEC) == item.price_irr
    assert oracle.price(item, EFFECTIVE) == after
    # TR-03 «در همه کانال‌های فروش»: the event oracle has no channel input for price, so check all channels give one verdict
    eo = oracle.EventOracle(lambda sku, at: oracle.price(item, at), {item.sku: item}, {}, {}, None)
    for ch in ("app", "ussd", "web", "dealer"):
        [c] = [x for x in eo.check(_ev(kind="purchase", sku=item.sku, channel=ch, charged_irr=after, at=EFFECTIVE)) if x.metric == "price"]
        assert c.ok


# ---------------------------------------------------------------- TR-04: bought before the change keeps its price

@settings(max_examples=50)
@given(st.data(), st.integers(min_value=1, max_value=86400 * 30))
def test_sale_before_change_is_judged_at_its_own_time(data, before_s):
    item, after = data.draw(st.sampled_from(_changed_items()))
    at = EFFECTIVE - timedelta(seconds=before_s)
    eo = oracle.EventOracle(lambda sku, t: oracle.price(item, t), {item.sku: item}, {}, {}, None)
    ok = next(c for c in eo.check(_ev(kind="purchase", sku=item.sku, charged_irr=item.price_irr, at=at)) if c.metric == "price")
    new = next(c for c in eo.check(_ev(kind="purchase", sku=item.sku, charged_irr=after, at=at)) if c.metric == "price")
    assert ok.ok and not new.ok and new.delta_irr == after - item.price_irr


# ---------------------------------------------------------------- TR-05: base tariff unchanged

@given(money.filter(lambda p: p > 0), st.integers(min_value=1, max_value=365), st.integers(min_value=1, max_value=10**6))
def test_items_outside_the_change_table_keep_their_price(price, days, mb):
    _, rows = oracle._price_changes()
    item = CatalogItem(sku="X", operator="همراه اول", name_fa="x", data_mb=mb, days=days, price_irr=price)
    assert ("همراه اول", days, mb, price) not in rows  # the table is Irancell's only
    for at in (EFFECTIVE - SEC, EFFECTIVE, EFFECTIVE + timedelta(days=365)):
        assert oracle.price(item, at) == price
    payg = item.model_copy(update={"data_mb": None})  # no volume: nothing in the table can match
    assert oracle.tariff_change(payg, EFFECTIVE) is None


# ---------------------------------------------------------------- TR-06: band, inclusive at both ends

def _band(lo: int, hi: int) -> TariffBand:
    return TariffBand(band_id="B", floor_per_gb_irr=lo, ceiling_per_gb_irr=hi, assumed=True)


@given(st.integers(min_value=1, max_value=10**7), st.integers(min_value=0, max_value=10**7), st.integers(min_value=-2, max_value=2))
def test_band_is_inclusive_at_floor_and_ceiling(lo, width, d):
    hi = lo + width
    eo = oracle.EventOracle(lambda *_: None, {}, {}, {}, _band(lo, hi))
    for edge in (lo, hi):
        per_gb = edge + d
        if per_gb < 0:
            continue
        item = CatalogItem(sku="B", operator="x", name_fa="x", data_mb=1024, days=30, price_irr=per_gb)  # 1 GB: price == per GB
        c = eo._band(item)
        assert c.ok is (lo <= per_gb <= hi)
        rule = oracle.item_context(item, _band(lo, hi))
        cond = {"and": [{"gte": ["item.price_per_gb_irr", "band.floor_per_gb_irr"]},
                        {"lte": ["item.price_per_gb_irr", "band.ceiling_per_gb_irr"]}]}
        assert evaluate(cond, rule) is c.ok  # the DSL and the event oracle agree on the boundary


@given(money, st.integers(min_value=1, max_value=10**7))
def test_price_per_gb_rounds_down_in_whole_rials(price, mb):
    item = CatalogItem(sku="B", operator="x", name_fa="x", data_mb=mb, days=30, price_irr=price)
    v = oracle.per_gb(item)
    assert isinstance(v, int) and v * mb <= price * 1024 < (v + 1) * mb


def test_band_edges_zero_volume_and_special_bundles_are_undecided():
    eo = oracle.EventOracle(lambda *_: None, {}, {}, {}, _band(1, 2))
    assert eo._band(CatalogItem(sku="Z", operator="x", name_fa="x", data_mb=None, days=1, price_irr=0)).ok is None
    assert eo._band(CatalogItem(sku="S", operator="x", name_fa="x", data_mb=1024, days=1, price_irr=10**9, kind="special")).ok is None
    b = oracle.band()
    assert 0 < b.floor_per_gb_irr < b.ceiling_per_gb_irr


# ---------------------------------------------------------------- TR-07: VAT 10% kept out of oracle money

def test_public_catalog_is_excl_vat_and_vat_is_ten_percent():
    vat = int(next(r["value"] for r in _rules() if r["rule_id"] == "TR-07"))
    with open(oracle.PUBLIC / "catalog_public_1405-08.csv", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    items = oracle.public_catalog()
    assert len(items) == len(rows)
    for r, it in zip(rows, items, strict=True):
        excl, incl = int(r["price_toman_excl_vat"]), int(r["price_toman_incl_vat"])
        assert it.price_irr == excl * 10 and isinstance(it.price_irr, int)  # oracle money: rials, excl. VAT
        assert abs(excl * (100 + vat) - incl * 100) <= 100, r  # incl = excl x 1.1 within one toman of rounding


@given(money)
def test_oracle_amounts_never_add_vat(price):
    item = CatalogItem(sku="V", operator="x", name_fa="x", data_mb=1024, days=30, price_irr=price)
    assert oracle.sale_amount(item, EFFECTIVE, kind="renewal", first_purchase=False) == price


# ---------------------------------------------------------------- discounts: 0%, 100%, rial rounding

@given(money, st.integers(min_value=0, max_value=10000))
def test_discount_rounding_and_bounds(price, bp):
    d = oracle.discounted(price, bp)
    assert isinstance(d, int) and 0 <= d <= price
    off = price - d
    assert off * 10000 >= price * bp > (off - 1) * 10000  # discount rounded UP to the next whole rial


@given(money)
def test_discount_edges(price):
    assert oracle.discounted(price, 0) == price
    assert oracle.discounted(price, 10000) == 0  # 100% discount: free, never negative
    item = CatalogItem(sku="D", operator="x", name_fa="x", data_mb=1024, days=30, price_irr=price)
    assert oracle.sale_amount(item, EFFECTIVE, kind="purchase", first_purchase=True, first_purchase_discount_bp=10000) == 0
    # a renewal never gets the first-purchase discount, even at 100%
    assert oracle.sale_amount(item, EFFECTIVE, kind="renewal", first_purchase=True, first_purchase_discount_bp=10000) == price


@given(money, st.integers(min_value=0, max_value=10000), st.integers(min_value=0, max_value=10000))
def test_bigger_discount_never_costs_more(price, a, b):
    lo, hi = sorted((a, b))
    assert oracle.discounted(price, hi) <= oracle.discounted(price, lo)


# ---------------------------------------------------------------- TR-08: new messenger, eligibility not registry

@given(st.integers(min_value=1, max_value=10**6))
def test_unregistered_messenger_still_gets_the_ratio(volume):
    # F2: the operator's registry left the new service out; the oracle follows the regulator's eligibility
    eo = oracle.EventOracle(lambda *_: 1024, {}, {}, {"DS-NEW": "1/3"}, None)
    expected = _ceil_ratio(volume, 1, 3)
    full = eo.check(_ev(kind="usage", service_id="DS-NEW", volume_mb=volume, charged_mb=volume))[0]
    assert full.ok is (volume == expected) and full.expected == expected
    right = eo.check(_ev(kind="usage", service_id="DS-NEW", volume_mb=volume, charged_mb=expected))[0]
    assert right.ok


def test_unknown_service_is_undecided_not_guessed():
    eo = oracle.EventOracle(lambda *_: 1024, {}, {}, {}, None)
    assert eo.check(_ev(kind="usage", service_id="DS-??", volume_mb=10, charged_mb=10))[0].ok is None


# ---------------------------------------------------------------- payments (F4) at the edges

@given(money, st.integers(min_value=2, max_value=5))
def test_every_extra_callback_is_one_more_debit(sale, n):
    eo = oracle.EventOracle(lambda *_: None, {}, {}, {}, None)
    eo.check(_ev(kind="purchase", sku="unknown", payment_id="P", charged_irr=sale))
    checks = [eo.check(_ev(kind="payment_callback", payment_id="P", charged_irr=sale))[0] for _ in range(n)]
    assert checks[0].ok and all(not c.ok and c.delta_irr == sale for c in checks[1:])
    assert oracle.debits(sale) == (1, sale)


# ---------------------------------------------------------------- coverage of the public rule list

RULE_TESTS = {
    "TR-01": [test_ratio_is_ceiled_to_whole_mb, test_ratio_edges, test_ratio_starts_exactly_at_effective_instant],
    "TR-02": [test_ratio_is_ceiled_to_whole_mb, test_ratio_edges, test_ratio_starts_exactly_at_effective_instant],
    "TR-03": [test_published_change_respects_the_40pct_cap, test_price_change_switches_exactly_at_effective_instant_in_every_channel],
    "TR-04": [test_sale_before_change_is_judged_at_its_own_time],
    "TR-05": [test_items_outside_the_change_table_keep_their_price, test_non_domestic_traffic_is_full_rate],
    "TR-06": [test_band_is_inclusive_at_floor_and_ceiling, test_price_per_gb_rounds_down_in_whole_rials],
    "TR-07": [test_public_catalog_is_excl_vat_and_vat_is_ten_percent, test_oracle_amounts_never_add_vat],
    "TR-08": [test_unregistered_messenger_still_gets_the_ratio, test_unknown_service_is_undecided_not_guessed],
    "TR-09": [test_the_older_20pct_cap_is_superseded_not_applied, test_older_cap_period_never_invents_an_increase],
}


def test_every_public_rule_is_covered():
    ids = {r["rule_id"] for r in _rules()}
    assert ids == set(RULE_TESTS), ids ^ set(RULE_TESTS)
    for rid, tests in RULE_TESTS.items():
        # at least one Hypothesis-driven test per rule
        assert any(hasattr(t, "hypothesis") for t in tests), rid
