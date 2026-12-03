"""Deployment invariants of compose.yaml (owner WS3, docs/DEPLOY.md).

Only Caddy is reachable from outside, and only on 443; every long-running service restarts on its own;
the web front is part of the default `make up`; secrets come from .env, never from the file itself.
"""

from __future__ import annotations

import os
import re

import pytest

yaml = pytest.importorskip("yaml")

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _text() -> str:
    with open(os.path.join(ROOT, "compose.yaml"), encoding="utf-8") as f:
        return f.read()


@pytest.fixture(scope="module")
def compose() -> dict:
    return yaml.safe_load(_text())


def test_only_caddy_publishes_and_only_443(compose):
    published = {name: svc.get("ports") for name, svc in compose["services"].items() if svc.get("ports")}
    assert published == {"caddy": ["443:443"]}


def test_long_running_services_restart(compose):
    for name, svc in compose["services"].items():
        if name == "migrate":
            assert svc.get("restart") == "no"
        else:
            assert svc.get("restart") == "unless-stopped", name


def test_web_is_part_of_make_up(compose):
    web = compose["services"]["web"]
    assert "profiles" not in web
    assert "web" in compose["services"]["caddy"]["depends_on"]


def test_required_secrets_fail_loudly(compose):
    text = _text()
    assert "${AEGIS_API_KEY:?" in text
    assert "${DEMO_PASS_HASH:?" in text


def test_no_literal_secrets(compose):
    text = _text()
    # the only literal password allowed is the local-dev fallback "aegis" for POSTGRES_PASSWORD
    assert not re.search(r"(API_KEY|PASS_HASH|PASSWORD)\s*:\s*[\"']?[A-Za-z0-9+/=$]{12,}", text)
