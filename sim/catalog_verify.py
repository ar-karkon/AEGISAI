"""Apply a human's first-hand price check to the public catalog (WS4, docs/ROADMAP.md لر-۳).

A person reads each package's price in the operator's official app or site and writes what they saw in
data/catalog_verification.csv (one row per catalog row; leave a row's columns empty if not checked):

    seen_price_toman_incl_vat   the price shown, toman incl. VAT, ASCII or Persian digits
    source_kind                 app | site
    source_url                  the official https://… page: the package page, or for an in-app price the app's official page
    retrieved                   Jalali date of the check, YYYY-MM-DD

    python -m sim.catalog_verify                    # dry run: what would change, nothing written
    python -m sim.catalog_verify --apply            # rows whose seen price equals the catalog get a primary source
    python -m sim.catalog_verify --apply --update-prices   # also rows whose price differs: the seen price wins

Rules: a row nobody checked is never touched. A price is changed only with --update-prices and only to the
price a person saw; excl. VAT is derived with TR-07 (÷ 1.1, rounded to whole toman) and per-GB is recomputed.
Every difference is written into data/DATA_CARD.md between the catalog-verify markers.
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from sim.check_public import CATALOG, DATA_CARD, JALALI_DATE, PUBLIC, URL, primary_coverage

VERIFY = PUBLIC.parent / "catalog_verification.csv"
VERIFY_COLUMNS = ["operator", "package", "days", "catalog_price_toman_incl_vat",
                  "seen_price_toman_incl_vat", "source_kind", "source_url", "retrieved", "note"]
SOURCE_TYPE = {"app": "primary (official app)", "site": "primary (official site)"}
START, END = "<!-- catalog-verify:start -->", "<!-- catalog-verify:end -->"
_FA = str.maketrans("۰۱۲۳۴۵۶۷۸۹٬", "0123456789,")


@dataclass
class Change:
    line: int
    operator: str
    package: str
    days: str
    secondary_price: int
    seen_price: int
    source_kind: str
    source_url: str
    retrieved: str
    applied: bool = False

    @property
    def differs(self) -> bool:
        return self.seen_price != self.secondary_price


def _read_raw(path: Path) -> tuple[list[str], list[list[str]], str]:
    raw = path.read_bytes().decode("utf-8-sig")
    eol = "\r\n" if "\r\n" in raw else "\n"
    rows = list(csv.reader(io.StringIO(raw, newline="")))
    return rows[0], rows[1:], eol


def _write_raw(path: Path, header: list[str], rows: list[list[str]], eol: str) -> None:
    out = io.StringIO()
    csv.writer(out, lineterminator=eol).writerows([header, *rows])
    path.write_text(out.getvalue(), encoding="utf-8-sig", newline="")


def write_template(catalog: Path = PUBLIC / CATALOG, verify: Path = VERIFY) -> None:
    """The form a person fills in: one line per catalog row, check columns empty."""
    header, rows, _ = _read_raw(catalog)
    ix = {c: i for i, c in enumerate(header)}
    out = [[r[ix["operator"]], r[ix["package"]], r[ix["days"]], r[ix["price_toman_incl_vat"]], "", "", "", "", ""] for r in rows]
    _write_raw(verify, VERIFY_COLUMNS, out, "\n")


def _whole(s: str) -> int | None:
    s = s.strip().translate(_FA).replace(",", "")
    return int(s) if s.isdigit() and int(s) > 0 else None


def plan(catalog: Path = PUBLIC / CATALOG, verify: Path = VERIFY) -> tuple[list[Change], list[str]]:
    """Checked rows of the verification form, matched to catalog rows. Returns (changes, problems)."""
    header, rows, _ = _read_raw(catalog)
    ix = {c: i for i, c in enumerate(header)}
    by_key: dict[tuple[str, str, str], int] = {}
    for n, r in enumerate(rows):
        by_key[(r[ix["operator"]], r[ix["package"]], r[ix["days"]])] = n
    changes, problems = [], []
    with open(verify, encoding="utf-8-sig", newline="") as f:
        for no, v in enumerate(csv.DictReader(f), start=2):
            checked = [v.get(c, "").strip() for c in ("seen_price_toman_incl_vat", "source_kind", "source_url", "retrieved")]
            if not any(checked):
                continue  # not checked by a person: untouched
            where = f"{verify.name}:{no}"
            key = (v["operator"], v["package"], v["days"])
            if key not in by_key:
                problems.append(f"{where}: no catalog row {key}")
                continue
            seen = _whole(checked[0])
            if seen is None:
                problems.append(f"{where}: seen_price_toman_incl_vat must be a positive whole number, got {checked[0]!r}")
            if checked[1] not in SOURCE_TYPE:
                problems.append(f"{where}: source_kind must be one of {sorted(SOURCE_TYPE)}, got {checked[1]!r}")
            if not URL.match(checked[2]):
                problems.append(f"{where}: source_url must be the official https://… page (site, or the app's official page), got {checked[2]!r}")
            if not JALALI_DATE.match(checked[3]):
                problems.append(f"{where}: retrieved must be a Jalali date YYYY-MM-DD, got {checked[3]!r}")
            if seen is None or any(p.startswith(where) for p in problems):
                continue
            n = by_key[key]
            changes.append(Change(line=n + 2, operator=key[0], package=key[1], days=key[2],
                                  secondary_price=int(rows[n][ix["price_toman_incl_vat"]]), seen_price=seen, source_kind=checked[1],
                                  source_url=checked[2], retrieved=checked[3]))
    return changes, problems


def excl_vat(incl: int) -> int:
    """TR-07: incl. = excl. × 1.1 → excl. = incl. × 10 / 11, rounded half up to whole toman."""
    return (incl * 10 * 2 + 11) // 22


def apply(changes: list[Change], update_prices: bool, catalog: Path = PUBLIC / CATALOG) -> list[Change]:
    header, rows, eol = _read_raw(catalog)
    ix = {c: i for i, c in enumerate(header)}
    for c in changes:
        if c.differs and not update_prices:
            continue
        r = rows[c.line - 2]
        r[ix["source_url"]] = c.source_url
        r[ix["source_type"]] = SOURCE_TYPE[c.source_kind]
        r[ix["retrieved"]] = c.retrieved
        if c.differs:
            r[ix["price_toman_incl_vat"]] = str(c.seen_price)
            r[ix["price_toman_excl_vat"]] = str(excl_vat(c.seen_price))
            gb = r[ix["data_gb"]].strip()
            if r[ix["kind"]] == "standard" and gb:
                r[ix["price_per_gb_toman_incl_vat"]] = str(round(c.seen_price / float(gb)))
            r[ix["note"]] = f"price from official {c.source_kind}; secondary source said {c.secondary_price} incl. VAT"
        else:
            r[ix["note"]] = f"price confirmed in official {c.source_kind}"
        c.applied = True
    _write_raw(catalog, header, rows, eol)
    return changes


def report(changes: list[Change], coverage: dict[str, tuple[int, int]]) -> str:
    have, total = sum(p for p, _ in coverage.values()), sum(t for _, t in coverage.values())
    lines = [START, "", "### تطبیق با منبع دست‌اول (خروجی `python -m sim.catalog_verify`)", "",
             f"منبع دست‌اول: {have} از {total} ردیف ({have * 100 // total if total else 0}٪). "
             + "، ".join(f"{op} {p}/{t}" for op, (p, t) in sorted(coverage.items())) + ".", ""]
    diffs = [c for c in changes if c.differs]
    if diffs:
        lines += ["| خط | اپراتور | بسته | روز | منبع ثانویه (تومان با مالیات) | دیده‌شده در منبع رسمی | اعمال شد |",
                  "| --- | --- | --- | --- | --- | --- | --- |"]
        lines += [f"| {c.line} | {c.operator} | {c.package} | {c.days} | {c.secondary_price} | {c.seen_price} ({c.source_kind}) | "
                  f"{'بله' if c.applied else 'نه'} |" for c in diffs]
    else:
        lines.append("هیچ تفاوتی بین قیمت منبع ثانویه و قیمت دیده‌شده در منبع رسمی ثبت نشده است.")
    return "\n".join([*lines, "", END])


def write_report(text: str, card: Path = DATA_CARD) -> None:
    body = card.read_text(encoding="utf-8")
    if START in body:
        body = re.sub(re.escape(START) + r".*?" + re.escape(END), lambda _: text, body, flags=re.DOTALL)
    else:
        body = body.rstrip("\n") + "\n\n" + text + "\n"
    card.write_text(body, encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--apply", action="store_true", help="write the catalog and DATA_CARD.md")
    ap.add_argument("--update-prices", action="store_true", help="with --apply: a seen price that differs replaces the catalog price")
    ap.add_argument("--template", action="store_true", help="(re)write an empty data/catalog_verification.csv")
    args = ap.parse_args(argv)
    if args.template:
        write_template()
        print(f"wrote {VERIFY}")
        return 0
    changes, problems = plan()
    for p in problems:
        print(p)
    if problems:
        print(f"{len(problems)} problem(s); nothing written")
        return 1
    same = sum(not c.differs for c in changes)
    print(f"checked by a person: {len(changes)}; same price: {same}; different price: {len(changes) - same}")
    for c in changes:
        if c.differs:
            print(f"  line {c.line}: {c.operator} {c.package} {c.days}d secondary {c.secondary_price} -> seen {c.seen_price}")
    if not args.apply:
        print("dry run; add --apply to write")
        return 0
    apply(changes, args.update_prices)
    write_report(report(changes, primary_coverage()))
    print("catalog and data/DATA_CARD.md updated; run python -m sim.check_public")
    return 0


if __name__ == "__main__":
    sys.exit(main())
