import json
import random
import re
from datetime import date, datetime
from pathlib import Path

import pytest
from sim import generate as g
from sim.tickets import CATEGORIES, fill, load_templates

from app import schemas

REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def small(monkeypatch):
    monkeypatch.setitem(g.P, "subscribers", 300)


@pytest.fixture
def templates(tmp_path):
    d = tmp_path / "tpl"
    d.mkdir()
    for cat in CATEGORIES:  # test-only placeholder text; real templates are written by a human
        (d / f"{cat}.txt").write_text(f"# test\nقالب آزمایشی {cat} {{package}} {{amount_toman}} {{date_fa}} {{service}}\n", encoding="utf-8")
    return load_templates(d)


def _read(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def _dt(s: str) -> datetime:
    return datetime.fromisoformat(s)


def test_jalali_anchors():
    assert g.jalali_1405(date(2026, 3, 21)) == (1405, 1, 1)
    assert g.jalali_1405(date(2026, 10, 23)) == (1405, 8, 1)
    assert g.jalali_1405(date(2026, 12, 1)) == (1405, 9, 10)
    assert g.date_fa(g.P["window_start_local"]) == "۱۰ آبان"


def test_deterministic(tmp_path, templates):
    for run in ("a", "b"):
        g.generate_scenario(42, "F2", tmp_path / run, templates)
    for f in ("catalog.jsonl", "catalog_changes.jsonl", "campaigns.json", "domestic_services.jsonl", "events.jsonl",
              "tickets.jsonl", "manifest.json"):
        assert (tmp_path / "a" / f).read_bytes() == (tmp_path / "b" / f).read_bytes(), f


def test_seed_changes_output(tmp_path, templates):
    g.generate_scenario(42, None, tmp_path / "a", templates)
    g.generate_scenario(43, None, tmp_path / "b", templates)
    assert (tmp_path / "a" / "events.jsonl").read_bytes() != (tmp_path / "b" / "events.jsonl").read_bytes()


def test_outputs_match_contracts_and_feed_order(tmp_path, templates):
    g.generate_scenario(42, None, tmp_path, templates)
    events = _read(tmp_path / "events.jsonl")
    for e in events:
        schemas.Event.model_validate(e)
        assert _dt(e["ingested_at"]) >= _dt(e["occurred_at"])
        assert e["subscriber_id"].startswith("SUB-")
    assert [e["ingested_at"] for e in events] == sorted(e["ingested_at"] for e in events)
    for t in _read(tmp_path / "tickets.jsonl"):
        schemas.Ticket.model_validate(t)
    for c in _read(tmp_path / "catalog.jsonl"):
        schemas.CatalogItem.model_validate(c)
    for s in _read(tmp_path / "domestic_services.jsonl"):
        schemas.DomesticService.model_validate(s)
    manifest = json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["catalog_items"] == 200
    assert "family" not in json.dumps(manifest) and "F2" not in json.dumps(manifest)


def test_prices_come_from_public_catalog(tmp_path, templates):
    g.generate_scenario(42, None, tmp_path, templates)
    pub = {(r["operator"], r["days"], r["price_toman_excl_vat"]) for r in g._read_csv("catalog_public_1405-08.csv")}
    for c in _read(tmp_path / "catalog.jsonl"):
        if c["sku"].startswith("PUB-"):
            assert (c["operator"], str(c["days"]), str(c["price_irr"] // 10)) in pub


def test_normal_has_no_affected_events_and_prices_in_band(tmp_path, templates):
    truth, _ = g.generate_scenario(42, None, tmp_path, templates)
    assert truth["affected_events"] == 0
    band = _read(tmp_path / "tariff_bands.jsonl")[0]
    items = _read(tmp_path / "catalog.jsonl") + [c["item"] for c in _read(tmp_path / "catalog_changes.jsonl")]
    for c in items:
        if c["kind"] == "standard" and c["data_mb"]:
            assert band["floor_per_gb_irr"] <= c["price_irr"] * 1024 // c["data_mb"] <= band["ceiling_per_gb_irr"], c["sku"]


@pytest.mark.parametrize("family", g.FAMILIES)
def test_each_fault_leaves_a_trace(tmp_path, templates, family):
    truth, _ = g.generate_scenario(42, family, tmp_path, templates)
    assert truth["family"] == family and truth["affected_events"] > 0 and truth["impact_irr"] > 0
    assert truth["first_affected_at"] >= truth["fault_start"]
    assert not (tmp_path / "ground_truth.jsonl").exists()


def test_f1_price_misses_a_zero(tmp_path, templates):
    g.generate_scenario(42, "F1", tmp_path, templates)
    band = _read(tmp_path / "tariff_bands.jsonl")[0]
    launch = next(c["item"] for c in _read(tmp_path / "catalog_changes.jsonl") if c["change"] == "launch")
    assert launch["price_irr"] * 1024 // launch["data_mb"] < band["floor_per_gb_irr"]


def test_f2_new_service_unregistered_and_charged_full(tmp_path, templates):
    g.generate_scenario(42, "F2", tmp_path, templates)
    reg = {s["service_id"]: s for s in _read(tmp_path / "domestic_services.jsonl")}
    assert reg["DS-MSG-NEW"]["registered_at"] is None and reg["DS-MSG-NEW"]["rate_ratio"] == "1/3"
    new = [e for e in _read(tmp_path / "events.jsonl") if e.get("service_id") == "DS-MSG-NEW"]
    assert new and all(e["charged_mb"] == e["volume_mb"] for e in new)
    msg = [e for e in _read(tmp_path / "events.jsonl") if e.get("service_id") == "DS-MSG-A"]
    assert all(e["charged_mb"] == -(-e["volume_mb"] // 3) for e in msg)


def test_f4_duplicate_callbacks_share_payment_id(tmp_path, templates):
    g.generate_scenario(42, "F4", tmp_path, templates)
    seen: dict[str, set] = {}
    for e in _read(tmp_path / "events.jsonl"):
        if e["kind"] == "payment_callback":
            seen.setdefault(e["payment_id"], set()).add(e["event_id"])
    assert any(len(ids) == 2 for ids in seen.values())


def test_fault_tickets_follow_the_fault(tmp_path, templates):
    _, labels = g.generate_scenario(42, "F4", tmp_path, templates)
    assert any(lab["from_fault"] and lab["category"] == "double_charge" for lab in labels)
    for t in _read(tmp_path / "tickets.jsonl"):
        assert "ground" not in t and "category" not in t


def test_no_templates_means_no_tickets(tmp_path):
    g.generate_scenario(42, None, tmp_path, {})
    assert not (tmp_path / "tickets.jsonl").exists()
    assert "missing ticket templates" in json.loads((tmp_path / "manifest.json").read_text(encoding="utf-8"))["tickets_note"]


def test_template_loader_rejects_bad_lines(tmp_path):
    (tmp_path / "coverage.txt").write_text("سلام {phone}\n", encoding="utf-8")
    with pytest.raises(ValueError, match="unknown placeholder"):
        load_templates(tmp_path)
    (tmp_path / "coverage.txt").write_text("شماره من ۰۹۱۲۰۰۰۰۰۰۰ است\n", encoding="utf-8")
    with pytest.raises(ValueError, match="phone"):
        load_templates(tmp_path)


def test_fill_only_whitelisted(templates):
    text = fill(random.Random(1), templates, "coverage", {"package": "بسته", "amount_toman": "۱۰"})
    assert "بسته" in text and "{" not in text


def test_bench_dirs_are_opaque(tmp_path, templates, monkeypatch):
    monkeypatch.setattr(g, "BENCH_SEEDS", (42,))
    truth = g.generate_bench(tmp_path, templates)
    assert {r["family"] for r in truth} == {None, *g.FAMILIES}
    dirs = sorted(p.name for p in (tmp_path / "bench").iterdir() if p.is_dir())
    assert all(re.fullmatch(r"S\d\d", d) for d in dirs)
    assert (tmp_path / "bench" / "ground_truth.jsonl").exists()


def test_detection_code_never_reads_ground_truth():
    """ground_truth / ticket labels / blind set are for bench/ only (CLAUDE.md)."""
    offenders = []
    for path in (REPO / "api" / "app").rglob("*.py"):
        text = path.read_text(encoding="utf-8")
        if re.search(r"ground_truth|ticket_labels|data/blind", text):
            offenders.append(str(path.relative_to(REPO)))
    assert offenders == []


def test_subscribers_option_scales_and_default_is_unchanged(tmp_path, monkeypatch):
    monkeypatch.setitem(g.P, "subscribers", 300)  # stands in for the default; main() leaves it as is
    g.main(["--out", str(tmp_path / "default")])
    g.main(["--out", str(tmp_path / "explicit"), "--subscribers", "300"])
    for f in ("events.jsonl", "catalog.jsonl", "manifest.json"):
        assert (tmp_path / "default/demo/normal" / f).read_bytes() == (tmp_path / "explicit/demo/normal" / f).read_bytes(), f
    g.main(["--out", str(tmp_path / "small"), "--subscribers", "100"])
    small = json.loads((tmp_path / "small/demo/normal/manifest.json").read_text(encoding="utf-8"))
    default = json.loads((tmp_path / "default/demo/normal/manifest.json").read_text(encoding="utf-8"))
    assert small["subscribers"] == 100 and default["subscribers"] == 300 and small["events"] < default["events"]
    with pytest.raises(SystemExit):
        g.main(["--out", str(tmp_path / "bad"), "--subscribers", "0"])
