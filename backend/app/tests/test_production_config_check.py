"""The production settings check says what is unsafe — and never shows a value (QA Phase G).

`python -m app.seed.check_production_config` is run where the deployment runs,
and its output may be pasted into a ticket, so it must judge the secret, the
database address and the rest without printing any of them.
"""
from __future__ import annotations

import secrets

import pytest

from app.core.config import Settings
from app.seed.check_production_config import FAIL, PASS, WARN, check

SECRET = secrets.token_urlsafe(48)
DB = "postgresql://campushub:hunter2-db-password@db.internal:5432/campushub"


def production(**overrides):
    values = dict(ENVIRONMENT="production", DEBUG=False, SECRET_KEY=SECRET, DATABASE_URL=DB,
                  BACKEND_CORS_ORIGINS="https://campushub.example.edu",
                  STORAGE_BACKEND="s3", S3_BUCKET_NAME="docs", S3_PUBLIC_BASE_URL="",
                  DEMO_MODE=False, MALWARE_SCAN_MODE="guardduty")
    values.update(overrides)
    return Settings(**values)


def levels(settings, env=None, **kw):
    return {name: level for level, name, _ in check(settings, env or {}, **kw)}


def test_a_safe_production_configuration_passes_and_shows_no_value():
    results = check(production(), {})
    assert [r for r in results if r[0] == FAIL] == []
    text = " ".join(" ".join(r) for r in results)
    assert SECRET not in text and "hunter2" not in text and "db.internal" not in text


def test_a_development_environment_fails():
    assert levels(production(ENVIRONMENT="development"))["ENVIRONMENT"] == FAIL


@pytest.mark.parametrize("key", ["x" * 40, "dev-only-insecure-secret-change-me-but-longer-now",
                                 "abcabcabcabcabcabcabcabcabcabcabc"])
def test_a_weak_or_development_secret_fails(key):
    # Not "production", or the settings would refuse to load before the check.
    assert levels(production(ENVIRONMENT="staging", SECRET_KEY=key))["SECRET_KEY"] == FAIL


def test_demo_accounts_warn_on_the_demo_and_fail_for_real_users():
    demo = production(DEMO_MODE=True)
    assert levels(demo)["DEMO_MODE"] == WARN
    assert levels(demo, real_users=True)["DEMO_MODE"] == FAIL
    assert levels(production(), real_users=True)["DEMO_MODE"] == PASS


def test_seeding_at_start_fails_for_real_users():
    env = {"SEED_ON_START": "true"}
    assert levels(production(), env)["SEED_ON_START"] == WARN
    assert levels(production(), env, real_users=True)["SEED_ON_START"] == FAIL


@pytest.mark.parametrize("overrides, setting", [
    ({"BACKEND_CORS_ORIGINS": "*"}, "BACKEND_CORS_ORIGINS"),
    ({"BACKEND_CORS_ORIGIN_REGEX": r"https://.*\.vercel\.app"}, "BACKEND_CORS_ORIGIN_REGEX"),
    ({"S3_PUBLIC_BASE_URL": "https://docs.example.com"}, "S3_PUBLIC_BASE_URL"),
    ({"DEBUG": True}, "DEBUG"),
])
def test_each_known_unsafe_setting_fails(overrides, setting):
    assert levels(production(**overrides))[setting] == FAIL


def test_a_project_anchored_preview_pattern_passes():
    anchored = r"^https://campus-hub-fyb9(-[a-z0-9-]+)?\.vercel\.app$"
    assert levels(production(BACKEND_CORS_ORIGIN_REGEX=anchored))["BACKEND_CORS_ORIGIN_REGEX"] == PASS


def test_the_connection_budget_counts_every_worker():
    (reason,) = [r for level, name, r in check(production(DB_POOL_SIZE=10, DB_MAX_OVERFLOW=10),
                                               {"WEB_CONCURRENCY": "4"}) if name == "DB pool"]
    assert "4 worker(s) x 20 = 80" in reason


def test_disabled_malware_scanning_fails_readiness():
    assert levels(production(MALWARE_SCAN_MODE="disabled"))["MALWARE_SCAN_MODE"] == FAIL
