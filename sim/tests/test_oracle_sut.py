"""Oracle and SUT (WS1): independence, reference values, fault switches, agreement on normal."""

import ast
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from sim import faults, oracle
from sim.sut import config as sut_config
from sim.sut import make_sut

from app.schemas import CatalogItem, Event, FaultFamily

SIM = Path(__file__).resolve().parents[1]
AT = datetime(2026, 12, 10, 8, 30, tzinfo=UTC)
BUNDLE = CatalogItem(sku="DATA-48G-180D", operator="ایرانسل", name_fa="بسته ۴۸ گیگ شش‌ماهه", data_mb=49152, days=180, price_irr=1150000)


def _imports(path: Path) -> set[str]:
    mods = set()
    for n in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(n, ast.Import):
            mods |= {a.name for a in n.names}
        elif isinstance(n, ast.ImportFrom):
            base = n.module or ""
            if n.level:  # relative import inside sim/ or sim/sut/
                pkg = ["sim", "sut"][: (2 if path.parent.name == "sut" else 1) - n.level + 1]
                base = ".".join([*pkg, base] if base else pkg)
            mods.add(base)
            mods |= {f"{base}.{a.name}" for a in n.names}
    return mods


def test_oracle_never_imports_sut():
    mods = _imports(SIM / "oracle.py")
    assert not any(m == "sim.sut" or m.startswith(("sim.sut.", "sut")) for m in mods), mods
    assert "sim.generate" not in mods


def test_sut_never_imports_oracle():
    for f in (SIM / "sut").glob("*.py"):
        mods = _imports(f)
        assert not any(m == "sim.oracle" or m.startswith("sim.oracle.") or m == "oracle" for m in mods), (f.name, mods)
        assert "sim.generate" not in mods, f.name


def test_jalali_dates_agree_between_oracle_and_sut():
    assert oracle.jalali_to_gregorian(1405, 8, 1).isoformat() == "2026-10-23"
    assert oracle.jalali_to_gregorian(1397, 7, 1).isoformat() == "2018-09-23"
    assert oracle.domestic_ratios()["messenger"].effective_at == sut_config.TARIFF_EFFECTIVE_AT


def test_band_includes_the_documented_incident_price():
    plain, with_campaign = oracle.band(), oracle.band([BUNDLE])
    assert plain.assumed and with_campaign.assumed
    assert oracle.per_gb(BUNDLE) == 23958 < plain.floor_per_gb_irr  # why the campaign price must enter the band
    assert with_campaign.floor_per_gb_irr <= 23958 <= with_campaign.ceiling_per_gb_irr
    assert 115000 * 1024 // 49152 < with_campaign.floor_per_gb_irr  # the missing-zero price stays outside


def test_public_catalog_in_rials_excl_vat():
    items = oracle.public_catalog()
    assert len(items) == 101
    first = items[0]
    assert first.price_irr == 12990 * 10 and first.data_mb == 500


def test_oracle_tariff_change_from_public_table():
    pre = CatalogItem(sku="X", operator="ایرانسل", name_fa="x", data_mb=5120, days=30, price_irr=447600)
    assert oracle.price(pre, AT) == 626600
    assert oracle.price(pre, datetime(2026, 10, 1, tzinfo=UTC)) == 447600


def test_f1_drops_a_zero_only_in_buggy():
    assert make_sut("normal").price(BUNDLE, "app", AT) == 1150000
    assert make_sut("fixed").price(BUNDLE, "app", AT) == 1150000
    assert make_sut("buggy", ["F1"]).price(BUNDLE, "app", AT) == 115000
    assert make_sut("buggy", ["F4"]).price(BUNDLE, "app", AT) == 1150000


def _pay(version, fams, callbacks):
    s = make_sut(version, fams)
    s.charge(Event(event_id="s", kind="purchase", subscriber_id="SUB-1", sku=BUNDLE.sku, occurred_at=AT, ingested_at=AT,
                   payment_id="P1"), item=BUNDLE)
    r = None
    for i in range(callbacks):
        r = s.charge(Event(event_id=f"c{i}", kind="payment_callback", subscriber_id="SUB-1", occurred_at=AT, ingested_at=AT,
                           payment_id="P1"))
    return r


