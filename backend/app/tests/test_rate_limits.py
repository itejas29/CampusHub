"""Per-user limits on uploads and exports (QA Phase G).

Sign-in has its own throttle; these bound the other expensive actions so one
account, or one stolen token, cannot load the server for everyone. Each limit
counts per user, answers 429 with Retry-After, and 0 turns it off.
"""
from __future__ import annotations

import pytest

from app.core import rate_limit
from app.core.config import settings
from app.tests.test_nptel_rounds import PDF, ROUNDS, coord, ict, live  # noqa: F401  (fixtures)


def upload(api, headers):
    return api.post("/api/v1/files", headers=headers,
                    files={"file": ("report.pdf", PDF, "application/pdf")})


def test_uploads_beyond_the_limit_are_refused_with_retry_after(api, world, login, monkeypatch):
    monkeypatch.setattr(settings, "UPLOADS_PER_10_MIN", 2)
    headers = login(world.student_a.email)
    assert [upload(api, headers).status_code for _ in range(2)] == [201, 201]
    refused = upload(api, headers)
    assert refused.status_code == 429
    assert refused.json()["error"]["code"] == "rate_limited"
    assert 0 < int(refused.headers["retry-after"]) <= rate_limit.WINDOW_S


def test_one_users_uploads_do_not_count_against_another(api, world, login, monkeypatch):
    monkeypatch.setattr(settings, "UPLOADS_PER_10_MIN", 1)
    assert upload(api, login(world.student_a.email)).status_code == 201
    assert upload(api, login(world.student_a.email)).status_code == 429
    assert upload(api, login(world.student_b.email)).status_code == 201


def test_a_limit_of_zero_means_no_limit(api, world, login, monkeypatch):
    monkeypatch.setattr(settings, "UPLOADS_PER_10_MIN", 0)
    headers = login(world.student_a.email)
    assert {upload(api, headers).status_code for _ in range(5)} == {201}


def test_the_defaults_are_generous():
    assert settings.model_fields["UPLOADS_PER_10_MIN"].default == 60
    assert settings.model_fields["EXPORTS_PER_10_MIN"].default == 30


def test_exports_are_limited_per_user(api, coord, live, monkeypatch):  # noqa: F811
    monkeypatch.setattr(settings, "EXPORTS_PER_10_MIN", 2)
    rate_limit.limiter.clear()    # the fixture's sheet import counted in the same bucket
    path = f"{ROUNDS}/{live}/export"
    codes = [api.get(path, headers=coord).status_code for _ in range(3)]
    assert codes[:2] == [200, 200] and codes[2] == 429


def test_the_window_lets_requests_through_again_once_it_passes(monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(rate_limit.time, "monotonic", lambda: clock[0])
    rate_limit.limiter.hit("t", 1, 1, "tests")
    with pytest.raises(rate_limit.RateLimitedError):
        rate_limit.limiter.hit("t", 1, 1, "tests")
    clock[0] += rate_limit.WINDOW_S + 1
    rate_limit.limiter.hit("t", 1, 1, "tests")      # allowed again
