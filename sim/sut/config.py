"""Tariff configuration of the simulated sales system, loaded from data/public/.

The SUT's own loader — deliberately separate from sim/oracle.py. Like an operator, the SUT stores
the go-live moment of the 1405-08-01 announcement as a configured timestamp rather than computing
it from the Jalali date (the oracle does the calendar conversion itself; the two must agree).
"""

from __future__ import annotations

import csv
from datetime import UTC, datetime
from functools import cache
from pathlib import Path

PUBLIC = Path(__file__).resolve().parents[2] / "data" / "public"

# 1405-08-01 00:00 Asia/Tehran (UTC+03:30) — effective date of TR-01/TR-02 and the Irancell table
TARIFF_EFFECTIVE_AT = datetime(2026, 10, 22, 20, 30, tzinfo=UTC)
DEFAULT_SALE_AT = datetime(2026, 12, 10, 8, 30, tzinfo=UTC)  # rehearsal launch moment when the caller gives none

# rule id in tariff_rules_public.csv -> service group in the SUT registry
_RATIO_ROWS = {"TR-01": "messenger", "TR-02": "site"}


def _rows(name: str) -> list[dict[str, str]]:
    with open(PUBLIC / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


@cache
def domestic_ratios() -> dict[str, str]:
    return {_RATIO_ROWS[r["rule_id"]]: r["value"].strip() for r in _rows("tariff_rules_public.csv") if r["rule_id"] in _RATIO_ROWS}


@cache
def tariff_changes() -> dict[tuple[str, int, int, int], int]:
    """(operator, days, data_mb, price before) -> price from 1405-08-01, rials excl. VAT."""
    table = {}
    for r in _rows("irancell_tariff_change_1405-08-01.csv"):
        if not r["price_rial_before_1405_08_01"].strip():
            continue  # bundles new on that date have no previous price
        mb = round(float(r["data_gb"]) * 1024)
        table[(r["operator"], int(r["days"]), mb, int(r["price_rial_before_1405_08_01"]))] = int(r["price_rial_from_1405_08_01"])
    return table
