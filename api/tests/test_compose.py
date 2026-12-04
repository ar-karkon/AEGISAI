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


def test_web_dockerfile_accepts_the_npm_registry_compose_passes():
    with open(os.path.join(ROOT, "web", "Dockerfile"), encoding="utf-8") as f:
        dockerfile = f.read()
    assert "NPM_CONFIG_REGISTRY" in _text()
    deps = dockerfile.split("FROM ", 2)[1]  # the deps stage, where npm ci runs
    assert re.search(r"^ARG NPM_CONFIG_REGISTRY", deps, re.MULTILINE) and deps.index("ARG NPM_CONFIG_REGISTRY") < deps.index("npm ci")


def test_env_example_lists_the_monitor_thresholds_with_the_code_defaults():
    from app.immune.detector import Params
    defaults = Params()
    with open(os.path.join(ROOT, ".env.example"), encoding="utf-8") as f:
        env = f.read()
    assert f"AEGIS_DET_MIN_MISMATCHES={defaults.det_min_mismatches}" in env
    assert f"AEGIS_DET_WINDOW_MIN={defaults.det_window_min}" in env
