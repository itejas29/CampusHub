"""Bounded request telemetry without URLs, query strings, identities or tokens."""
from __future__ import annotations
import json
import logging
import time
logger = logging.getLogger('campushub.requests')
logger.setLevel(logging.INFO)
if not any(getattr(h, '_campushub_metrics', False) for h in logger.handlers):
    handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter('%(message)s'))
    handler._campushub_metrics = True
    logger.addHandler(handler)


class RequestMetricsMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        started = time.monotonic()
        status = 500
        async def observed(message):
            nonlocal status
            if message['type'] == 'http.response.start':
                status = message['status']
            await send(message)
        try:
            await self.app(scope, receive, observed)
        finally:
            route = scope.get('route')
            template = getattr(route, 'path', 'unmatched')
            # FastAPI's nested API router exposes a relative route template.
            # Add only the fixed API prefix, never a slice containing user IDs.
            if template != 'unmatched' and scope.get('path', '').startswith('/api/v1/') and not template.startswith('/api/v1/'):
                template = '/api/v1' + template
            logger.info(json.dumps({'event': 'http_request', 'method': scope.get('method', ''),
                'route': template, 'status': status, 'duration_ms': round((time.monotonic()-started)*1000, 2)}, separators=(',', ':')))
