"""Bounded, privacy-preserving browser policy telemetry; never stores page URLs."""
from __future__ import annotations
import json
import logging
import threading
import time
from collections import OrderedDict
from urllib.parse import urlsplit
from fastapi import APIRouter, Request, Response
from app.core.errors import ValidationError
from app.core.rate_limit import RateLimitedError

router = APIRouter(prefix='/security', tags=['security'])
logger = logging.getLogger(__name__)
_lock = threading.Lock()
_hits: OrderedDict[str, tuple[float, int]] = OrderedDict()
_DIRECTIVES = frozenset(('script-src', 'script-src-elem', 'script-src-attr', 'connect-src', 'img-src', 'style-src', 'style-src-elem', 'font-src', 'frame-src', 'object-src', 'base-uri', 'form-action', 'frame-ancestors', 'require-trusted-types-for', 'trusted-types'))


def _limit(client: str) -> None:
    now = time.monotonic()
    with _lock:
        start, count = _hits.pop(client, (now, 0))
        if now - start >= 60:
            start, count = now, 0
        _hits[client] = (start, count + 1)
        while len(_hits) > 4096:
            _hits.popitem(last=False)
        if count >= 30:
            raise RateLimitedError('Too many browser reports.', 60)


def safe_report(body: dict) -> dict:
    directive = body.get('effective-directive', body.get('effectiveDirective', 'other'))
    raw = body.get('blocked-uri', body.get('blockedURL', ''))
    origin = 'other'
    if raw in ('inline', 'eval', 'wasm-eval'):
        origin = raw
    elif isinstance(raw, str):
        try:
            url = urlsplit(raw)
            if url.scheme in ('https', 'http') and url.hostname:
                origin = f'{url.scheme}://{url.hostname[:128]}'
        except ValueError:
            pass
    return {'event': 'csp_violation', 'directive': directive if isinstance(directive, str) and directive in _DIRECTIVES else 'other', 'blocked_origin': origin}


@router.post('/csp-report', status_code=204)
async def csp_report(request: Request) -> Response:
    _limit(request.client.host if request.client else 'unknown')
    data = bytearray()
    async for chunk in request.stream():
        data.extend(chunk)
        if len(data) > 8192:
            raise ValidationError('Browser report is too large.')
    try:
        payload = json.loads(data)
    except (ValueError, UnicodeDecodeError, RecursionError) as exc:
        raise ValidationError('Invalid browser report.') from exc
    # CPython JSON recursion limits vary by build. Bound semantic nesting
    # explicitly instead of relying on the parser to reject deep payloads.
    pending = [(payload, 0)]
    while pending:
        value, depth = pending.pop()
        if depth > 32:
            raise ValidationError('Invalid browser report.')
        if isinstance(value, dict):
            pending.extend((child, depth + 1) for child in value.values())
        elif isinstance(value, list):
            pending.extend((child, depth + 1) for child in value)
    rows = payload[:10] if isinstance(payload, list) else [payload]
    for row in rows:
        if not isinstance(row, dict):
            continue
        body = row.get('csp-report', row.get('body', row))
        if isinstance(body, dict):
            logger.warning(json.dumps(safe_report(body), separators=(',', ':')))
    return Response(status_code=204)
