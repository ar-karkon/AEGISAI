"""Monitor (WS4): replay, deterministic check, robust z, complaints, merging, endpoints.

Data comes from the real generator (sim/generate.py) at a smaller scale. Ground truth is read
here ONLY to score the detector, exactly as bench/ does; detection code never sees it.
"""

import json
from dataclasses import replace
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient
from sim import generate as g
from sim.tickets import CATEGORIES, load_templates

from app import schemas
from app.immune import service
from app.immune.complaints import ComplaintWatcher, local_embed
from app.immune.detector import PER_DAY, Detector, Params
from app.immune.ingest import load_feed
from app.immune.oracle_stub import OracleStub
from app.immune.reference import Reference, load_reference
from app.main import app

TEST_TEXT = {  # test-only ticket templates; the real ones are written by the WS4 owner
    "coverage": "آنتن موبایل در منطقه ما قطع و وصل می‌شود", "speed": "سرعت اینترنت خیلی پایین آمده",
    "activation": "بسته خریدم ولی فعال نشد", "billing_general": "سؤال درباره صورتحساب ماهانه دارم",
    "other": "درخواست تغییر سیم‌کارت دارم", "price_too_low": "قیمت بسته {package} عجیب ارزان است",
    "domestic_traffic_charged": "ترافیک {service} از حجم بین‌الملل کم شد",
    "renewal_price": "مبلغ تمدید {package} با دفعه قبل فرق داشت", "double_charge": "برای {package} دو بار {amount_toman} تومان کم شد",
    "channel_price_mismatch": "قیمت {package} در {channel_fa} با اپ فرق دارد",
}


@pytest.fixture(scope="module")
def data_root(tmp_path_factory):
    root = tmp_path_factory.mktemp("data")
    tpl = root / "tpl"
    tpl.mkdir()
    for cat in CATEGORIES:
        v = TEST_TEXT[cat]
        (tpl / f"{cat}.txt").write_text(f"{v}\n{v} لطفا پیگیری کنید\nسلام، {v} از {{date_fa}}\n", encoding="utf-8")
    templates = load_templates(tpl)
    truth = {}
    for sc in ("normal", "F2", "F4"):  # full demo scale: the complaint wave needs it
        truth[sc], _ = g.generate_scenario(42, None if sc == "normal" else sc, root / "generated" / "demo" / sc, templates)
    return root, truth


@pytest.fixture
def use_root(data_root, monkeypatch):
    monkeypatch.setattr(service, "DATA_ROOT", data_root[0])
    return data_root


def test_normal_scenario_has_no_alert(use_root):
    result, dups, rejected = service.replay("demo/normal")
    assert result.alerts == []
    assert dups > 0 and rejected == 0  # the feed re-sends some events; ingestion drops them


def test_f2_alert_with_impact_and_merged_signals(use_root):
    _, truth = use_root
    result, _, _ = service.replay("demo/F2")
    usage = [a for a in result.alerts if a.metric == "mismatch_rate:usage"]
    assert len(usage) == 1
    a = usage[0]
    gt = truth["F2"]
    assert a.impact_irr == gt["impact_irr"] and a.affected_events == gt["affected_events"]
    assert a.started_at >= gt["fault_start"] and a.detected_at > a.started_at
    kinds = {s.kind for s in a.signals}
    assert {"deterministic", "statistical", "complaints"} <= kinds
    assert a.merged_alert_ids and "جدید" in a.title
    assert service.open_alerts() == result.alerts
    assert len(service.alert_mismatches(a.alert_id)) == gt["affected_events"]


def test_f4_duplicate_debit_detected(use_root):
    _, truth = use_root
    result, _, _ = service.replay("demo/F4")
    pay = [a for a in result.alerts if a.metric == "mismatch_rate:payment"]
    assert pay and pay[0].impact_irr == truth["F4"]["impact_irr"]


