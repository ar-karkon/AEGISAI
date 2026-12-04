"""لر-۲: the human-written ticket templates in sim/tickets/ are clean and `make seed` turns them into tickets.

The checks on the real files run as soon as the human adds them (لر-۱); until then those tests skip and
only the checker itself is tested, on throw-away files in tmp_path.
"""

import json
import re

import pytest
from sim import generate as g
from sim.tickets import CATEGORIES, TEMPLATE_DIR, audit_templates, load_templates, missing_categories

REAL_FILES = sorted(TEMPLATE_DIR.glob("*.txt"))
needs_files = pytest.mark.skipif(not REAL_FILES, reason="لر-۱: no template files in sim/tickets/ yet (written by a human)")


@needs_files
def test_real_templates_are_clean():
    assert audit_templates() == []


@needs_files
def test_real_templates_cover_every_category():
    assert missing_categories(load_templates()) == []


@needs_files
def test_seed_makes_tickets_from_real_templates(tmp_path, monkeypatch):
    monkeypatch.setitem(g.P, "subscribers", 300)
    templates = load_templates()
    if missing_categories(templates):
        pytest.skip(f"categories still missing: {missing_categories(templates)}")
    for fault in (None, "F2"):
        out = tmp_path / str(fault)
        _, labels = g.generate_scenario(42, fault, out, templates)
        manifest = json.loads((out / "manifest.json").read_text(encoding="utf-8"))
        assert manifest["tickets"] > 0 and manifest["tickets_note"] is None
        tickets = [json.loads(line) for line in (out / "tickets.jsonl").read_text(encoding="utf-8").splitlines()]
        assert len(tickets) == manifest["tickets"]
        for t in tickets:
            assert "{" not in t["text_fa"] and "}" not in t["text_fa"], t
            assert not re.search(r"(\+98|\b0)\d{9,10}\b", t["text_fa"].translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")))
    assert {lab["category"] for lab in labels} >= set(CATEGORIES) - {"price_too_low", "renewal_price", "double_charge",
                                                                     "channel_price_mismatch"}


# ---- the checker itself, on throw-away files (test-only text, not templates)

def _write(d, name, lines):
    (d / name).write_text("\n".join(lines) + "\n", encoding="utf-8")


def _ok_lines(n=10):
    return [f"متن آزمایشی شماره {i} برای {{package}}" for i in range(n)]


def test_audit_accepts_clean_files(tmp_path):
    _write(tmp_path, "coverage.txt", ["# comment", "", *_ok_lines()])
    assert audit_templates(tmp_path) == []


@pytest.mark.parametrize(("line", "expect"), [
    ("تماس با ۰۹۱۲۰۰۰۰۰۰۰", "phone"),
    ("تلفن ثابت 02100000000", "phone"),
    ("کد ملی 0000000000 من", "long digit run"),
    ("کارت ۱۱۱۱۲۲۲۲۳۳۳۳۴۴۴۴", "long digit run"),
    ("ایمیل a.b@example.com", "e-mail"),
    ("پیج @someone را ببینید", "@handle"),
    ("در www.example.com دیدم", "web address"),
    ("سلام {phone}", "unknown placeholder"),
    ("سلام {package", "brace"),
])
def test_audit_rejects(tmp_path, line, expect):
    _write(tmp_path, "speed.txt", [*_ok_lines(), line])
    problems = audit_templates(tmp_path)
    assert problems and any(expect in p for p in problems), problems


def test_audit_counts_distinct_lines_and_unknown_files(tmp_path):
    _write(tmp_path, "other.txt", _ok_lines(9) + [_ok_lines(1)[0]])
    _write(tmp_path, "coverge.txt", _ok_lines())
    problems = audit_templates(tmp_path)
    assert any("duplicate" in p for p in problems)
    assert any("9 distinct" in p for p in problems)
    assert any("coverge.txt: not a known category" in p for p in problems)


# لر-۱: templates must not repeat the category keyword in every line, so clustering does real work
CATEGORY_KEYWORDS = {
    "double_charge": ("دو بار", "دوبار"),
    "price_too_low": ("ارزان", "ارزون"),
    "renewal_price": ("تمدید",),
    "channel_price_mismatch": ("کانال",),
    "domestic_traffic_charged": ("داخلی", "نیم بها", "نیم‌بها"),
}


@needs_files
@pytest.mark.parametrize("category", sorted(CATEGORY_KEYWORDS))
def test_at_least_half_the_lines_avoid_the_category_keyword(category):
    lines = load_templates()[category]
    without = [ln for ln in lines if not any(k in ln for k in CATEGORY_KEYWORDS[category])]
    assert len(without) * 2 >= len(lines), (category, len(without), len(lines))