def test_f4_duplicate_callback_debits_twice_only_in_buggy():
    assert _pay("normal", None, 3).debit_total_irr == 1150000
    assert _pay("fixed", None, 3).debits == 1
    assert _pay("buggy", ["F4"], 3).debit_total_irr == 3 * 1150000


def test_f2_new_service_left_out_of_registry():
    def charged(version, fams, sid):
        s = make_sut(version, fams)
        s.register_service(sid, "messenger", AT - timedelta(days=1))
        ev = Event(event_id="u", kind="usage", subscriber_id="SUB-1", service_id=sid, volume_mb=300, occurred_at=AT, ingested_at=AT)
        return s.charge(ev)
    assert charged("normal", None, "DS-MSG-NEW").charged_mb == 100
    assert charged("buggy", ["F2"], "DS-MSG-NEW").rate == "1/1"
    assert charged("buggy", ["F2"], "DS-MSG-A").rate == "1/3"


def test_faults_only_in_buggy():
    with pytest.raises(ValueError):
        faults.for_version("fixed", ["F1"])
    assert faults.for_version("buggy").active == frozenset(FaultFamily)
    assert faults.for_version("normal").active == frozenset()


# ---------------------------------------------------------------- oracle == SUT on normal (Hypothesis)

@given(st.integers(min_value=1, max_value=10**7), st.sampled_from(["messenger", "site", None]))
def test_usage_agrees_on_normal(volume, group):
    s = make_sut("normal")
    if group:
        s.register_service("DS-X", group, AT - timedelta(days=1))
    ev = Event(event_id="u", kind="usage", subscriber_id="SUB-1", service_id="DS-X" if group else None, volume_mb=volume,
               occurred_at=AT, ingested_at=AT)
    got, want = s.charge(ev), oracle.usage(volume, group, AT)
    assert (got.charged_mb, got.rate) == want


@settings(max_examples=200)
@given(st.integers(min_value=1, max_value=10**9), st.integers(min_value=0, max_value=10000), st.booleans())
def test_first_purchase_discount_agrees_on_normal(price, bp, first):
    item = BUNDLE.model_copy(update={"price_irr": price, "sku": "ANY"})
    ev = Event(event_id="s", kind="purchase", subscriber_id="SUB-1", sku="ANY", occurred_at=AT, ingested_at=AT)
    got = make_sut("normal").charge(ev, item=item, first_purchase=first, first_purchase_discount_bp=bp).amount_irr
    assert got == oracle.sale_amount(item, AT, kind="purchase", first_purchase=first, first_purchase_discount_bp=bp)


# ---------------------------------------------------------------- event stream vs WS4's temporary stub

def test_event_oracle_agrees_with_monitor_stub_on_generated_data(tmp_path):
    """Every event of the generator's normal and F1..F5 scenarios gets the same verdict from both.

    The monitor (WS4) can then replace its OracleStub with EventOracle without changing a number.
    """
    from sim import generate as g
    from sim.tickets import load_templates

    from app.immune.ingest import read_jsonl
    from app.immune.oracle_stub import OracleStub
    from app.immune.reference import load_reference

    templates = load_templates()
    for sc in ("normal", "F1", "F2", "F3", "F4", "F5"):
        out = tmp_path / sc
        g.generate_scenario(42, None if sc == "normal" else sc, out, templates)
        ref = load_reference(out)
        stub = OracleStub(ref)
        ours = oracle.EventOracle(ref.price_at, ref.items, {s: ref.first_purchase_bp.get(c, 0) for s, c in ref.campaign_of.items()},
                                  {k: v.rate_ratio for k, v in ref.services.items()}, ref.band)
        n = 0
        for row in read_jsonl(out / "events.jsonl"):
            ev = Event.model_validate(row)
            a, b = stub.check(ev), ours.check(ev)
            assert [(c.metric, c.ok, c.expected, c.actual, c.delta_irr) for c in a] == \
                   [(c.metric, c.ok, c.expected, c.actual, c.delta_irr) for c in b], (sc, row)
            n += 1
        assert n > 10000, sc
