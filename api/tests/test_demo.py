"""WS3: `make demo` — loading a generated scenario, reset, seeder hooks (real Postgres via the `pg` fixture)."""

from __future__ import annotations

import json
import sys
import types
from datetime import datetime
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app import audit, demo, models
from app.db import get_session

T0 = "2026-10-31T20:30:00Z"


def _item(sku: str, price: int, version: int = 1, channel: str | None = None) -> dict:
    return {"sku": sku, "operator": "همراه اول", "name_fa": "بسته آزمایشی", "data_mb": 1024, "days": 30,
            "price_irr": price, "channel": channel, "kind": "standard", "version": version}


def _event(eid: str, minute: int) -> dict:
    t = f"2026-11-01T10:{minute:02d}:00Z"
    return {"event_id": eid, "kind": "purchase", "subscriber_id": "S-1", "sku": "A", "channel": "app",
            "charged_irr": 1000, "occurred_at": t, "ingested_at": t}


def _write(d: Path, name: str, rows: list) -> None:
    (d / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


@pytest.fixture
def scenario(tmp_path: Path) -> Path:
    d = tmp_path / "F2"
    d.mkdir()
    (d / "manifest.json").write_text(json.dumps({"window_start": T0}), encoding="utf-8")
    _write(d, "catalog.jsonl", [_item("A", 1000), _item("B", 2000, channel="app")])
    _write(d, "catalog_changes.jsonl", [
        {"effective_at": "2026-11-12T10:15:00Z", "change": "price", "item": _item("A", 1500, version=2)},
        {"effective_at": "2026-11-05T00:00:00Z", "change": "launch", "item": _item("C", 3000)},
    ])
    _write(d, "tariff_bands.jsonl", [{"band_id": "BAND-1", "floor_per_gb_irr": 10, "ceiling_per_gb_irr": 99}])
    _write(d, "domestic_services.jsonl", [
        {"service_id": "DS-1", "name_fa": "الف", "rate_ratio": "1/3", "registered_at": T0},
        {"service_id": "DS-2", "name_fa": "ب", "rate_ratio": "1/3", "registered_at": None},
    ])
    _write(d, "events.jsonl", [_event("E1", 1), _event("E2", 2), _event("E1", 1)])  # E1 re-sent
    _write(d, "tickets.jsonl", [{"ticket_id": "T1", "text_fa": "حجم داخلی کسر شد", "created_at": T0}])
    return d


def test_load_scenario(pg, scenario):
    with get_session() as s:
        counts = demo.load_scenario(s, scenario, "demo/F2")
    assert counts == {"catalog_versions": 2, "catalog_items": 4, "events": 2, "duplicates_dropped": 1, "tickets": 1}
    with get_session() as s:
        a = s.scalars(select(models.CatalogItem).where(models.CatalogItem.sku == "A")
                      .order_by(models.CatalogItem.valid_from)).all()
        assert [(r.price_irr, r.version) for r in a] == [(1000, 1), (1500, 2)]
        assert a[0].valid_to == a[1].valid_from == datetime.fromisoformat("2026-11-12T10:15:00Z")
        assert a[1].valid_to is None
        assert s.get(models.DomesticService, ("demo/F2", "DS-2")).registered_at is None
        assert s.get(models.Event, ("demo/F2", "E2")).to_schema().charged_irr == 1000
        assert s.get(models.Ticket, ("demo/F2", "T1")).embedding is None


def test_load_rejects_contract_violations(pg, scenario):
    _write(scenario, "events.jsonl", [_event("E1", 1) | {"charged_irr": 10.5}])  # money must be int rials
    with pytest.raises(ValueError), get_session() as s:
        demo.load_scenario(s, scenario, "demo/F2")


def test_reset_wipes_loads_and_audits(pg, scenario, monkeypatch):
    monkeypatch.setattr(demo, "regenerate", lambda seed: scenario.parent)
    monkeypatch.setattr(demo, "DEMO_SEEDERS", {"tests.fake_seeder": "test seeder", "app.not_built_seed": "later"})
    fake = types.ModuleType("tests.fake_seeder")
    fake.seed = lambda s: s.add(models.Document(id="DOC-T", title="t", sha256="0" * 64)) or "1 document"
    monkeypatch.setitem(sys.modules, "tests.fake_seeder", fake)

    audit.write("human:x", "ruleset.lock", "OLD")
    with get_session() as s:
        s.add(models.JobRow(job_id="old", type="x"))

    summary = demo.reset(seed=42)
    assert summary["datasets"]["demo/F2"]["events"] == 2
    assert summary["seeders"] == {"tests.fake_seeder": "1 document", "app.not_built_seed": "not built yet (later)"}
    with get_session() as s:
        assert s.get(models.JobRow, "old") is None
        assert s.scalar(select(func.count()).select_from(models.Document)) == 1
    entries = audit.recent()
    assert [e.action for e in entries] == ["demo.reset"] and entries[0].prev_hash == audit.GENESIS
    st = demo.status()
    assert st["events_by_dataset"] == {"demo/F2": 2} and st["audit_chain_ok"] is True


def test_reset_is_repeatable(pg, scenario, monkeypatch):
    monkeypatch.setattr(demo, "regenerate", lambda seed: scenario.parent)
    monkeypatch.setattr(demo, "DEMO_SEEDERS", {})
    first = demo.reset(seed=42)["datasets"]
    assert demo.reset(seed=42)["datasets"] == first
    assert demo.status()["tables"]["events"] == 2


def test_cli_refuses_without_yes(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False)
    with pytest.raises(SystemExit, match="--yes"):
        demo.main(["reset"])
