"""Reference data the deterministic check needs: catalog (with announced changes), campaigns,
domestic-service eligibility and the price band. Read from the scenario directory."""

from __future__ import annotations

import bisect
import json
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from app import schemas

from .ingest import read_jsonl


@dataclass
class Reference:
    items: dict[str, schemas.CatalogItem] = field(default_factory=dict)
    # sku -> sorted [(effective_at, price_irr)] ; catalog.jsonl rows count as effective from the beginning
    prices: dict[str, list[tuple[datetime, int]]] = field(default_factory=dict)
    campaign_of: dict[str, str] = field(default_factory=dict)
    first_purchase_bp: dict[str, int] = field(default_factory=dict)
    services: dict[str, schemas.DomesticService] = field(default_factory=dict)
    band: schemas.TariffBand | None = None

    def price_at(self, sku: str, at: datetime) -> int | None:
        hist = self.prices.get(sku)
        if not hist:
            return None
        i = bisect.bisect_right([t for t, _ in hist], at) - 1
        return hist[i][1] if i >= 0 else None

    def price_per_mb(self, sku: str, at: datetime) -> tuple[int, int] | None:
        """(price_irr, data_mb) of the bundle at that time, for valuing data in rials."""
        item, price = self.items.get(sku), self.price_at(sku, at)
        if item is None or price is None or not item.data_mb:
            return None
        return price, item.data_mb


_EPOCH = datetime.fromisoformat("1900-01-01T00:00:00+00:00")


def load_reference(scenario_dir: Path) -> Reference:
    ref = Reference()
    for row in read_jsonl(scenario_dir / "catalog.jsonl"):
        it = schemas.CatalogItem.model_validate(row)
        ref.items[it.sku] = it
        ref.prices.setdefault(it.sku, []).append((_EPOCH, it.price_irr))
    for row in read_jsonl(scenario_dir / "catalog_changes.jsonl"):
        it = schemas.CatalogItem.model_validate(row["item"])
        at = datetime.fromisoformat(row["effective_at"])
        ref.items.setdefault(it.sku, it)
        ref.prices.setdefault(it.sku, []).append((at, it.price_irr))
    for hist in ref.prices.values():
        hist.sort()
    camp_path = scenario_dir / "campaigns.json"
    if camp_path.exists():
        for c in json.loads(camp_path.read_text(encoding="utf-8")):
            ref.first_purchase_bp[c["campaign_id"]] = int(c.get("first_purchase_discount_bp") or 0)
            for sku in c["skus"]:
                ref.campaign_of[sku] = c["campaign_id"]
    for row in read_jsonl(scenario_dir / "domestic_services.jsonl"):
        s = schemas.DomesticService.model_validate(row)
        ref.services[s.service_id] = s
    bands = read_jsonl(scenario_dir / "tariff_bands.jsonl")
    if bands:
        ref.band = schemas.TariffBand.model_validate(bands[0])
    return ref
