"""Every number in the deck text and the video script has a source (ROADMAP ع-۲۲). Runs in CI.

A number in docs/DECK_CONTENT.md or docs/VIDEO_SCRIPT.md must appear, as the same token, in one of the
source files: docs/RESULTS.md (measured), docs/EVIDENCE.md and data/public/incidents_public.csv (public
incidents with links), data/DATA_CARD.md (data facts such as seeds). Not checked: headings, `code`,
clock times (۰:۴۰), parts of names written with Latin letters (Qwen3, F2, gpt-oss-120b), and lines that end
with the marker <!-- numbers: meta --> (production notes such as a word count, never shown or spoken).

    python api/scripts/check_numbers.py      # exit 1 and list each unsourced number with file:line
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHECKED = ["docs/DECK_CONTENT.md", "docs/VIDEO_SCRIPT.md"]
SOURCES = ["docs/RESULTS.md", "docs/EVIDENCE.md", "data/public/incidents_public.csv", "data/DATA_CARD.md"]
META = "<!-- numbers: meta -->"
_FA = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
_TOKEN = re.compile(r"[۰-۹](?:[۰-۹]|[٬٫][۰-۹])*")


def _clean(line: str) -> str:
    line = re.sub(r"`[^`]*`", " ", line)
    line = re.sub(r"https?://\S+|\S+\.(?:ir|com|uk|org)/\S*", " ", line)  # numbers inside links are ids, not claims
    line = re.sub(r"\b[\w.-]*[A-Za-z][\w.-]*\b", lambda m: " " if re.search(r"\d", m.group(0)) else m.group(0), line)
    line = re.sub(r"[0-9۰-۹]{1,2}:[0-9۰-۹]{2}", " ", line)  # clock / video timecodes
    return line


def tokens(text: str) -> set[str]:
    t = text.translate(_FA)
    t = re.sub(r"(?<=[۰-۹]),(?=[۰-۹]{3})", "٬", t)
    t = re.sub(r"(?<=[۰-۹])\.(?=[۰-۹])", "٫", t)
    return set(_TOKEN.findall(t))


def source_tokens(root: Path = ROOT) -> set[str]:
    out: set[str] = set()
    for f in SOURCES:
        p = root / f
        if p.exists():
            out |= tokens(p.read_text(encoding="utf-8"))
    return out


def unsourced(root: Path = ROOT) -> list[str]:
    known = source_tokens(root)
    problems = []
    for f in CHECKED:
        p = root / f
        if not p.exists():
            continue
        for no, line in enumerate(p.read_text(encoding="utf-8").splitlines(), start=1):
            if line.lstrip().startswith("#") or line.rstrip().endswith(META):
                continue
            for t in sorted(tokens(_clean(line)) - known):
                problems.append(f"{f}:{no}: «{t}» is in no source file ({', '.join(SOURCES)})")
    return problems


def main() -> int:
    problems = unsourced()
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        print(f"{len(problems)} unsourced number(s): take them from docs/RESULTS.md (make results) or add the public source to docs/EVIDENCE.md",
              file=sys.stderr)
        return 1
    print("every number in the deck text and the video script has a source")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
