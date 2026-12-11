import json
import logging
from datetime import date
from time import perf_counter
from unittest.mock import MagicMock
from uuid import uuid4

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.core.config import Settings
from app.core.observability import Metrics, ObservabilityMiddleware, SafeJSONFormatter
from app.main import app, settings
from app.repositories.postgres_workspace_repository import PostgresWorkspace


@pytest.fixture
def client():
    small = FastAPI()

    @small.post('/echo')
    def echo(payload: dict):
        return payload

    small.add_middleware(ObservabilityMiddleware, max_body_bytes=64)
    return TestClient(small)


def test_metrics_snapshot_is_independent():
    m = Metrics()
    m.observe('http.2xx', 0.1)
    m.observe('http.2xx', 0.2)
    result = m.snapshot()
    assert result['http.2xx']['count'] == 2
    assert result['http.2xx']['seconds_total'] == pytest.approx(0.3)
    assert result['http.2xx']['seconds_max'] == 0.2
    result['http.2xx']['count'] = 0
    assert m.snapshot()['http.2xx']['count'] == 2


def test_json_logging_does_not_serialize_message_or_exception():
    record = logging.LogRecord('docflow', logging.ERROR, 'file', 1,
                               'SECRET_TOKEN document contents %s', ('PRIVATE',), None)
    record.exc_text = 'SECRET_EXCEPTION'
    record.safe_event = 'http_request'
    record.safe_outcome = '4xx'
    record.safe_seconds = 0.1
    result = SafeJSONFormatter().format(record)
    assert 'SECRET' not in result and 'PRIVATE' not in result
    assert json.loads(result)['outcome'] == '4xx'


def test_unknown_log_event_not_serialized():
    record = logging.LogRecord('docflow', logging.INFO, '', 0, '', (), None)
    record.safe_event = 'PRIVATE_DATA'
    assert json.loads(SafeJSONFormatter().format(record))['event'] == 'application_log'


def test_body_replayed(client):
    response = client.post('/echo', json={'hello': 'world'})
    assert response.status_code == 200
    assert response.json() == {'hello': 'world'}


def test_declared_oversize_rejected(client):
    response = client.post('/echo', content=b'x' * 65)
    assert response.status_code == 413
    assert response.headers['x-content-type-options'] == 'nosniff'


def test_actual_oversize_rejected_even_with_false_length(client):
    response = client.post('/echo', content=b'x' * 65, headers={'Content-Length': '1'})
    assert response.status_code == 413


def test_chunked_oversize_rejected(client):
    response = client.post('/echo', content=iter([b'x' * 40, b'y' * 40]))
    assert response.status_code == 413


def test_security_headers(client):
    response = client.post('/echo', json={})
    assert response.headers['x-frame-options'] == 'DENY'
    assert response.headers['referrer-policy'] == 'no-referrer'
    assert 'no-store' in response.headers['cache-control']
    assert "default-src 'none'" in response.headers['content-security-policy']


@pytest.mark.parametrize('origin', ['*', 'https://example.com/path', 'https://user:pass@example.com'])
def test_unsafe_cors_configuration_rejected(origin):
    with pytest.raises(ValidationError, match='CORS origins'):
        Settings(APP_ENV='testing', ALLOWED_ORIGINS=origin)


def test_metrics_disabled(monkeypatch):
    monkeypatch.setattr(settings, 'INTERNAL_METRICS_TOKEN', None)
    assert TestClient(app).get('/internal/metrics').status_code == 404


def test_metrics_protected(monkeypatch):
    monkeypatch.setattr(settings, 'INTERNAL_METRICS_TOKEN', SecretStr('test-only-token'))
    client = TestClient(app)
    assert client.get('/internal/metrics').status_code == 403
    response = client.get('/internal/metrics', headers={'Authorization': 'Bearer test-only-token'})
    assert response.status_code == 200
    assert response.json()['scope'] == 'api_process'
    assert 'test-only-token' not in response.text
    assert '/internal/metrics' not in app.openapi()['paths']


def test_list_query_uses_bounded_page_and_indexable_dates():
    factory = MagicMock()
    session = factory.return_value.__enter__.return_value
    session.execute.return_value.scalar_one.return_value = 0
    session.execute.return_value.mappings.return_value.all.return_value = []
    repo = PostgresWorkspace(factory)
    repo.list(uuid4(), start=date(2026, 1, 1), end=date(2026, 1, 31))
    statements = [str(call.args[0]) for call in session.execute.call_args_list]
    assert len(statements) == 3  # tenant context + count + page, no per-row query
    assert all('LEFT JOIN invoices' not in sql for sql in statements)
    assert 'd.created_at >=' in statements[-1]
    assert 'd.created_at <' in statements[-1]
    assert 'LIMIT :limit OFFSET :offset' in statements[-1]


def test_local_health_latency_sample():
    client = TestClient(app)
    assert client.get('/health').status_code == 200
    samples = []
    for _ in range(50):
        start = perf_counter()
        assert client.get('/health').status_code == 200
        samples.append((perf_counter() - start) * 1000)
    samples.sort()
    print(f'LOCAL HEALTH: n=50 p50={samples[24]:.3f}ms p95={samples[47]:.3f}ms max={samples[-1]:.3f}ms')
