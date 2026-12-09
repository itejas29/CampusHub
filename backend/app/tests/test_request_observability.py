import json
import logging
from sqlalchemy.exc import OperationalError
from app.core.request_metrics import RequestMetricsMiddleware


def test_request_metric_logs_only_route_template_and_safe_fields(api, world, login, caplog):
    headers = login(world.admin.email)
    with caplog.at_level(logging.INFO, logger='campushub.requests'):
        response = api.get('/api/v1/students?q=PRIVATE-SEARCH-TERM', headers=headers)
    assert response.status_code == 200
    rows = [json.loads(r.message) for r in caplog.records if r.name == 'campushub.requests']
    assert rows and rows[-1]['route'] == '/api/v1/students'
    assert 'PRIVATE-SEARCH-TERM' not in str(rows)
    assert set(rows[-1]) == {'event','method','route','status','duration_ms'}


def test_database_readiness_failure_is_generic(api, monkeypatch):
    from app.db import session
    def fail():
        raise OperationalError('PRIVATE-SQL', {}, Exception('PRIVATE-DATABASE-SECRET'))
    monkeypatch.setattr(session.engine, 'connect', fail)
    result = api.get('/ready')
    assert result.status_code == 503
    assert result.json() == {'status': 'unavailable'}
    assert 'PRIVATE' not in result.text
