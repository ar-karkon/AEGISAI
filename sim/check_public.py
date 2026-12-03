"""Checks on the public CSVs in data/public/ (WS4, docs/ROADMAP.md لر-۴ and لر-۸).

Every row must name its source and the date it was retrieved; every price is a whole number
(toman or rial, never a fraction); the derived columns agree with the base price; and
data/DATA_CARD.md states the real row count of each file. Run:

    python -m sim.check_public            # problems + primary-source coverage, exit 1 on a problem

This module only reads. It never changes a price and it does not import sim/oracle.py or sim/sut/.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
PUBLIC = REPO / "data" / "public"
DATA_CARD = REPO / "data" / "DATA_CARD.md"

CATALOG = "catalog_public_1405-08.csv"
IRANCELL = "irancell_tariff_change_1405-08-01.csv"

# file -> (source column, retrieval-date column, other date columns)
DATE_AND_SOURCE: dict[str, tuple[str, str, tuple[str, ...]]] = {
    CATALOG: ("source_url", "retrieved", ("published",)),
    IRANCELL: ("source_url", "retrieved", ()),
    "tariff_rules_public.csv": ("source_url", "retrieved", ("effective",)),
    "incidents_public.csv": ("source", "retrieved", ("date",)),
}

# price columns: every non-empty cell is a positive whole number
PRICE_COLUMNS: dict[str, tuple[str, ...]] = {
    CATALOG: ("price_toman_incl_vat", "price_toman_excl_vat", "price_per_gb_toman_incl_vat"),
    IRANCELL: ("price_rial_before_1405_08_01", "price_rial_from_1405_08_01", "price_per_gb_rial"),
}

VAT_BP = 1000  # TR-07: 10% VAT, data/public/tariff_rules_public.csv
JALALI_DATE = re.compile(r"^1[34]\d\d-(0[1-9]|1[0-2])-(0[1-9]|[12]\d|3[01])$")
# a rule/incident date may be partial (year or year-month), Jalali or Gregorian, or "—" when the source gives none
LOOSE_DATE = re.compile(r"^(—|(1[34]|20)\d\d(-(0[1-9]|1[0-2])(-(0[1-9]|[12]\d|3[01]))?)?)$")
URL = re.compile(r"^https?://\S+$")
DERIVED = "(مشتق‌شده)"  # a value computed from other rows; the note column says from which


def read(name: str, directory: Path = PUBLIC) -> list[dict[str, str]]:
    with open(directory / name, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _is_whole(s: str) -> bool:
    return s.isascii() and s.isdigit() and int(s) > 0


def check_sources_and_dates(directory: Path = PUBLIC) -> list[str]:
    problems = []
    for name, (src, retrieved, others) in DATE_AND_SOURCE.items():
        rows = read(name, directory)
        if not rows:
            problems.append(f"{name}: no rows")
            continue
        for col in (src, retrieved, *others):
            if col not in rows[0]:
                problems.append(f"{name}: missing column {col!r}")
        if any(p.startswith(f"{name}: missing column") for p in problems):
            continue
        for n, r in enumerate(rows, start=2):  # line 1 is the header
            s = r[src].strip()
            if not s:
                problems.append(f"{name}:{n}: empty {src}")
            elif src == "source_url" and not (URL.match(s) or s == DERIVED):
                problems.append(f"{name}:{n}: {src} is not a URL: {s!r}")
            if not JALALI_DATE.match(r[retrieved].strip()):
                problems.append(f"{name}:{n}: {retrieved} must be a Jalali date YYYY-MM-DD, got {r[retrieved]!r}")
            for col in others:
                if not LOOSE_DATE.match(r[col].strip()):
                    problems.append(f"{name}:{n}: {col} is not a date: {r[col]!r}")
    return problems


def check_prices(directory: Path = PUBLIC) -> list[str]:
    problems = []
    for name, cols in PRICE_COLUMNS.items():
        for n, r in enumerate(read(name, directory), start=2):
            for col in cols:
                v = r[col].strip()
                if not v:
                    if _empty_allowed(name, col, r):
                        continue
                    problems.append(f"{name}:{n}: empty {col}")
                elif not _is_whole(v):
                    problems.append(f"{name}:{n}: {col} must be a positive whole number, got {v!r}")
    return problems


def _empty_allowed(name: str, col: str, r: dict[str, str]) -> bool:
    if name == CATALOG and col == "price_per_gb_toman_incl_vat":
        return r["kind"] == "special"  # night/combo packs have no comparable per-GB price
    if name == IRANCELL and col == "price_rial_before_1405_08_01":
        return r["change_pct"].strip() == "new"  # package introduced on 1405-08-01
    return False


def check_catalog_consistency(directory: Path = PUBLIC) -> list[str]:
    """incl. VAT = excl. x 1.1 (±1 toman of rounding); per-GB = incl. / GB (±0.1%)."""
    problems = []
    for n, r in enumerate(read(CATALOG, directory), start=2):
        if not (_is_whole(r["price_toman_incl_vat"]) and _is_whole(r["price_toman_excl_vat"])):
            continue  # reported by check_prices
        incl, excl = int(r["price_toman_incl_vat"]), int(r["price_toman_excl_vat"])
        if abs(incl * 10000 - excl * (10000 + VAT_BP)) > 10000:
            problems.append(f"{CATALOG}:{n}: incl. VAT {incl} != excl. {excl} x 1.1")
        gb, per_gb = r["data_gb"].strip(), r["price_per_gb_toman_incl_vat"].strip()
        if r["kind"] == "standard" and gb and _is_whole(per_gb) and abs(incl / float(gb) - int(per_gb)) > int(per_gb) / 1000:
            problems.append(f"{CATALOG}:{n}: per-GB {per_gb} != {incl} / {gb}")
    return problems


def irancell_cross_check(directory: Path = PUBLIC) -> tuple[int, list[str]]:
    """Standard Irancell catalog rows against the operator's own 1405-08-01 table (rials excl. VAT).

    Returns (rows matched, problems). A row with no (days, GB) entry in the table is not compared.
    """
    table = {(r["days"].strip(), round(float(r["data_gb"]), 2)): int(r["price_rial_from_1405_08_01"]) for r in read(IRANCELL, directory)}
    matched, problems = 0, []
    for n, r in enumerate(read(CATALOG, directory), start=2):
        if r["operator"] != "ایرانسل" or r["kind"] != "standard" or not r["data_gb"].strip():
            continue
        key = (r["days"].strip(), round(float(r["data_gb"]), 2))
        if key not in table:
            continue
        if table[key] == int(r["price_toman_excl_vat"]) * 10:
            matched += 1
        else:
            problems.append(f"{CATALOG}:{n}: Irancell {key} is {int(r['price_toman_excl_vat']) * 10} rials, official table says {table[key]}")
    return matched, problems


_FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")


def data_card_counts(card: Path = DATA_CARD) -> dict[str, int]:
    """Row counts the data card states, from its '| `file.csv` | N |' table lines (Persian or ASCII digits)."""
    out = {}
    for line in card.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\|\s*`([^`]+\.csv)`\s*\|\s*([0-9۰-۹]+)\s*\|", line)
        if m:
            out[m.group(1)] = int(m.group(2).translate(_FA))
    return out


def check_data_card(directory: Path = PUBLIC, card: Path = DATA_CARD) -> list[str]:
    stated = data_card_counts(card)
    problems = []
    for path in sorted(directory.glob("*.csv")):
        real = len(read(path.name, directory))
        if path.name not in stated:
            problems.append(f"DATA_CARD.md: no row for {path.name} ({real} rows)")
        elif stated[path.name] != real:
            problems.append(f"DATA_CARD.md: {path.name} stated {stated[path.name]} rows, file has {real}")
    for name in stated.keys() - {p.name for p in directory.glob("*.csv")}:
        problems.append(f"DATA_CARD.md: lists {name}, which is not in data/public/")
    return problems


# documented synthetic numbers allowed in tracked files (tests of the phone-number filter), see DATA_CARD.md
SYNTHETIC_PHONES = frozenset({"09120000000"})
_DIGIT_RUN = re.compile(r"(\+98)?[0-9۰-۹]+")
_MOBILE = re.compile(r"(\+989|09)\d{9}")


def find_phone_numbers(paths: list[Path]) -> list[str]:
    """Iranian mobile numbers (ASCII or Persian digits) in the given files, except SYNTHETIC_PHONES.

    A digit run that holds a whole digit alphabet ("0123456789", a translation table) is not a number.
    """
    hits = []
    for path in paths:
        try:
            text = path.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for no, line in enumerate(text.splitlines(), start=1):
            for m in _DIGIT_RUN.finditer(line):
                run = m.group(0).translate(_FA)
                if "0123456789" in run:
                    continue
                for p in _MOBILE.finditer(run):
                    num = p.group(0).replace("+98", "0")
                    if num not in SYNTHETIC_PHONES:
                        hits.append(f"{path.relative_to(REPO) if path.is_relative_to(REPO) else path}:{no}: {num}")
    return hits


def primary_coverage(directory: Path = PUBLIC) -> dict[str, tuple[int, int]]:
    """operator -> (rows with a primary source, rows). Primary = source_type starts with 'primary'."""
    total, primary = Counter(), Counter()
    for r in read(CATALOG, directory):
        total[r["operator"]] += 1
        primary[r["operator"]] += r["source_type"].strip().startswith("primary")
    return {op: (primary[op], total[op]) for op in total}


def all_problems(directory: Path = PUBLIC, card: Path = DATA_CARD) -> list[str]:
    return (check_sources_and_dates(directory) + check_prices(directory) + check_catalog_consistency(directory)
            + irancell_cross_check(directory)[1] + check_data_card(directory, card))


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    problems = all_problems()
    for p in problems:
        print(p)
    matched, _ = irancell_cross_check()
    cov = primary_coverage()
    have, rows = sum(p for p, _ in cov.values()), sum(t for _, t in cov.values())
    print(f"irancell standard rows matching the official 1405-08-01 table: {matched}")
    for op, (p, t) in sorted(cov.items()):
        print(f"primary source {op}: {p}/{t}")
    print(f"primary source total: {have}/{rows} ({have * 100 // rows}%)")
    print("ok" if not problems else f"{len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
