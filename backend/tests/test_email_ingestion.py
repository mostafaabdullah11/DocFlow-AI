"""Deterministic provider and orchestration tests; no live accounts or database."""
import base64
from datetime import datetime, timezone
from unittest.mock import Mock
from uuid import uuid4

import pytest

from app.api.email_connections import ConnectRequest, ImportAttachmentRequest, SyncRequest
from app.integrations.email_providers import GmailProvider, GraphProvider, MockEmailProvider, decode_data
from app.schemas.email_contracts import EmailAttachment, EmailMessage, EmailPage, EmailProviderError
from app.services.email_sync_service import EmailSyncService, fetch_with_retry

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)
ATTACHMENT = EmailAttachment('a1', 'invoice.pdf', 'application/pdf', b'fixture')
MESSAGE = EmailMessage('m1', 't1', NOW, attachments=(ATTACHMENT,))
COUNTS = dict(messages=1, documents=0, duplicates=0, review=1, rejected=0)


def test_mock_pagination():
    provider = MockEmailProvider((MESSAGE, MESSAGE))
    first = provider.fetch_page(since=NOW, cursor=None, limit=1)
    second = provider.fetch_page(since=NOW, cursor=first.next_cursor, limit=1)
    assert first.has_more and not second.has_more
    assert first.messages == second.messages == (MESSAGE,)


def test_gmail_read_only_fetch():
    transport = Mock()
    raw = base64.urlsafe_b64encode(b'Subject: Invoice\r\nFrom: a@example.com\r\n\r\nHello').decode()
    transport.get.side_effect = [{'messages': [{'id': 'm1'}]},
                                 {'raw': raw, 'internalDate': str(int(NOW.timestamp()*1000)), 'threadId': 't1'}]
    page = GmailProvider(transport).fetch_page(since=NOW, cursor=None, limit=10)
    assert page.messages[0].subject == 'Invoice'
    assert transport.get.call_count == 2
    assert GmailProvider.SCOPES == ('https://www.googleapis.com/auth/gmail.readonly',)


def test_graph_read_only_fetch():
    transport = Mock()
    transport.get.return_value = {'value': [{'id': 'm1', 'receivedDateTime': NOW.isoformat(),
                                            'subject': 'Invoice', 'hasAttachments': False}]}
    page = GraphProvider(transport).fetch_page(since=NOW, cursor=None, limit=10)
    assert page.messages[0].provider_id == 'm1'
    assert GraphProvider.SCOPES == ('Mail.Read',)


@pytest.mark.parametrize('url', ['http://graph.microsoft.com/v1.0/me/messages',
                                 'https://evil.example/v1.0/me/messages'])
def test_graph_rejects_unsafe_cursor(url):
    with pytest.raises(EmailProviderError, match='INVALID_CURSOR'):
        GraphProvider.safe_link(url)


def test_decode_size_limit():
    with pytest.raises(EmailProviderError, match='CONTENT_TOO_LARGE'):
        decode_data(base64.b64encode(b'1234').decode(), maximum=3)


def test_retry_and_backoff():
    provider, sleeper = Mock(), Mock()
    page = EmailPage((), None, False)
    provider.fetch_page.side_effect = [EmailProviderError('TEMP', retryable=True),
                                       EmailProviderError('TEMP', retryable=True), page]
    assert fetch_with_retry(provider, since=NOW, cursor=None, limit=10, sleeper=sleeper) == page
    assert [c.args[0] for c in sleeper.call_args_list] == [1, 2]


def test_non_retryable_error():
    provider, sleeper = Mock(), Mock()
    provider.fetch_page.side_effect = EmailProviderError('DENIED')
    with pytest.raises(EmailProviderError, match='DENIED'):
        fetch_with_retry(provider, since=NOW, cursor=None, limit=10, sleeper=sleeper)
    assert provider.fetch_page.call_count == 1
    sleeper.assert_not_called()


def sync_repository():
    repo = Mock()
    repo.acquire.return_value = {'history_start_at': NOW, 'cursor_value': None}
    repo.save_page.return_value = COUNTS
    return repo


def test_sync_passes_tenant_and_never_guesses_kind():
    repo = sync_repository()
    company, connection = uuid4(), uuid4()
    result = EmailSyncService(repo).sync(company, connection, MockEmailProvider((MESSAGE,)))
    repo.acquire.assert_called_once_with(company, connection, days=30)
    assert repo.save_page.call_args.args[2](MESSAGE, ATTACHMENT) is None
    assert result['review'] == 1 and not result['has_more']
    repo.release.assert_called_once_with(repo.acquire.return_value)


def test_sync_bounded_pages():
    repo = sync_repository()
    result = EmailSyncService(repo).sync(uuid4(), uuid4(), MockEmailProvider((MESSAGE, MESSAGE)),
                                         page_size=1, max_pages=1)
    assert result['has_more'] and repo.save_page.call_count == 1


def test_sync_releases_on_error():
    repo, provider = sync_repository(), Mock()
    provider.fetch_page.side_effect = EmailProviderError('DENIED')
    with pytest.raises(EmailProviderError):
        EmailSyncService(repo).sync(uuid4(), uuid4(), provider)
    repo.release.assert_called_once()
    repo.save_page.assert_not_called()


def test_sync_invalid_cursor():
    repo, provider = sync_repository(), Mock()
    provider.fetch_page.return_value = EmailPage((), None, True)
    with pytest.raises(EmailProviderError, match='INVALID_CURSOR'):
        EmailSyncService(repo).sync(uuid4(), uuid4(), provider)
    repo.save_page.assert_not_called()
    repo.release.assert_called_once()


def test_manual_import_refetches_exact_attachment():
    repo = Mock()
    target = dict(processing_result='PENDING_REVIEW', received_at=NOW,
                  provider_message_id='m1', provider_attachment_id='a1')
    repo.review_target.return_value = target
    ids = [uuid4() for _ in range(5)]
    EmailSyncService(repo).import_reviewed(*ids, MockEmailProvider((MESSAGE,)), 'INVOICE')
    repo.review_target.assert_called_once_with(*ids[:4])
    repo.import_reviewed.assert_called_once_with(*ids, target, MESSAGE, ATTACHMENT, 'INVOICE')


def test_manual_import_missing_attachment():
    repo = Mock()
    repo.review_target.return_value = dict(processing_result='PENDING_REVIEW', received_at=NOW,
                                           provider_message_id='m1', provider_attachment_id='missing')
    with pytest.raises(EmailProviderError, match='ATTACHMENT_REFETCH_REQUIRED'):
        EmailSyncService(repo).import_reviewed(*[uuid4() for _ in range(5)],
                                                MockEmailProvider((MESSAGE,)), 'PO')
    repo.import_reviewed.assert_not_called()


@pytest.mark.parametrize('model, payload', [
    (ConnectRequest, dict(provider='GMAIL', account_label='test', consent=False)),
    (ConnectRequest, dict(provider='IMAP', account_label='test', consent=True, password='secret')),
    (SyncRequest, dict(days=91)),
    (ImportAttachmentRequest, dict(document_type='UNKNOWN')),
])
def test_request_validation(model, payload):
    with pytest.raises(ValueError):
        model.model_validate(payload)
