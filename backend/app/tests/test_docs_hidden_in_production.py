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

import pytest

PROBE = """
import json
from fastapi.testclient import TestClient
from app.main import app
client = TestClient(app)
print(json.dumps({p: client.get(p).status_code
                  for p in ("/docs", "/redoc", "/openapi.json")}))
"""


def _statuses(environment: str) -> dict[str, int]:
    backend = Path(__file__).resolve().parents[2]
    env = {**os.environ, "ENVIRONMENT": environment, "DEBUG": "false",
           "SECRET_KEY": secrets.token_urlsafe(48),
           "DATABASE_URL": "sqlite:///./docs-probe.db"}
    env.pop("CAMPUSHUB_TEST_DATABASE_URL", None)
    done = subprocess.run([sys.executable, "-c", PROBE], cwd=backend, env=env,
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0, done.stderr[-2000:]
    return json.loads(done.stdout.strip().splitlines()[-1])


def test_production_serves_no_api_docs():
    assert _statuses("production") == {"/docs": 404, "/redoc": 404, "/openapi.json": 404}


@pytest.mark.parametrize("environment", ["development", "staging"])
def test_other_environments_keep_them(environment):
    assert _statuses(environment) == {"/docs": 200, "/redoc": 200, "/openapi.json": 200}
