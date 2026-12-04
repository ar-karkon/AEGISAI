"""لر-۳: a person's first-hand price check is applied to the public catalog, and nothing else is."""

import csv
import shutil

import pytest
from sim import catalog_verify as cv
from sim import check_public as cp


@pytest.fixture
def env(tmp_path):
    pub = tmp_path / "public"
    shutil.copytree(cp.PUBLIC, pub)
    card = tmp_path / "DATA_CARD.md"
    shutil.copy(cp.DATA_CARD, card)
    verify = tmp_path / "catalog_verification.csv"
    cv.write_template(pub / cp.CATALOG, verify)
    return pub, card, verify


def _rows(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _fill(verify, line, **cols):
    rows = _rows(verify)
    rows[line - 2].update(cols)
    with open(verify, "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cv.VERIFY_COLUMNS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def _catalog(pub):
    return _rows(pub / cp.CATALOG)


def test_template_matches_catalog_and_is_empty(env):
    pub, _, verify = env
    rows = _rows(verify)
    assert len(rows) == len(_catalog(pub))
    assert all(not r["seen_price_toman_incl_vat"] for r in rows)
    assert cv.plan(pub / cp.CATALOG, verify) == ([], [])


def test_repo_form_is_untouched_or_valid():
    if cv.VERIFY.exists():
        assert cv.plan()[1] == []


def test_unchecked_rows_and_bytes_stay_the_same(env):
    pub, _, verify = env
    before = (pub / cp.CATALOG).read_bytes()
    cv.apply(cv.plan(pub / cp.CATALOG, verify)[0], update_prices=True, catalog=pub / cp.CATALOG)
    assert (pub / cp.CATALOG).read_bytes() == before


def test_same_price_gets_primary_source(env):
    pub, _, verify = env
    _fill(verify, 2, seen_price_toman_incl_vat="۱۴٬۲۸۹", source_kind="app", source_url="https://example.invalid/app", retrieved="1405-09-12")
    changes, problems = cv.plan(pub / cp.CATALOG, verify)
    assert problems == [] and len(changes) == 1 and not changes[0].differs
    cv.apply(changes, update_prices=False, catalog=pub / cp.CATALOG)
    row = _catalog(pub)[0]
    assert row["source_type"] == "primary (official app)" and row["retrieved"] == "1405-09-12" and row["price_toman_incl_vat"] == "14289"
    assert cp.primary_coverage(pub)["همراه اول"] == (1, 27)
    assert cp.check_sources_and_dates(pub) == [] and cp.check_catalog_consistency(pub) == []


def test_different_price_needs_the_flag(env):
    pub, card, verify = env
    _fill(verify, 3, seen_price_toman_incl_vat="19800", source_kind="site", source_url="https://example.invalid/x", retrieved="1405-09-12")
    changes, _ = cv.plan(pub / cp.CATALOG, verify)
    cv.apply(changes, update_prices=False, catalog=pub / cp.CATALOG)
    assert _catalog(pub)[1]["price_toman_incl_vat"] == "18678" and _catalog(pub)[1]["source_type"].startswith("secondary")
    cv.apply(changes, update_prices=True, catalog=pub / cp.CATALOG)
    row = _catalog(pub)[1]
    assert (row["price_toman_incl_vat"], row["price_toman_excl_vat"], row["price_per_gb_toman_incl_vat"]) == ("19800", "18000", "19800")
    assert "18678" in row["note"] and row["source_type"] == "primary (official site)"
    assert cp.check_prices(pub) == [] and cp.check_catalog_consistency(pub) == []
    cv.write_report(cv.report(changes, cp.primary_coverage(pub)), card)
    cv.write_report(cv.report(changes, cp.primary_coverage(pub)), card)  # idempotent: replaced, not appended
    text = card.read_text(encoding="utf-8")
    assert text.count(cv.START) == 1 and "| 3 | همراه اول | ۱ گیگابایت | 1 | 18678 | 19800 (site) | بله |" in text
    assert cp.check_data_card(pub, card) == []


@pytest.mark.parametrize(("cols", "expect"), [
    ({"seen_price_toman_incl_vat": "12.5", "source_kind": "app", "source_url": "x", "retrieved": "1405-09-12"}, "whole number"),
    ({"seen_price_toman_incl_vat": "100", "source_kind": "tv", "source_url": "x", "retrieved": "1405-09-12"}, "source_kind"),
    ({"seen_price_toman_incl_vat": "100", "source_kind": "app", "source_url": "همراه من", "retrieved": "1405-09-12"}, "https"),
    ({"seen_price_toman_incl_vat": "100", "source_kind": "app", "source_url": "https://e.invalid", "retrieved": "2026-12-03"}, "Jalali"),
    ({"seen_price_toman_incl_vat": "100"}, "source_kind"),
])
def test_bad_rows_are_refused(env, cols, expect):
    pub, _, verify = env
    _fill(verify, 2, **cols)
    changes, problems = cv.plan(pub / cp.CATALOG, verify)
    assert changes == [] and any(expect in p for p in problems), problems


def test_excl_vat_rounds_to_whole_toman():
    assert cv.excl_vat(14289) == 12990
    assert cv.excl_vat(11) == 10
    assert all(abs(cv.excl_vat(n) * 11 - n * 10) <= 5 for n in range(1, 5000))


def test_every_catalog_row_has_a_primary_check_or_a_written_reason():
    """لر-۳ done-condition: each catalog row is either checked first-hand or says why not."""
    import csv
    from sim.catalog_verify import VERIFY
    rows = list(csv.DictReader(VERIFY.read_text(encoding="utf-8-sig").splitlines()))
    assert len(rows) == 101
    for r in rows:
        assert (r["seen_price_toman_incl_vat"] and r["source_url"].startswith("https://")) or r["note"].strip(), r
