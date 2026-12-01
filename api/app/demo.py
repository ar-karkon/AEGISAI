"""Reset everything to the demo start state. Owner: WS3. `make demo`.

    python -m app.demo reset --yes      # wipe DB + regenerate demo data (seed 42) + load + run seeders
    python -m app.demo status           # what is loaded now

`reset`, in order:
1. deletes data/generated/demo and the fault panel's injected scenarios (data/generated/faults*);
   bench/ and blind/ are left alone,
2. regenerates the demo scenarios with sim/generate.py (normal + F1..F5, deterministic for a seed),
3. empties every application table (TRUNCATE; the audit chain starts again from GENESIS),
4. loads each scenario's catalog (with its price changes as versions), tariff bands, domestic registry,
   events (re-sent duplicates dropped) and tickets as dataset "demo/<scenario>",
5. runs the demo seeders other workstreams register in DEMO_SEEDERS (sample circular, approved
   ruleset, initial test memory); a module that does not exist yet is skipped and reported,
6. writes one audit entry "demo.reset" with what was loaded.

Nothing is invented here: every row comes from the generator or from an owner's seeder.
In-memory state of a running API (last replay, rehearsal reports) is cleared by restarting it;
`make demo` does that.
"""

from __future__ import annotations

import argparse
import importlib
import json
import shutil
import sys
import time
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path
from typing import Any

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from . import audit, models, schemas
from .db import get_session
from .settings import settings

REPO = Path(__file__).resolve().parents[2]
DEMO_PREFIX = "demo/"

# module -> what it seeds. Each exposes `seed(session) -> str` (a one-line summary). Owners add theirs.
DEMO_SEEDERS = {
    "app.memory.demo_circular": "WS2: sample circular CIRC-1405-07 (document + clauses)",  # before WS1: rulesets → documents
    "app.rehearsal.demo_seed": "WS1: approved demo ruleset RS-07-DEMO",
    "app.memory.demo_seed": "WS2: initial test memory",
}


def data_root() -> Path:
    from .immune import service  # same data dir the monitor reads (AEGIS_DATA_DIR)

    return service.DATA_ROOT


def _generator():
    try:
        from sim import generate
    except ImportError:  # running from api/: the repo root (or /srv in the container) holds sim/
        sys.path.insert(0, str(REPO))
        from sim import generate
    return generate


# ---------------------------------------------------------------- files

def regenerate(seed: int) -> Path:
    gen_dir = data_root() / "generated"
    for sub in ("demo", "faults", "faults_hidden"):
        shutil.rmtree(gen_dir / sub, ignore_errors=True)
    g = _generator()
    templates = g.load_templates()
    g.generate_demo(seed, gen_dir, templates)
    return gen_dir / "demo"


def _jsonl(path: Path) -> Iterable[str]:
    if not path.exists():
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            if line.strip():
                yield line


# ---------------------------------------------------------------- database

def wipe(s: Session) -> None:
    tables = ", ".join(t.name for t in models.Base.metadata.sorted_tables)
    s.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))


def _copy(s: Session, table: str, columns: list[str], rows: Iterable[tuple]) -> int:
    """Bulk insert with COPY inside the session's transaction."""
    n = 0
    cur = s.connection().connection.driver_connection.cursor()
    with cur.copy(f"COPY {table} ({', '.join(columns)}) FROM STDIN") as cp:
        for row in rows:
            cp.write_row(row)
            n += 1
    return n


