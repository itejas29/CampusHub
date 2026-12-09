"""The interactive API docs are not public in production (QA-13).

`/docs`, `/redoc` and `/openapi.json` listed every route and schema to anyone.
They are switched off when `ENVIRONMENT=production`. That is decided when the
app is built, so each case builds it fresh in its own process.
"""
from __future__ import annotations

import json
import os
import secrets
import subprocess
import sys
from pathlib import Path

PROBE = """
import json
import os
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
headers = {"x-campushub-staging-key": os.environ["STAGING_ACCESS_KEY"]} if os.environ.get("DOCS_PROBE_AUTHENTICATED") == "1" else {}
print(json.dumps({p: client.get(p, headers=headers).status_code
                  for p in ("/docs", "/redoc", "/openapi.json")}))
"""


def _statuses(environment: str, authenticated=False) -> dict[str, int]:
    backend = Path(__file__).resolve().parents[2]
    env = {**os.environ, "ENVIRONMENT": environment, "DEBUG": "false",
           "SECRET_KEY": secrets.token_urlsafe(48),
           "STAGING_ACCESS_KEY": secrets.token_urlsafe(48),
           "DOCS_PROBE_AUTHENTICATED": "1" if authenticated else "0",
           "DATABASE_URL": "sqlite:///./docs-probe.db"}
    env.pop("CAMPUSHUB_TEST_DATABASE_URL", None)
    done = subprocess.run([sys.executable, "-c", PROBE], cwd=backend, env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_production_serves_no_api_docs():
    assert _statuses("production") == {"/docs": 404, "/redoc": 404, "/openapi.json": 404}


def test_development_keeps_api_docs():
    assert _statuses("development") == {"/docs": 200, "/redoc": 200, "/openapi.json": 200}


def test_staging_docs_require_the_private_access_key():
    assert _statuses("staging") == {"/docs": 403, "/redoc": 403, "/openapi.json": 403}
    assert _statuses("staging", authenticated=True) == {"/docs": 200, "/redoc": 200, "/openapi.json": 200}
