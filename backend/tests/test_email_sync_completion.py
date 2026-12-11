"""Deterministic tests for scheduled sync, cursor reset and mail classification."""
import json
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.integrations.email_classifier import MailClassifierAdapter
from app.integrations.email_providers import IMAPProvider
from app.schemas.email_contracts import EmailAttachment, EmailMessage, EmailPage, EmailProviderError
from app.services.email_sync_service import EmailSyncService
from app.services.email_sync_worker import EmailSyncWorker

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
ATTACHMENT = EmailAttachment('a', 'invoice.pdf', 'application/pdf', b'fixture')
MESSAGE = EmailMessage('m', 't', NOW, attachments=(ATTACHMENT,))
COUNTS = dict(messages=0, documents=0, duplicates=0, review=0, rejected=0)


def repository():
    repo = Mock()
    repo.acquire.return_value = {'history_start_at': NOW, 'cursor_value': 'old'}
    repo.save_page.return_value = COUNTS
    return repo


@pytest.mark.parametrize('category', ['CURSOR_EXPIRED', 'CURSOR_RESET_REQUIRED'])
def test_expired_cursor_restarts_once(category):
    repo, provider = repository(), Mock()
    provider.fetch_page.side_effect = [EmailProviderError(category), EmailPage((), None, False)]
    EmailSyncService(repo).sync(uuid4(), uuid4(), provider)
    repo.reset_cursor.assert_called_once_with(repo.acquire.return_value)
    assert [c.kwargs['cursor'] for c in provider.fetch_page.call_args_list] == ['old', None]
    assert all(c.kwargs['since'] == NOW for c in provider.fetch_page.call_args_list)
    repo.release.assert_called_once()


def test_cursor_reset_is_bounded():
    repo, provider = repository(), Mock()
    provider.fetch_page.side_effect = EmailProviderError('CURSOR_EXPIRED')
    with pytest.raises(EmailProviderError, match='CURSOR_EXPIRED'):
        EmailSyncService(repo).sync(uuid4(), uuid4(), provider)
    assert provider.fetch_page.call_count == 2
    repo.reset_cursor.assert_called_once()
    repo.release.assert_called_once()


def test_unsafe_cursor_is_not_reset():
    repo, provider = repository(), Mock()
    provider.fetch_page.side_effect = EmailProviderError('INVALID_CURSOR')
    with pytest.raises(EmailProviderError):
        EmailSyncService(repo).sync(uuid4(), uuid4(), provider)
    repo.reset_cursor.assert_not_called()


def imap_client():
    client = Mock()
    client.select.return_value = ('OK', [b'1'])
    client.response.return_value = ('UIDVALIDITY', [b'12'])
    return client


def test_imap_read_only_and_peek():
    client = imap_client()
    client.uid.side_effect = [('OK', [b'7 8']),
                              ('OK', [b'7 (RFC822.SIZE 50 INTERNALDATE "01-Dec-2026 12:00:00 +0000")']),
                              ('OK', [(b'7', b'Subject: Invoice\r\n\r\nHello')])]
    page = IMAPProvider(client).fetch_page(since=NOW, cursor=None, limit=1)
    client.select.assert_called_once_with('INBOX', readonly=True)
    assert page.messages[0].provider_id == '12:7'
    assert page.has_more and json.loads(page.next_cursor)['uid'] == 7
    assert client.uid.call_args.args == ('FETCH', '7', '(BODY.PEEK[])')


def test_imap_uidvalidity_change():
    client = imap_client()
    with pytest.raises(EmailProviderError, match='CURSOR_RESET_REQUIRED'):
        IMAPProvider(client).fetch_page(since=NOW, cursor='{"validity":"11","uid":7}', limit=1)
    client.uid.assert_not_called()


def test_imap_search_failure_retryable():
    client = imap_client()
    client.uid.return_value = ('NO', [])
    with pytest.raises(EmailProviderError) as exc:
        IMAPProvider(client).fetch_page(since=NOW, cursor=None, limit=1)
    assert exc.value.retryable


@pytest.mark.parametrize('label,kind', [('INVOICE', 'INVOICE'), ('PURCHASE_ORDER', 'PO'), ('CREDIT_NOTE', None)])
def test_classifier_mapping(label, kind):
    adapter = MailClassifierAdapter(lambda *_: dict(label=label, decision='AUTO', confidence=.95))
    assert adapter(MESSAGE, ATTACHMENT) == kind


@pytest.mark.parametrize('result', [dict(decision='REVIEW_REQUIRED', label='INVOICE', confidence=.99),
                                    dict(decision='AUTO', label='INVOICE', confidence=.7),
                                    dict(decision='AUTO', label='INVOICE', confidence=.99, flags=['FORWARDED'])])
def test_classifier_abstains(result):
    assert MailClassifierAdapter(lambda *_: result)(MESSAGE, ATTACHMENT) is None


def test_worker_skips_disconnected_and_isolates_errors():
    repo, service, factory = Mock(), Mock(), Mock()
    company, first, second, third = [uuid4() for _ in range(4)]
    repo.list.return_value = [dict(id=first, disconnected_at=NOW), dict(id=second), dict(id=third)]
    repo.get.side_effect = [EmailProviderError('EXTERNAL_ACCESS_PENDING'), {'id': third}]
    result = EmailSyncWorker(factory, repository=repo, service=service).run_once(company)
    assert result == {'synced': 1, 'skipped': 2, 'failed': 0}
    assert service.sync.call_args.args[:2] == (company, third)
    assert repo.get.call_count == 2
