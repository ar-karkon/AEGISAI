"""Build and check the Quera submission ZIP (ROADMAP ع-۱۷). Owner: WS3.

    python api/scripts/make_submission.py --deck AEGIS_deck.pdf --video AEGIS_demo.mp4 \
        --repo-url https://github.com/<owner>/<repo>/tree/v0.1 --demo-url https://<domain> [--video-url https://…]

Contents: AEGIS_deck.pdf, AEGIS_demo.mp4 and README.txt (repo link at tag v0.1, demo address).
The event allows at most 20 MB per ZIP (docs/EVIDENCE.md); if the video does not fit, it stays out and its link goes
into README.txt instead (--video-url is then required). The script refuses anything that looks like a secret or the
blind set, then extracts the ZIP into a fresh folder and checks every file again (PDF and MP4 signatures, size).
Exit code 0 only if every check passed.
"""

from __future__ import annotations

import argparse
import sys
import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_NAME = "LavanCo_624730_AEGIS.zip"
MAX_MB = 20
DECK_NAME, VIDEO_NAME, README_NAME = "AEGIS_deck.pdf", "AEGIS_demo.mp4", "README.txt"
_FORBIDDEN_PARTS = (".env", "blind", "ground_truth")


@dataclass
class Report:
    ok: bool = True
    lines: list[str] = field(default_factory=list)

    def check(self, cond: bool, msg: str) -> bool:
        self.lines.append(("ok   " if cond else "FAIL ") + msg)
        self.ok = self.ok and cond
        return cond


def is_pdf(data: bytes) -> bool:
    return data[:5] == b"%PDF-"


def is_mp4(data: bytes) -> bool:
    return len(data) >= 12 and data[4:8] == b"ftyp"


def _forbidden(path: Path) -> bool:
    low = [p.lower() for p in path.parts]
    return any(any(bad in part for bad in _FORBIDDEN_PARTS) for part in low)


def readme_text(repo_url: str, demo_url: str, video_url: str | None) -> str:
    lines = [
        "AEGIS AI — تیم لاوانکو — رویداد هم‌ساز ایجنتیک همراه اول و کوئرا، حوزه فروش",
        "",
        f"ریپو (تگ v0.1): {repo_url}",
        f"دمو: {demo_url}",
    ]
    if video_url:
        lines.append(f"ویدیو: {video_url}")
    lines += ["", f"فایل‌ها: {DECK_NAME}" + ("" if video_url else f"، {VIDEO_NAME}"), ""]
    return "\n".join(lines)


def build(deck: Path, video: Path, repo_url: str, demo_url: str, out: Path,
          video_url: str | None = None, max_mb: float = MAX_MB) -> Report:
    r = Report()
    for p in (deck, video):
        r.check(p.is_file(), f"{p} exists")
        r.check(not _forbidden(p), f"{p} is not a secret or blind-set file")
    if not r.ok:
        return r
    r.check(is_pdf(deck.read_bytes()[:8]), f"{deck.name} is a PDF")
    r.check(is_mp4(video.read_bytes()[:12]), f"{video.name} is an MP4")
    r.check(repo_url.startswith("https://") and "v0.1" in repo_url, "repo URL is https and names tag v0.1")
    r.check(demo_url.startswith("https://"), "demo URL is https")
    if not r.ok:
        return r

    limit = int(max_mb * 1024 * 1024)
    with_video = deck.stat().st_size + video.stat().st_size + 4096 <= limit
    if not with_video:
        if not r.check(bool(video_url), f"video does not fit in {max_mb} MB: --video-url is required, the link goes in README.txt"):
            return r
        r.lines.append(f"note video left out of the ZIP ({video.stat().st_size / 1e6:.1f} MB); README.txt links it")

    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        z.write(deck, DECK_NAME)
        if with_video:
            z.write(video, VIDEO_NAME)
        z.writestr(README_NAME, readme_text(repo_url, demo_url, None if with_video else video_url))
    verify(out, expect_video=with_video, max_mb=max_mb, report=r)
    return r


def verify(zip_path: Path, expect_video: bool = True, max_mb: float = MAX_MB, report: Report | None = None) -> Report:
    r = report or Report()
    size = zip_path.stat().st_size
    r.check(size <= max_mb * 1024 * 1024, f"{zip_path.name} is {size / 1024 / 1024:.2f} MB (limit {max_mb} MB)")
    expected = {DECK_NAME, README_NAME} | ({VIDEO_NAME} if expect_video else set())
    with tempfile.TemporaryDirectory() as tmp, zipfile.ZipFile(zip_path) as z:
        names = set(z.namelist())
        r.check(names == expected, f"ZIP holds exactly {sorted(expected)} (found {sorted(names)})")
        r.check(not any(_forbidden(Path(n)) for n in names), "no .env, blind or ground-truth file inside")
        r.check(z.testzip() is None, "every member passes CRC")
        z.extractall(tmp)
        d = Path(tmp)
        if (d / DECK_NAME).exists():
            r.check(is_pdf((d / DECK_NAME).read_bytes()[:8]), "extracted deck opens as PDF")
        if (d / VIDEO_NAME).exists():
            r.check(is_mp4((d / VIDEO_NAME).read_bytes()[:12]), "extracted video opens as MP4")
        if (d / README_NAME).exists():
            txt = (d / README_NAME).read_text(encoding="utf-8")
            r.check("v0.1" in txt and "https://" in txt, "README.txt has the repo link at v0.1 and the demo address")
    return r


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--deck", type=Path, required=True)
    ap.add_argument("--video", type=Path, required=True)
    ap.add_argument("--repo-url", required=True)
    ap.add_argument("--demo-url", required=True)
    ap.add_argument("--video-url", default=None, help="needed only if the video does not fit in the size limit")
    ap.add_argument("--out", type=Path, default=Path(DEFAULT_NAME))
    ap.add_argument("--max-mb", type=float, default=MAX_MB)
    a = ap.parse_args(argv)
    r = build(a.deck, a.video, a.repo_url, a.demo_url, a.out, a.video_url, a.max_mb)
    print("\n".join(r.lines))
    print(("ZIP ready: " + str(a.out)) if r.ok else "ZIP NOT ready")
    return 0 if r.ok else 1


if __name__ == "__main__":
    sys.exit(main())
