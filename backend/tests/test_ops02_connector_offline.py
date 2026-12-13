"""Offline, no-DB contract tests for OPS-02 L/M/N/O integration boundaries."""
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.integrations.offline_fixture_provider import (
    OfflineFixtureProvider,
    offline_fixture_provider,
)
from app.schemas.email_contracts import EmailProviderError
from app.services.email_sync_worker import EmailSyncWorker
from app.services.email_sync_service import fetch_with_retry
from app.integrations.mail_oauth import pkce_challenge

SINCE = datetime(2026, 1, 1, tzinfo=timezone.utc)


@pytest.mark.parametrize('provider', ['gmail', 'graph', 'imap'])
def test_two_pages_are_synthetic_and_network_free(provider):
    adapter = OfflineFixtureProvider(provider)
    first = adapter.fetch_page(since=SINCE, cursor=None, limit=20)
    second = adapter.fetch_page(since=SINCE, cursor=first.next_cursor, limit=20)
    assert len(first.messages) == len(second.messages) == 1
    assert first.has_more and not second.has_more
    assert 'synthetic' in first.messages[0].provider_id
    assert 'synthetic' in first.messages[0].body.lower()


@pytest.mark.parametrize('scenario,category,retry', [
    ('rate_limited', 'RATE_LIMITED', True),
    ('timeout', 'PROVIDER_TIMEOUT', True),
    ('revoked', 'CONNECTION_UNAVAILABLE', False),
    ('cursor_invalid', 'CURSOR_EXPIRED', False),
    ('malformed', 'INVALID_PROVIDER_DATA', False),
])
def test_provider_errors_are_explicit(scenario, category, retry):
    with pytest.raises(EmailProviderError) as exc:
        OfflineFixtureProvider('gmail', scenario=scenario).fetch_page(
            since=SINCE, cursor=None, limit=20
        )
    assert exc.value.category == category
    assert exc.value.retryable is retry


def test_factory_is_fail_closed_without_opt_in(monkeypatch):
    monkeypatch.delenv('DOCFLOW_OFFLINE_FIXTURES', raising=False)
    with pytest.raises(EmailProviderError, match='OFFLINE_FIXTURES_DISABLED'):
        offline_fixture_provider({'provider': 'GMAIL'})


def test_mock_factory_supports_microsoft_alias(monkeypatch):
    monkeypatch.setenv('DOCFLOW_OFFLINE_FIXTURES', '1')
    adapter = offline_fixture_provider({'provider': 'MICROSOFT365'})
    assert adapter.provider == 'graph'


def test_invalid_cursor_never_fetches_network():
    with pytest.raises(EmailProviderError, match='INVALID_CURSOR'):
        OfflineFixtureProvider('gmail').fetch_page(
            since=SINCE, cursor='https://attacker.invalid', limit=20
        )


def test_worker_exercises_real_orchestrator_with_injected_fake_service():
    company, connection = uuid4(), uuid4()
    repository = Mock()
    repository.list.return_value = [{'id': connection}]
    repository.get.return_value = {'id': connection, 'provider': 'GMAIL'}
    service = Mock()
    worker = EmailSyncWorker(
        provider_factory=lambda conn: OfflineFixtureProvider('gmail'),
        repository=repository, service=service, classify=lambda *_: None,
    )
    assert worker.run_once(company) == {'synced': 1, 'skipped': 0, 'failed': 0}
    provider = service.sync.call_args.args[2]
    assert provider.fetch_page(since=SINCE, cursor=None, limit=20).has_more
    service.sync.assert_called_once()


def test_oauth_pkce_is_standards_based():
    assert pkce_challenge('dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk') == (
        'E9Melhoa2OwvFrEMTJguCHaoeK1t8URWbuGJSstw-cM'
    )
