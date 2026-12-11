"""Tenant-scoped email persistence and atomic document/job ingestion (migration 127)."""
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

from fastapi import HTTPException
from sqlalchemy import text

from app.db.session import get_session_factory
from app.repositories.postgres_workspace_repository import lock_company, refresh_duplicates
from app.repositories.processing_jobs_repository import enqueue, tenant
from app.schemas.email_contracts import EmailProviderError
from app.services.file_service import clean_filename, inspect_file


class EmailIngestionRepository:
    def __init__(self, factory=None):
        self.factory = factory or get_session_factory()

    def acquire(self, company, connection, *, days=30):
        if not 1 <= days <= 90:
            raise ValueError('Backfill must be 1–90 days')
        token = str(uuid4())
        now = datetime.now(timezone.utc)
        p = {'company': company, 'connection': connection, 'token': token,
             'start': now - timedelta(days=days)}
        with self.factory.begin() as s:
            tenant(s, company)
            row = s.execute(text('''
                SELECT account_label, consented_by, provider, readiness
                FROM external_connections WHERE company_id=:company AND id=:connection
                  AND disconnected_at IS NULL AND provider IN ('GMAIL','MICROSOFT365','IMAP')
                FOR UPDATE
            '''), p).mappings().one_or_none()
            if row is None:
                raise EmailProviderError('CONNECTION_UNAVAILABLE')
            p['mailbox'] = row['account_label']
            s.execute(text('''
                INSERT INTO sync_cursors(company_id,connection_id,mailbox,folder_key,history_start_at)
                VALUES (:company,:connection,:mailbox,'INBOX',:start)
                ON CONFLICT(company_id,connection_id,mailbox,folder_key) DO NOTHING
            '''), p)
            cursor = s.execute(text('''
                UPDATE sync_cursors SET lease_owner=:token, lease_until=now()+interval '5 minutes',
                    history_start_at=COALESCE(history_start_at,:start), updated_at=now()
                WHERE company_id=:company AND connection_id=:connection AND mailbox=:mailbox
                  AND folder_key='INBOX' AND (lease_until IS NULL OR lease_until<=now())
                RETURNING id,cursor_value,history_start_at,watermark_at
            '''), p).mappings().one_or_none()
            if cursor is None:
                raise EmailProviderError('SYNC_BUSY', retryable=True)
            return {**dict(row), **dict(cursor), 'token': token, 'connection': connection,
                    'company': company, 'started': now}

    def reset_cursor(self, lease):
        # Reset only the owned cursor; preserve the search window and watermark.
        with self.factory.begin() as s:
            tenant(s, lease['company'])
            owned = s.execute(text("""
                UPDATE sync_cursors SET cursor_value=NULL,updated_at=now(),
                    lease_until=now()+interval '5 minutes'
                WHERE company_id=:company AND id=:id AND lease_owner=:token
                  AND lease_until>now() AND EXISTS (
                    SELECT 1 FROM external_connections c
                    WHERE c.company_id=:company AND c.id=:connection
                      AND c.disconnected_at IS NULL)
                RETURNING id
            """), lease).scalar_one_or_none()
            if owned is None:
                raise EmailProviderError('SYNC_LEASE_LOST', retryable=True)

    def release(self, lease):
        with self.factory.begin() as s:
            tenant(s, lease['company'])
            s.execute(text('''
                UPDATE sync_cursors SET lease_owner=NULL,lease_until=NULL,updated_at=now()
                WHERE company_id=:company AND id=:id AND lease_owner=:token
            '''), lease)

    def save_page(self, lease, page, classify):
        with self.factory.begin() as s:
            tenant(s, lease['company'])
            lock_company(s, lease['company'])
            active = s.execute(text('''
                SELECT id FROM external_connections WHERE company_id=:company AND id=:connection
                  AND disconnected_at IS NULL FOR UPDATE
            '''), lease).scalar_one_or_none()
            owned = s.execute(text('''
                SELECT id FROM sync_cursors WHERE company_id=:company AND id=:id
                  AND lease_owner=:token AND lease_until>now() FOR UPDATE
            '''), lease).scalar_one_or_none()
            if active is None or owned is None:
                raise EmailProviderError('SYNC_LEASE_LOST', retryable=True)
            counts = {'messages': 0, 'documents': 0, 'duplicates': 0, 'review': 0, 'rejected': 0}
            for message in page.messages:
                self._message(s, lease, message, classify, counts)
            # Keep the original search window while pagination is in progress.
            # On completion rescan a small overlap, including late arrivals.
            p = {**lease, 'cursor': page.next_cursor if page.has_more else None,
                 'next_start': max(lease['history_start_at'], lease['started'] - timedelta(minutes=5)),
                 'more': page.has_more}
            s.execute(text('''
                UPDATE sync_cursors SET cursor_value=:cursor,
                    history_start_at=CASE WHEN :more THEN history_start_at ELSE :next_start END,
                    watermark_at=CASE WHEN :more THEN watermark_at ELSE :started END,
                    lease_until=now()+interval '5 minutes',updated_at=now()
                WHERE company_id=:company AND id=:id AND lease_owner=:token
            '''), p)
            return counts

    def _message(self, s, lease, message, classify, counts):
        p = {**lease, 'thread': message.thread_id, 'subject': message.subject[:1000],
             'received': message.received_at, 'mid': message.provider_id,
             'rfc': message.rfc_message_id, 'sender': message.sender[:1000],
             'recipients': list(message.recipients)}
        thread = s.execute(text('''
            INSERT INTO email_threads(company_id,connection_id,provider_thread_id,subject,last_message_at)
            VALUES (:company,:connection,:thread,:subject,:received)
            ON CONFLICT(company_id,connection_id,provider_thread_id) DO UPDATE
                SET last_message_at=GREATEST(email_threads.last_message_at,EXCLUDED.last_message_at)
            RETURNING id
        '''), p).scalar_one()
        p['thread_id'] = thread
        mid = s.execute(text('''
            INSERT INTO email_messages(company_id,connection_id,thread_id,provider_message_id,
                rfc_message_id,sender_address,recipient_addresses,subject,received_at,direction)
            VALUES (:company,:connection,:thread_id,:mid,:rfc,:sender,:recipients,:subject,:received,'INBOUND')
            ON CONFLICT(company_id,connection_id,provider_message_id) DO UPDATE
                SET provider_message_id=EXCLUDED.provider_message_id RETURNING id
        '''), p).scalar_one()
        counts['messages'] += 1
        for attachment in message.attachments:
            self._attachment(s, lease, mid, message, attachment, classify, counts)

    def _attachment(self, s, lease, mid, message, attachment, classify, counts):
        digest = sha256(attachment.content).hexdigest()
        try:
            name = clean_filename(attachment.filename)
        except HTTPException:
            name = 'invalid-attachment'
        p = {**lease, 'message': mid, 'aid': attachment.provider_id, 'digest': digest,
             'mime': attachment.mime_type, 'size': len(attachment.content), 'name': name}
        row = s.execute(text('''
            INSERT INTO email_attachments(company_id,email_message_id,provider_attachment_id,
                source_sha256,mime_type,size_bytes,normalized_filename,processing_result)
            VALUES (:company,:message,:aid,:digest,:mime,:size,:name,'PENDING_REVIEW')
            ON CONFLICT(company_id,email_message_id,provider_attachment_id) DO UPDATE
                SET provider_attachment_id=EXCLUDED.provider_attachment_id
            RETURNING id,source_sha256
        '''), p).mappings().one()
        p['attachment'] = row['id']
        if row['source_sha256'].lower() != digest:
            raise EmailProviderError('ATTACHMENT_ID_CHANGED')
        existing = s.execute(text('''
            SELECT document_id FROM source_links WHERE company_id=:company
                AND source_kind='EMAIL_ATTACHMENT' AND source_id=:attachment LIMIT 1
        '''), p).scalar_one_or_none()
        if existing is not None:
            counts['duplicates'] += 1
            return
        try:
            if p['size'] > 10 * 1024 * 1024:
                raise HTTPException(413, 'Too large')
            pages = inspect_file(name, attachment.mime_type, attachment.content, 10)
        except HTTPException:
            self._mark(s, p, 'REJECTED')
            counts['rejected'] += 1
            return
        kind = classify(message, attachment)
        if kind not in ('INVOICE', 'PO'):
            self._mark(s, p, 'PENDING_REVIEW')
            counts['review'] += 1
            return
        existing = s.execute(text('''
            SELECT id FROM documents WHERE company_id=:company AND sha256=:digest
                AND doc_type=:kind ORDER BY created_at,id LIMIT 1
        '''), {**p, 'kind': kind}).scalar_one_or_none()
        document = existing or uuid4()
        p['document'] = document
        if existing is None:
            s.execute(text('''
                INSERT INTO documents(id,company_id,uploaded_by,doc_type,status,original_filename,
                    mime_type,size_bytes,sha256,file_data,page_count,created_at,updated_at)
                VALUES (:document,:company,:consented_by,:kind,'UPLOADED',:name,:mime,:size,
                    :digest,:content,:pages,clock_timestamp(),clock_timestamp())
            '''), {**p, 'kind': kind, 'content': attachment.content, 'pages': pages})
            refresh_duplicates(s, lease['company'], document, new_upload=True)
            s.execute(text('''
                UPDATE documents SET status='PROCESSING',updated_at=clock_timestamp()
                WHERE company_id=:company AND id=:document
            '''), p)
            enqueue(s, lease['company'], document, 'EXTRACT')
            counts['documents'] += 1
        else:
            counts['duplicates'] += 1
        s.execute(text('''
            INSERT INTO source_links(company_id,document_id,source_kind,source_id,linked_by)
            VALUES (:company,:document,'EMAIL_ATTACHMENT',:attachment,:consented_by)
            ON CONFLICT(company_id,document_id,source_kind,source_id,source_version) DO NOTHING
        '''), p)
        self._mark(s, p, 'LINKED')

    @staticmethod
    def _mark(s, p, result):
        s.execute(text('''
            UPDATE email_attachments SET processing_result=:result
            WHERE company_id=:company AND id=:attachment
        '''), {**p, 'result': result})

    @staticmethod
    def _review_target(s, company, connection, message, attachment, *, lock=False):
        sql = '''SELECT c.connected_at, c.consented_by, m.provider_message_id,
                        m.received_at, a.provider_attachment_id, a.source_sha256,
                        a.processing_result
                 FROM external_connections c JOIN email_messages m
                   ON m.company_id=c.company_id AND m.connection_id=c.id
                 JOIN email_attachments a ON a.company_id=m.company_id AND a.email_message_id=m.id
                 WHERE c.company_id=:company AND c.id=:connection AND m.id=:message
                   AND a.id=:attachment AND c.disconnected_at IS NULL AND m.deleted_at IS NULL
                   AND c.provider IN ('GMAIL','MICROSOFT365','IMAP')'''
        if lock:
            sql += ' FOR UPDATE OF c,m,a'
        row = s.execute(text(sql), dict(company=company, connection=connection,
                                      message=message, attachment=attachment)).mappings().one_or_none()
        if row is None:
            raise EmailProviderError('ATTACHMENT_UNAVAILABLE')
        return dict(row)

    def review_target(self, company, connection, message, attachment):
        with self.factory.begin() as s:
            tenant(s, company)
            return self._review_target(s, company, connection, message, attachment)

    def import_reviewed(self, company, connection, message_id, attachment_id, actor,
                        expected, message, attachment, kind):
        if kind not in ('INVOICE', 'PO'):
            raise ValueError('Unsupported document type')
        with self.factory.begin() as s:
            tenant(s, company)
            lock_company(s, company)
            target = self._review_target(s, company, connection, message_id, attachment_id, lock=True)
            if target['connected_at'] != expected['connected_at']:
                raise EmailProviderError('CONNECTION_UNAVAILABLE')
            if (message.provider_id != target['provider_message_id']
                    or attachment.provider_id != target['provider_attachment_id']
                    or sha256(attachment.content).hexdigest() != target['source_sha256'].lower()):
                raise EmailProviderError('ATTACHMENT_ID_CHANGED')
            if target['processing_result'] not in ('PENDING_REVIEW', 'LINKED'):
                raise EmailProviderError('ATTACHMENT_NOT_REVIEWABLE')
            counts = dict(messages=0, documents=0, duplicates=0, review=0, rejected=0)
            self._attachment(s, dict(company=company, connection=connection, consented_by=actor),
                             message_id, message, attachment, lambda *_: kind, counts)
            row = s.execute(text('''SELECT a.processing_result,
                     (SELECT l.document_id FROM source_links l WHERE l.company_id=a.company_id
                       AND l.source_kind='EMAIL_ATTACHMENT' AND l.source_id=a.id
                       ORDER BY l.linked_at DESC LIMIT 1) AS document_id
                     FROM email_attachments a WHERE a.company_id=:company AND a.id=:attachment'''),
                            dict(company=company, attachment=attachment_id)).mappings().one()
            return dict(row)
