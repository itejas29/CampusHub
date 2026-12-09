import logging
from app.api.v1 import security_reports as reports
from app.core.safe_logging import RedactAccessQuery


def test_reports_never_log_path_query_sample_or_user_data(api, caplog):
    reports._hits.clear()
    secret = 'private-student-token'
    body = {'csp-report': {'effective-directive': 'script-src-elem',
        'blocked-uri': f'https://external.example/private/name?token={secret}',
        'document-uri': f'https://site.example/student/123?token={secret}',
        'script-sample': f'email {secret}'}}
    with caplog.at_level(logging.WARNING):
        response = api.post('/api/v1/security/csp-report', json=body)
    assert response.status_code == 204
    text = caplog.text
    assert secret not in text and '/private/name' not in text and '/student/123' not in text
    assert 'https://external.example' in text


def test_reports_are_small_and_rate_limited(api):
    reports._hits.clear()
    assert api.post('/api/v1/security/csp-report', content=b'x'*9000).status_code == 422
    reports._hits.clear()
    for _ in range(30):
        assert api.post('/api/v1/security/csp-report', json={}).status_code == 204
    assert api.post('/api/v1/security/csp-report', json={}).status_code == 429
    reports._hits.clear()


def test_access_logs_drop_signed_urls_query_strings():
    record = logging.LogRecord('uvicorn.access', logging.INFO, __file__, 1, '%s %s %s %s %s',
                              ('127.0.0.1', 'GET', '/api/v1/files/1/download?token=secret', '1.1', 200), None)
    assert RedactAccessQuery().filter(record)
    assert record.args[2] == '/api/v1/files/1/download'


def test_malformed_browser_fields_are_bounded_and_safe(api):
    reports._hits.clear()
    for value in ([], {}, 123, None):
        response = api.post('/api/v1/security/csp-report', json={
            'effective-directive': value, 'blocked-uri': value})
        assert response.status_code == 204


def test_deeply_nested_report_is_a_generic_validation_error(api):
    reports._hits.clear()
    response = api.post('/api/v1/security/csp-report', content=b'[' * 2000 + b']' * 2000,
                        headers={'Content-Type': 'application/csp-report'})
    assert response.status_code == 422
    assert response.json()['error']['message'] == 'Invalid browser report.'
    assert 'RecursionError' not in response.text


def test_nesting_limit_is_explicit_even_below_the_python_recursion_limit(api):
    reports._hits.clear()
    response = api.post('/api/v1/security/csp-report',content=b'['*64+b']'*64)
    assert response.status_code == 422


def test_brackets_inside_report_strings_are_not_structural_nesting(api):
    reports._hits.clear()
    assert api.post('/api/v1/security/csp-report',json={
        'csp-report':{'script-sample':'['*1000,'effective-directive':'script-src'}}).status_code == 204