def test_replay_never_sees_the_future(use_root):
    _, truth = use_root
    start = truth["F2"]["fault_start"]
    result, _, _ = service.replay("demo/F2", until=start)
    assert result.alerts == [] and result.clock <= start
    # the alert of the full replay is decided with data ingested up to detected_at only
    full, _, _ = service.replay("demo/F2")
    detected = full.alerts[0].detected_at
    cut, _, _ = service.replay("demo/F2", until=detected)
    assert [a.alert_id for a in cut.alerts] == [full.alerts[0].alert_id]


def test_ingestion_rejects_and_dedups(tmp_path):
    ev = {"event_id": "EV-1", "kind": "usage", "subscriber_id": "SUB-1", "charged_irr": 0,
          "occurred_at": "2026-11-01T00:00:00Z", "ingested_at": "2026-11-01T00:00:05Z"}
    bad_time = {**ev, "event_id": "EV-2", "ingested_at": "2026-10-31T00:00:00Z"}
    lines = [json.dumps(ev), json.dumps(ev), json.dumps(bad_time), '{"event_id": "EV-3", "kind": "teleport"}']
    (tmp_path / "events.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    feed = load_feed(tmp_path)
    assert [e.event_id for e in feed.events] == ["EV-1"]
    assert feed.duplicates_dropped == 1 and len(feed.rejected) == 2


def _ref() -> Reference:
    ref = Reference()
    ref.items["S"] = schemas.CatalogItem(sku="S", operator="x", name_fa="x", data_mb=1024, days=30, price_irr=100_000)
    ref.prices["S"] = [(datetime(1900, 1, 1, tzinfo=UTC), 100_000)]
    ref.campaign_of["S"] = "C"
    ref.first_purchase_bp["C"] = 5000
    ref.services["M"] = schemas.DomesticService(service_id="M", name_fa="m", rate_ratio="1/3", registered_at=None)
    return ref


def _ev(**kw) -> schemas.Event:
    t = datetime(2026, 11, 1, tzinfo=UTC)
    return schemas.Event(**{"event_id": "E", "subscriber_id": "SUB-1", "occurred_at": t, "ingested_at": t, **kw})


def test_oracle_stub_rules():
    o = OracleStub(_ref())
    # eligibility, not the operator registry, decides the ratio; ceil rounding
    assert o.check(_ev(kind="usage", sku="S", service_id="M", volume_mb=10, charged_mb=4))[0].ok
    bad = o.check(_ev(kind="usage", sku="S", service_id="M", volume_mb=30, charged_mb=30))[0]
    assert not bad.ok and bad.delta_irr == 20 * 100_000 // 1024
    # first purchase may be discounted, a renewal may not
    assert o.check(_ev(kind="purchase", sku="S", charged_irr=50_000, payment_id="P1"))[0].ok
    assert not o.check(_ev(kind="renewal", sku="S", charged_irr=50_000, payment_id="P2"))[0].ok
    # one debit per payment
    assert o.check(_ev(kind="payment_callback", sku="S", charged_irr=50_000, payment_id="P1"))[0].ok
    dup = o.check(_ev(kind="payment_callback", sku="S", charged_irr=50_000, payment_id="P1"))[0]
    assert not dup.ok and dup.delta_irr == 50_000


def test_robust_z_and_two_window_rule():
    det = Detector(_ref(), ComplaintWatcher(local_embed, "local"), replace(Params(), min_events=10))
    w0 = 10 * PER_DAY  # day 10, hour 0
    for d in range(1, 8):  # baseline: 10 % mismatches at the same hour on 7 previous days
        for j in range(4):
            det.counts["usage"][w0 - d * PER_DAY + j] = [10, 1]
    assert det.robust_z("usage", w0) is None  # empty window
    det.counts["usage"][w0] = [10, 1]
    assert det.robust_z("usage", w0) == 0
    det.counts["usage"][w0] = [10, 6]
    assert det.robust_z("usage", w0) == pytest.approx((0.6 - 0.1) / 0.01)  # MAD = 0 -> scale floor
    det.counts["usage"][w0 + 1] = [10, 1]  # a clean window breaks the streak
    det.counts["usage"][w0 + 2] = [10, 6]
    t = datetime.fromtimestamp((w0 + 3) * 900, UTC)
    for w in range(w0, w0 + 3):
        det._evaluate("usage", w, t)
    assert det.episodes["usage"].streak == 1 and not det.episodes["usage"].fired


def test_dataset_names_are_whitelisted(use_root):
    for bad in ("../etc", "demo/../../x", "bench/a b", "/abs", "other/F2"):
        with pytest.raises(ValueError):
            service.resolve_dataset(bad)
    with pytest.raises(FileNotFoundError):
        service.resolve_dataset("demo/missing")


def test_endpoints(use_root, monkeypatch):
    c = TestClient(app)
    assert c.post("/api/v1/replay", json={"dataset": "../x"}).status_code == 422
    assert c.post("/api/v1/replay", json={"dataset": "demo/nope"}).status_code == 404
    r = c.post("/api/v1/replay", json={"dataset": "demo/F2"})
    assert r.status_code == 200 and r.json()["state"] == "done"
    alerts = c.get("/api/v1/alerts").json()
    assert alerts and all(schemas.Alert.model_validate(a) for a in alerts)
    assert c.get("/api/v1/alerts", params={"state": "closed"}).json() == []
    clusters = c.get("/api/v1/complaint-clusters").json()
    assert clusters and all(schemas.ComplaintCluster.model_validate(x) for x in clusters)

    from app.immune import api as immune_api

    monkeypatch.setattr(immune_api, "settings", replace(immune_api.settings, mock=True))
    assert c.get("/api/v1/alerts").json()[0]["alert_id"] == "ALR-0142"  # fixture for WS5


def test_detection_reads_only_scenario_files():
    """The detector opens only files a monitor may see; never ground truth or labels."""
    import inspect

    from app.immune import ingest, reference

    src = inspect.getsource(ingest) + inspect.getsource(reference)
    assert "ground_truth" not in src and "ticket_labels" not in src


def test_reference_loads_announced_changes(use_root):
    ref = load_reference(service.resolve_dataset("demo/normal"))
    changed = [s for s, h in ref.prices.items() if len(h) > 1]
    assert changed
    sku = changed[0]
    (_, p0), (t1, p1) = ref.prices[sku][0], ref.prices[sku][-1]
    assert ref.price_at(sku, t1 - timedelta(seconds=1)) == p0 and ref.price_at(sku, t1) == p1


def test_signal_summaries_are_persian_for_every_metric():
    """Issue #23: a Persian-speaking reviewer must not see the oracle's English notes in the alert card."""
    import re

    from app.immune.detector import METRICS, SIGNAL_FA

    assert set(SIGNAL_FA) == set(METRICS)
    for text in SIGNAL_FA.values():
        assert not re.search(r"[A-Za-z]{3,}", text.replace("oracle", "")), text


def test_monitor_series_hourly_with_band(use_root):
    """Issue #25: the monitor chart reads measured hourly rates and a code-computed band, never invented points."""
    from fastapi.testclient import TestClient

    from app.immune import service as svc
    from app.main import app

    c = TestClient(app)
    svc._STATE.update(dataset=None, result=None)
    assert c.get("/api/v1/monitor/series").status_code == 404
    assert c.post("/api/v1/replay", json={"dataset": "demo/F2"}).status_code == 200
    s = c.get("/api/v1/monitor/series", params={"metric": "usage"}).json()
    pts = s["points"]
    assert s["metric"] == "usage" and len(pts) > 24 * 20
    assert sum(p["mismatches"] for p in pts) == sum(b for _, b in svc.current().window_rates["usage"].values())
    for p in pts:
        assert p["rate_bp"] is None or 0 <= p["rate_bp"] <= 10000
        if p["baseline_upper_bp"] is not None:
            assert p["baseline_upper_bp"] >= p["baseline_median_bp"]
    assert pts[0]["baseline_median_bp"] is None  # no history on day one
    assert any(p["rate_bp"] and p["baseline_upper_bp"] is not None and p["rate_bp"] > p["baseline_upper_bp"] for p in pts)  # the fault
    assert c.get("/api/v1/monitor/series", params={"metric": "nope"}).status_code == 422
