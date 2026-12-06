"""Every response carries security headers; a NUL byte is refused, not a 500.

A `%00` in a search reached PostgreSQL, which refuses NUL in text, and six list
endpoints answered 500 (QA probe SEC-4). The API sent no security headers at
all — no `nosniff`, nothing against framing (SEC-6).
"""
from __future__ import annotations


def test_a_nul_byte_in_a_query_is_a_clean_400(api, world, login):
    response = api.get("/api/v1/students?q=%00", headers=login(world.admin.email))
    assert response.status_code == 400
    assert "invalid character" in response.json()["error"]["message"]


def test_responses_carry_security_headers(api, world, login):
    response = api.get("/api/v1/auth/me", headers=login(world.student_a.email))
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in response.headers["content-security-policy"]


def test_an_error_response_carries_them_too(api):
    response = api.get("/api/v1/auth/me")
    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"


# ── request size (QA Phase G) ──────────────────────────────────────────────
def _call(content_length: int | None):
    """Run the middleware alone; report whether the app behind it was reached."""
    import asyncio

    from app.core.hardening import HardeningMiddleware

    reached, sent = [], []

    async def inner(scope, receive, send):
        reached.append(True)
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def receive():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message):
        sent.append(message)

    headers = [] if content_length is None else [(b"content-length", str(content_length).encode())]
    scope = {"type": "http", "method": "POST", "path": "/api/v1/files", "raw_path": b"/api/v1/files",
             "query_string": b"", "headers": headers}
    asyncio.run(HardeningMiddleware(inner)(scope, receive, send))
    return bool(reached), sent[0]["status"]


def test_a_body_larger_than_any_upload_is_refused_before_it_is_read():
    from app.core.config import settings

    assert _call(50 * 1024 * 1024) == (False, 413)
    assert _call(settings.max_upload_bytes) == (True, 200)      # the largest real upload
    assert _call(None) == (True, 200)                           # nothing declared


def test_a_normal_upload_still_goes_through(api, world, login):
    pdf = b"%PDF-1.4\n" + b"0" * (2 * 1024 * 1024)
    response = api.post("/api/v1/files", headers=login(world.student_a.email),
                        files={"file": ("big.pdf", pdf, "application/pdf")})
    assert response.status_code == 201, response.text
