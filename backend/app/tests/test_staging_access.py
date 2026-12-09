import asyncio
from app.core.config import settings
from app.core.staging import StagingAccessMiddleware


def invoke(path, key=b'', method='GET'):
    messages=[]
    async def app(scope,receive,send):
        await send({'type':'http.response.start','status':200,'headers':[]})
        await send({'type':'http.response.body','body':b'ok'})
    async def send(message):
        messages.append(message)
    async def receive():
        return {'type':'http.request','body':b''}
    scope={'type':'http','method':method,'path':path,'headers':[(b'x-campushub-staging-key',key)]}
    asyncio.run(StagingAccessMiddleware(app)(scope,receive,send))
    return messages[0]['status'],messages[-1]['body']


def test_staging_fails_closed_without_its_private_key(monkeypatch):
    monkeypatch.setattr(settings,'ENVIRONMENT','staging')
    monkeypatch.setattr(settings,'STAGING_ACCESS_KEY','a'*64)
    for key in [b'',b'wrong',b'\xff'*64]:
        status,body=invoke('/api/v1/auth/login',key,'POST')
        assert status == 403 and b'a'*32 not in body
    assert invoke('/api/v1/auth/login',b'a'*64,'POST')[0] == 200
    monkeypatch.setattr(settings,'STAGING_ACCESS_KEY','')
    assert invoke('/api/v1/auth/login',b'','POST')[0] == 403


def test_only_staging_probes_are_public(monkeypatch):
    monkeypatch.setattr(settings,'ENVIRONMENT','staging')
    assert invoke('/health')[0] == 200
    assert invoke('/ready')[0] == 200
    assert invoke('/api/v1/students')[0] == 403
    monkeypatch.setattr(settings,'ENVIRONMENT','production')
    assert invoke('/api/v1/auth/login',b'','POST')[0] == 200
