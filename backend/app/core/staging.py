"""Keep public staging endpoints private without changing account credentials."""
import hmac
from app.core.config import settings


class StagingAccessMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        public_probe = scope.get('method') == 'GET' and scope.get('path') in ('/health','/ready')
        if scope['type'] != 'http' or settings.ENVIRONMENT != 'staging' or public_probe:
            return await self.app(scope,receive,send)
        expected = settings.STAGING_ACCESS_KEY.encode()
        provided = dict(scope.get('headers',[])).get(b'x-campushub-staging-key',b'')
        if len(expected) >= 32 and hmac.compare_digest(expected,provided):
            return await self.app(scope,receive,send)
        body = b'{"error":{"code":"staging_access_required","message":"This staging service requires authorised access."}}'
        await send({'type':'http.response.start','status':403,'headers':[
            (b'content-type',b'application/json'),(b'cache-control',b'no-store'),(b'content-length',str(len(body)).encode())]})
        await send({'type':'http.response.body','body':body})
