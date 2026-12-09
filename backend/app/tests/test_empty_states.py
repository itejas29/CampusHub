"""No screen crashes on an empty portal (QA Phase E: empty states).

Every GET route that takes no path parameter — every list, dashboard and
summary a screen opens with — is called by each kind of account on a portal
that holds people but no activity: no rounds, no internships, no events, no
registrations. Each must answer without a server error. A 403 or 404 is a
fine answer; a 500 means a screen that breaks the day a module is new.
"""
from __future__ import annotations

import pytest

from app.main import app

# Routes that cannot be called without input, or are not screens.
SKIP = {
    "/api/v1/auth/refresh",          # needs a refresh token in the body
    "/api/v1/files/download",        # needs a signed link
}


def _list_routes():
    # OpenAPI expands nested API routers in current FastAPI releases; the
    # top-level app.routes collection no longer contains every leaf route.
    for path, operations in app.openapi()['paths'].items():
        if ('get' in operations and '{' not in path
                and path.startswith('/api/v1') and path not in SKIP):
            yield path


ROUTES = sorted(set(_list_routes()))
ACCOUNTS = ["admin", "student_a", "mentor_ict", "cssi_ict", "plain"]


def test_the_sweep_covers_the_portal():
    """Guards the sweep itself: if route discovery broke, every test below
    would pass by checking nothing."""
    assert len(ROUTES) > 40
    assert "/api/v1/notifications" in ROUTES


@pytest.mark.parametrize("who", ACCOUNTS)
def test_no_list_or_dashboard_fails_on_an_empty_portal(api, world, login, who):
    headers = login(getattr(world, who).email)
    failures = {}
    for path in ROUTES:
        response = api.get(path, headers=headers)
        if response.status_code >= 500:
            failures[path] = response.status_code
    assert failures == {}
