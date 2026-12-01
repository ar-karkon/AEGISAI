"""Persian ticket templates: loader and filler (WS4).

The template TEXT is written by a human (see README.md in this folder). This module only
loads `<category>.txt` files and fills whitelisted placeholders. It never invents text.
"""

from __future__ import annotations

import random
import re
import string
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parent

# category -> what the ticket is about (for the human writing templates; see README.md)
CATEGORIES: dict[str, str] = {
    # background complaints, present every day
    "coverage": "background",
    "speed": "background",
    "activation": "background",
    "billing_general": "background",
    "other": "background",
    # symptom categories; also appear at a low background rate
    "price_too_low": "F1",
    "domestic_traffic_charged": "F2",
    "renewal_price": "F3",
    "double_charge": "F4",
    "channel_price_mismatch": "F5",
}

PLACEHOLDERS = frozenset({"package", "amount_toman", "volume_gb", "date_fa", "time_fa", "service", "channel_fa", "days"})

_FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_digits(s: str | int) -> str:
    return str(s).translate(_FA_DIGITS)


def fa_amount(n: int) -> str:
    """1234567 -> ۱٬۲۳۴٬۵۶۷ (Persian digits, Arabic thousands separator)."""
    return fa_digits(f"{n:,}").replace(",", "٬")


def _fields(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def load_templates(directory: Path = TEMPLATE_DIR) -> dict[str, list[str]]:
    """Read every known `<category>.txt`. Blank lines and lines starting with `#` are skipped.

    Raises ValueError on an unknown placeholder so a typo never reaches the generated data.
    Missing category files are simply absent from the result; the caller decides.
    """
    out: dict[str, list[str]] = {}
    for cat in CATEGORIES:
        path = directory / f"{cat}.txt"
        if not path.exists():
            continue
        lines = []
        for no, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            bad = _fields(line) - PLACEHOLDERS
            if bad:
                raise ValueError(f"{path.name}:{no}: unknown placeholder(s) {sorted(bad)}; allowed: {sorted(PLACEHOLDERS)}")
            if re.search(r"(\+98|\b09)\d{9}\b", fa_to_ascii(line)):
                raise ValueError(f"{path.name}:{no}: looks like a phone number; templates must not contain real numbers")
            lines.append(line)
        if lines:
            out[cat] = lines
    return out


def fa_to_ascii(s: str) -> str:
    return s.translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))


def missing_categories(templates: dict[str, list[str]]) -> list[str]:
    return [c for c in CATEGORIES if c not in templates]


def fill(rng: random.Random, templates: dict[str, list[str]], category: str, values: dict[str, str]) -> str:
    template = rng.choice(templates[category])
    return template.format_map({k: values.get(k, "") for k in PLACEHOLDERS})
