"""Read-only connection lifecycle and inbox queries scoped by tenant."""
from sqlalchemy import text

from app.db.session import get_session_factory
from app.repositories.processing_jobs_repository import tenant
from app.schemas.email_contracts import EmailProviderError


class EmailConnectionsRepository:
    def __init__(self, factory=None):
        self.factory = factory or get_session_factory()

    def connect(self, company, actor, provider, label, scopes):
        with self.factory.begin() as s:
            tenant(s, company)
            row = s.execute(text('''
                INSERT INTO external_connections(company_id,provider,account_label,consented_by,scopes)
                VALUES (:company,:provider,:label,:actor,:scopes)
                ON CONFLICT(company_id,provider,account_label) DO UPDATE SET
                    consented_by=EXCLUDED.consented_by, scopes=EXCLUDED.scopes,
                    disconnected_at=NULL, connected_at=now(), credential_envelope_ref=NULL,
                    readiness='EXTERNAL_ACCESS_PENDING',last_error_category=NULL
                WHERE external_connections.disconnected_at IS NOT NULL
                RETURNING id,provider,account_label,readiness,scopes,connected_at
            '''), dict(company=company, actor=actor, provider=provider, label=label,
                       scopes=list(scopes))).mappings().one_or_none()
            if row is None:
                raise EmailProviderError('CONNECTION_EXISTS')
            return dict(row)

    def list(self, company):
        with self.factory.begin() as s:
            tenant(s, company)
            rows = s.execute(text('''
                SELECT id,provider,account_label,readiness,scopes,connected_at,
                       disconnected_at,last_error_category
                FROM external_connections WHERE company_id=:company
                  AND provider IN ('GMAIL','MICROSOFT365','IMAP') ORDER BY connected_at DESC
            '''), {'company': company}).mappings().all()
            return [dict(r) for r in rows]

    def get(self, company, connection):
        with self.factory.begin() as s:
            tenant(s, company)
            row = s.execute(text('''
                SELECT id,company_id,provider,account_label,readiness,scopes,credential_envelope_ref
                FROM external_connections WHERE company_id=:company AND id=:connection
                  AND disconnected_at IS NULL AND provider IN ('GMAIL','MICROSOFT365','IMAP')
            '''), dict(company=company, connection=connection)).mappings().one_or_none()
            if row is None:
                raise EmailProviderError('CONNECTION_UNAVAILABLE')
            return dict(row)

    def disconnect(self, company, connection):
        with self.factory.begin() as s:
            tenant(s, company)
            result = s.execute(text('''
                UPDATE external_connections SET disconnected_at=now(),credential_envelope_ref=NULL,
                    readiness='EXTERNAL_ACCESS_PENDING'
                WHERE company_id=:company AND id=:connection AND disconnected_at IS NULL
                  AND provider IN ('GMAIL','MICROSOFT365','IMAP') RETURNING id
            '''), dict(company=company, connection=connection)).scalar_one_or_none()
            if result is None:
                raise EmailProviderError('CONNECTION_UNAVAILABLE')
            s.execute(text('''UPDATE sync_cursors SET lease_owner=NULL,lease_until=NULL
                WHERE company_id=:company AND connection_id=:connection'''),
                dict(company=company, connection=connection))

    def inbox(self, company, connection, *, limit, offset):
        with self.factory.begin() as s:
            tenant(s, company)
            rows = s.execute(text('''
                SELECT id,thread_id,subject,sender_address,received_at,classification
                FROM email_messages WHERE company_id=:company AND connection_id=:connection
                  AND deleted_at IS NULL ORDER BY received_at DESC NULLS LAST,id
                LIMIT :limit OFFSET :offset
            '''), dict(company=company, connection=connection, limit=limit, offset=offset)).mappings().all()
            return [dict(r) for r in rows]

    def attachments(self, company, connection, message):
        with self.factory.begin() as s:
            tenant(s, company)
            rows = s.execute(text('''
                SELECT a.id,a.normalized_filename,a.mime_type,a.size_bytes,a.processing_result,
                       (SELECT l.document_id FROM source_links l WHERE l.company_id=a.company_id
                        AND l.source_kind='EMAIL_ATTACHMENT' AND l.source_id=a.id
                        ORDER BY l.linked_at DESC LIMIT 1) AS document_id
                FROM email_attachments a JOIN email_messages m
                    ON m.company_id=a.company_id AND m.id=a.email_message_id
                WHERE a.company_id=:company AND m.connection_id=:connection AND m.id=:message
                AND m.deleted_at IS NULL ORDER BY a.id
            '''), dict(company=company, connection=connection, message=message)).mappings().all()
            return [dict(r) for r in rows]
