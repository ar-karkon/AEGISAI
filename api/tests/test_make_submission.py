"""Offline checks for scripts/make_submission.py (ROADMAP ع-۱۷) with tiny fake PDF and MP4 files."""

from __future__ import annotations

import importlib.util
import os
import sys
import zipfile
from pathlib import Path

_spec = importlib.util.spec_from_file_location("make_submission", Path(__file__).resolve().parents[1] / "scripts" / "make_submission.py")
ms = importlib.util.module_from_spec(_spec)
sys.modules["make_submission"] = ms
_spec.loader.exec_module(ms)

REPO = "https://github.com/example/aegis/tree/v0.1"
DEMO = "https://aegis.example.ir"


def _files(tmp_path: Path, video_bytes: int = 2048):
    deck = tmp_path / "deck.pdf"
    deck.write_bytes(b"%PDF-1.7\n" + b"x" * 1000)
    video = tmp_path / "demo.mp4"
    video.write_bytes(b"\x00\x00\x00\x18ftypmp42" + os.urandom(video_bytes))  # random: does not compress
    return deck, video


def test_builds_zip_with_three_files(tmp_path):
    deck, video = _files(tmp_path)
    out = tmp_path / "out" / ms.DEFAULT_NAME
    r = ms.build(deck, video, REPO, DEMO, out)
    assert r.ok, r.lines
    with zipfile.ZipFile(out) as z:
        assert set(z.namelist()) == {"AEGIS_deck.pdf", "AEGIS_demo.mp4", "README.txt"}
        readme = z.read("README.txt").decode()
    assert REPO in readme and DEMO in readme


def test_video_too_big_needs_link(tmp_path):
    deck, video = _files(tmp_path, video_bytes=200_000)
    out = tmp_path / "s.zip"
    r = ms.build(deck, video, REPO, DEMO, out, max_mb=0.1)
    assert not r.ok and not out.exists()
    r = ms.build(deck, video, REPO, DEMO, out, video_url="https://example.ir/v.mp4", max_mb=0.1)
    assert r.ok, r.lines
    with zipfile.ZipFile(out) as z:
        assert set(z.namelist()) == {"AEGIS_deck.pdf", "README.txt"}
        assert "https://example.ir/v.mp4" in z.read("README.txt").decode()


def test_rejects_wrong_formats_and_urls(tmp_path):
    deck, video = _files(tmp_path)
    assert not ms.build(video, video, REPO, DEMO, tmp_path / "a.zip").ok  # an MP4 is not a PDF
    assert not ms.build(deck, deck, REPO, DEMO, tmp_path / "b.zip").ok  # a PDF is not an MP4
    assert not ms.build(deck, video, "https://github.com/example/aegis", DEMO, tmp_path / "c.zip").ok  # no v0.1
    assert not ms.build(deck, video, REPO, "http://insecure", tmp_path / "d.zip").ok


def test_refuses_blind_and_env_paths(tmp_path):
    blind = tmp_path / "blind"
    blind.mkdir()
    deck, video = _files(blind)
    assert not ms.build(deck, video, REPO, DEMO, tmp_path / "x.zip").ok


def test_verify_catches_extra_member(tmp_path):
    deck, video = _files(tmp_path)
    out = tmp_path / "s.zip"
    assert ms.build(deck, video, REPO, DEMO, out).ok
    with zipfile.ZipFile(out, "a") as z:
        z.writestr(".env", "ARVAN_API_KEY=")
    r = ms.verify(out)
    assert not r.ok


def test_cli_exit_code(tmp_path):
    deck, video = _files(tmp_path)
    args = ["--deck", str(deck), "--video", str(video), "--repo-url", REPO, "--demo-url", DEMO, "--out", str(tmp_path / "c.zip")]
    assert ms.main(args) == 0
    assert ms.main([*args[:-2], "--out", str(tmp_path / "d.zip"), "--max-mb", "0.0001"]) == 1
