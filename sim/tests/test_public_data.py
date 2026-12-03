"""data/public/ stays sourced, dated and in whole currency units (docs/ROADMAP.md لر-۴, لر-۸)."""

import ast
import shutil
from pathlib import Path

import pytest
from sim import check_public as cp

SIM = Path(__file__).resolve().parents[1]


def test_every_row_has_source_and_retrieval_date():
    assert cp.check_sources_and_dates() == []


def test_prices_are_whole_numbers():
    assert cp.check_prices() == []


def test_catalog_vat_and_per_gb_agree():
    assert cp.check_catalog_consistency() == []


def test_irancell_catalog_matches_official_table():
    matched, problems = cp.irancell_cross_check()
    assert problems == []
    assert matched == 27  # DATA_CARD.md: every row of the official table matched


def test_data_card_row_counts_are_real():
    assert cp.check_data_card() == []


def test_cli_exit_code():
    assert cp.main([]) == 0


@pytest.fixture
def copy(tmp_path):
    d = tmp_path / "public"
    shutil.copytree(cp.PUBLIC, d)
    return d


def _edit(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8-sig")
    assert old in text
    path.write_text(text.replace(old, new, 1), encoding="utf-8-sig")


def test_detects_fractional_price(copy):
    _edit(copy / cp.CATALOG, ",14289,12990,", ",14289,12990.5,")
    assert any("whole number" in p for p in cp.check_prices(copy))


def test_detects_missing_source_and_date(copy):
    _edit(copy / "incidents_public.csv", ",Ofcom,1405-09-10", ",,1405-9-10")
    problems = cp.check_sources_and_dates(copy)
    assert any("empty source" in p for p in problems)
    assert any("Jalali date" in p for p in problems)


def test_detects_non_url_source(copy):
    _edit(copy / "tariff_rules_public.csv", "https://ecoiran.com/fa/tiny/news-156168", "یک سایت خبری")
    assert any("not a URL" in p for p in cp.check_sources_and_dates(copy))


def test_detects_vat_mismatch(copy):
    _edit(copy / cp.CATALOG, ",14289,12990,", ",14289,13990,")
    assert any("x 1.1" in p for p in cp.check_catalog_consistency(copy))


def test_detects_wrong_data_card_count(copy, tmp_path):
    card = tmp_path / "card.md"
    card.write_text(cp.DATA_CARD.read_text(encoding="utf-8").replace("| `incidents_public.csv` | ۶ |", "| `incidents_public.csv` | ۷ |"),
                    encoding="utf-8")
    assert cp.check_data_card(copy, card) == ["DATA_CARD.md: incidents_public.csv stated 7 rows, file has 6"]


def test_checker_shares_no_code_with_oracle_or_sut():
    tree = ast.parse((SIM / "check_public.py").read_text(encoding="utf-8"))
    mods = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    mods |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert not any(m.startswith(("sim.oracle", "sim.sut", "oracle", "sut")) for m in mods)