def load_scenario(s: Session, scenario_dir: Path, dataset: str) -> dict[str, int]:
    """Load one generated scenario directory. Every record is validated against app/schemas.py first."""
    manifest = json.loads((scenario_dir / "manifest.json").read_text(encoding="utf-8"))
    window_start = datetime.fromisoformat(manifest["window_start"])
    counts: dict[str, int] = {}

    # catalog: items at window start, then each published change as a new version
    open_rows: dict[tuple[str, str | None], models.CatalogItem] = {}

    def add_item(item: schemas.CatalogItem, valid_from: datetime) -> None:
        key = (item.sku, item.channel.value if item.channel else None)
        if (prev := open_rows.get(key)) is not None:
            prev.valid_to = valid_from
        row = models.CatalogItem(dataset=dataset, valid_from=valid_from, **item.model_dump(mode="json"))
        s.add(row)
        open_rows[key] = row

    for line in _jsonl(scenario_dir / "catalog.jsonl"):
        add_item(schemas.CatalogItem.model_validate_json(line), window_start)
    changes = sorted((json.loads(line) for line in _jsonl(scenario_dir / "catalog_changes.jsonl")),
                     key=lambda c: (c["effective_at"], c["item"]["sku"]))
    for c in changes:
        add_item(schemas.CatalogItem.model_validate(c["item"]), datetime.fromisoformat(c["effective_at"]))
    counts["catalog_versions"] = len(changes)

    for line in _jsonl(scenario_dir / "tariff_bands.jsonl"):
        s.add(models.TariffBand(dataset=dataset, **schemas.TariffBand.model_validate_json(line).model_dump()))
    for line in _jsonl(scenario_dir / "domestic_services.jsonl"):
        s.add(models.DomesticService(dataset=dataset, **schemas.DomesticService.model_validate_json(line).model_dump()))
    s.flush()
    counts["catalog_items"] = s.scalar(select(func.count()).select_from(models.CatalogItem)
                                       .where(models.CatalogItem.dataset == dataset))

    # events: the feed re-sends some records; keep the first, like ingestion does
    seen: set[str] = set()
    dups = 0

    def events() -> Iterable[tuple]:
        nonlocal dups
        for line in _jsonl(scenario_dir / "events.jsonl"):
            e = schemas.Event.model_validate_json(line)
            if e.event_id in seen:
                dups += 1
                continue
            seen.add(e.event_id)
            yield (dataset, e.event_id, e.kind, e.subscriber_id, e.sku, e.service_id, e.channel.value if e.channel else None,
                   e.volume_mb, e.charged_irr, e.charged_mb, e.occurred_at, e.ingested_at, e.payment_id)

    counts["events"] = _copy(s, "events", ["dataset", "event_id", "kind", "subscriber_id", "sku", "service_id", "channel",
                                           "volume_mb", "charged_irr", "charged_mb", "occurred_at", "ingested_at", "payment_id"],
                             events())
    counts["duplicates_dropped"] = dups

    def tickets() -> Iterable[tuple]:
        for line in _jsonl(scenario_dir / "tickets.jsonl"):
            t = schemas.Ticket.model_validate_json(line)
            yield (dataset, t.ticket_id, t.text_fa, t.campaign_id, t.created_at)

    counts["tickets"] = _copy(s, "tickets", ["dataset", "ticket_id", "text_fa", "campaign_id", "created_at"], tickets())
    return counts


def run_seeders(s: Session) -> dict[str, str]:
    out = {}
    for module, what in DEMO_SEEDERS.items():
        try:
            mod = importlib.import_module(module)
        except ModuleNotFoundError as e:
            if e.name != module:
                raise
            out[module] = f"not built yet ({what})"
            continue
        out[module] = str(mod.seed(s))
    return out


# ---------------------------------------------------------------- commands

def reset(seed: int | None = None) -> dict[str, Any]:
    seed = settings.seed if seed is None else seed
    t0 = time.perf_counter()
    demo_dir = regenerate(seed)
    scenarios = sorted(p.name for p in demo_dir.iterdir() if (p / "manifest.json").exists())
    with get_session() as s:
        wipe(s)
        loaded = {f"{DEMO_PREFIX}{sc}": load_scenario(s, demo_dir / sc, f"{DEMO_PREFIX}{sc}") for sc in scenarios}
        seeders = run_seeders(s)
        summary = {"seed": seed, "datasets": loaded, "seeders": seeders, "duration_ms": int((time.perf_counter() - t0) * 1000)}
        audit.write("system:demo", "demo.reset", "demo", summary, session=s)
    return summary


def status() -> dict[str, Any]:
    with get_session() as s:
        tables = {t.name: s.scalar(text(f"SELECT count(*) FROM {t.name}")) for t in models.Base.metadata.sorted_tables}
        datasets = dict(s.execute(select(models.Event.dataset, func.count()).group_by(models.Event.dataset)
                                  .order_by(models.Event.dataset)).all())
        last = audit.recent(1, action="demo.reset", session=s)
        chain = audit.verify(session=s)
    return {"tables": tables, "events_by_dataset": datasets, "last_reset": last[0].at.isoformat() if last else None,
            "audit_chain_ok": chain.ok, "audit_entries": chain.entries}


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="AEGIS demo state")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("reset", help="wipe the database and restore the demo start state")
    r.add_argument("--seed", type=int, default=None, help="generator seed (default AEGIS_SEED, 42)")
    r.add_argument("--yes", action="store_true", help="do not ask for confirmation")
    sub.add_parser("status", help="show what is loaded")
    args = ap.parse_args(argv)

    if args.cmd == "status":
        print(json.dumps(status(), ensure_ascii=False, indent=1))
        return
    if not args.yes:
        if not sys.stdin.isatty():
            sys.exit("refusing to wipe the database without --yes")
        if input("This deletes ALL data in the AEGIS database. Type 'reset' to continue: ").strip() != "reset":
            sys.exit("aborted")
    summary = reset(args.seed)
    for ds, c in summary["datasets"].items():
        print(f"{ds:12} events={c['events']:>6} dup_dropped={c['duplicates_dropped']:>3} tickets={c['tickets']:>5} "
              f"catalog={c['catalog_items']:>4} (+{c['catalog_versions']} changes)")
    for module, result in summary["seeders"].items():
        print(f"seed {module}: {result}")
    print(f"demo reset done in {summary['duration_ms'] / 1000:.1f}s (seed {summary['seed']})")


if __name__ == "__main__":
    main()
