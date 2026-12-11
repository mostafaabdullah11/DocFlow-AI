
"""Persistent email ingestion with bounded thread context."""

import os

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import uuid4

from sqlalchemy import text

from app.integrations.connector_runtime import (
    CONTROL_FOLDER,
)

from app.integrations.email_classifier import (
    MailClassifierAdapter,
)

from app.integrations.mail_oauth import (
    open_envelope,
    seal,
)

from app.repositories.email_ingestion_repository import (
    EmailIngestionRepository,
)

from app.repositories.processing_jobs_repository import (
    tenant,
)

from app.schemas.email_contracts import (
    EmailProviderError,
)


class ReleaseEmailIngestionRepository(
    EmailIngestionRepository
):

    def acquire(
        self,
        company,
        connection,
        *,
        days=30,
    ):

        if not 1 <= days <= 90:

            raise ValueError(
                "Backfill must be between 1 and 90 days."
            )

        now = datetime.now(timezone.utc)

        params = {
            "company": company,
            "connection": connection,
            "token": str(uuid4()),
            "start": now - timedelta(days=days),
            "control": CONTROL_FOLDER,
        }

        with self.factory.begin() as session:

            tenant(session, company)

            row = session.execute(
                text("""
                    SELECT
                        account_label,
                        consented_by,
                        provider,
                        readiness

                    FROM external_connections

                    WHERE company_id=:company
                      AND id=:connection
                      AND disconnected_at IS NULL
                      AND provider IN (
                          'GMAIL',
                          'MICROSOFT365',
                          'IMAP'
                      )

                    FOR UPDATE
                """),
                params,
            ).mappings().one_or_none()

            if row is None:

                raise EmailProviderError(
                    "CONNECTION_UNAVAILABLE"
                )

            paused = session.execute(
                text("""
                    SELECT EXISTS (
                        SELECT 1

                        FROM sync_cursors

                        WHERE company_id=:company
                          AND connection_id=:connection
                          AND folder_key=:control
                          AND cursor_value='PAUSED'
                    )
                """),
                params,
            ).scalar_one()

            if paused:

                raise EmailProviderError(
                    "CONNECTION_PAUSED"
                )

            params["mailbox"] = row["account_label"]

            session.execute(
                text("""
                    INSERT INTO sync_cursors(
                        company_id,
                        connection_id,
                        mailbox,
                        folder_key,
                        history_start_at
                    )

                    VALUES (
                        :company,
                        :connection,
                        :mailbox,
                        'INBOX',
                        :start
                    )

                    ON CONFLICT(
                        company_id,
                        connection_id,
                        mailbox,
                        folder_key
                    )

                    DO NOTHING
                """),
                params,
            )

            cursor = session.execute(
                text("""
                    UPDATE sync_cursors

                    SET lease_owner=:token,

                        lease_until=(
                            now() + interval '5 minutes'
                        ),

                        history_start_at=COALESCE(
                            history_start_at,
                            :start
                        ),

                        updated_at=now()

                    WHERE company_id=:company
                      AND connection_id=:connection
                      AND mailbox=:mailbox
                      AND folder_key='INBOX'

                      AND (
                          lease_until IS NULL
                          OR lease_until<=now()
                      )

                    RETURNING
                        id,
                        cursor_value,
                        history_start_at,
                        watermark_at
                """),
                params,
            ).mappings().one_or_none()

            if cursor is None:

                raise EmailProviderError(
                    "SYNC_BUSY",
                    retryable=True,
                )

            return {
                **dict(row),
                **dict(cursor),
                "token": params["token"],
                "company": company,
                "connection": connection,
                "started": now,
            }

    def thread_context(
        self,
        session,
        lease,
        message,
    ):

        params = {
            "company": lease["company"],
            "connection": lease["connection"],
            "thread": message.thread_id,
            "message": message.provider_id,
            "received": message.received_at,
        }

        previous = session.execute(
            text("""
                SELECT
                    m.id,
                    m.rfc_message_id,
                    m.rfc_in_reply_to,
                    m.rfc_references,
                    m.subject,
                    m.sender_address,
                    m.received_at,
                    m.body_storage_ref

                FROM email_messages m

                JOIN email_threads t

                  ON t.company_id=m.company_id
                 AND t.id=m.thread_id

                WHERE m.company_id=:company
                  AND m.connection_id=:connection
                  AND t.provider_thread_id=:thread
                  AND m.provider_message_id<>:message
                  AND m.received_at<=:received
                  AND m.deleted_at IS NULL

                ORDER BY m.received_at DESC,m.id

                LIMIT 10
            """),
            params,
        ).mappings().all()

        result = []

        for item in reversed(previous):

            row = dict(item)

            envelope = row.pop(
                "body_storage_ref",
                None,
            )

            row["body"] = ""

            if envelope:

                try:

                    data = open_envelope({
                        "company_id": lease["company"],
                        "id": row["id"],
                        "provider": lease["provider"],
                        "credential_envelope_ref": envelope,
                    })

                    if data.get("kind") == "email_body":

                        row["body"] = str(
                            data.get("body", "")
                        )[:20_000]

                except EmailProviderError:

                    pass

            result.append(row)

        if not result:

            return result

        attachments = session.execute(
            text("""
                SELECT
                    email_message_id,
                    normalized_filename AS filename,
                    mime_type,
                    size_bytes AS size,
                    source_sha256 AS sha256

                FROM email_attachments

                WHERE company_id=:company

                  AND email_message_id=ANY(
                      CAST(:ids AS uuid[])
                  )

                ORDER BY email_message_id,id

                LIMIT 200
            """),
            {
                "company": lease["company"],
                "ids": [
                    item["id"]
                    for item in result
                ],
            },
        ).mappings().all()

        by_message = {}

        for attachment in attachments:

            item = dict(attachment)

            message_id = item.pop(
                "email_message_id"
            )

            item["mime_type"] = (
                item["mime_type"]
                or "application/octet-stream"
            )

            item["filename"] = (
                item["filename"]
                or "attachment"
            )

            by_message.setdefault(
                message_id,
                [],
            ).append(item)

        for row in result:

            row["attachments"] = by_message.get(
                row["id"],
                [],
            )[:20]

        return result

    def _message(
        self,
        session,
        lease,
        message,
        classify,
        counts,
    ):

        params = {
            "company": lease["company"],
            "connection": lease["connection"],
            "message": message.provider_id,
        }

        existing = session.execute(
            text("""
                SELECT id,deleted_at

                FROM email_messages

                WHERE company_id=:company
                  AND connection_id=:connection
                  AND provider_message_id=:message
            """),
            params,
        ).mappings().one_or_none()

        if (
            existing is not None
            and existing["deleted_at"] is not None
        ):

            return

        predictions = []

        earlier = []

        if isinstance(
            classify,
            MailClassifierAdapter,
        ):

            earlier = self.thread_context(
                session,
                lease,
                message,
            )

        def contextual_classifier(
            current,
            attachment,
        ):

            if isinstance(
                classify,
                MailClassifierAdapter,
            ):

                prediction = classify.evaluate(
                    current,
                    attachment,
                    earlier,
                )

                predictions.append(prediction)

                return classify.document_kind(
                    prediction
                )

            kind = classify(
                current,
                attachment,
            )

            if kind:

                predictions.append({
                    "label": (
                        "PURCHASE_ORDER"
                        if kind == "PO"
                        else kind
                    ),
                    "decision": "AUTO",
                })

            return kind

        super()._message(
            session,
            lease,
            message,
            contextual_classifier,
            counts,
        )

        stored_id = session.execute(
            text("""
                SELECT id

                FROM email_messages

                WHERE company_id=:company
                  AND connection_id=:connection
                  AND provider_message_id=:message
                  AND deleted_at IS NULL
            """),
            params,
        ).scalar_one_or_none()

        if stored_id is None:

            return

        body = message.body[:200_000]

        digest = (
            sha256(
                body.encode("utf-8")
            ).hexdigest()

            if body

            else None
        )

        envelope = None

        if (
            body
            and os.getenv(
                "DOCFLOW_CONNECTOR_ENCRYPTION_KEY"
            )
        ):

            envelope = seal(
                {
                    "company_id": lease["company"],
                    "id": stored_id,
                    "provider": lease["provider"],
                },
                {
                    "kind": "email_body",
                    "body": body,
                },
            )

        classification = None

        if predictions:

            labels = {
                item.get("label")
                for item in predictions
                if item.get("decision") == "AUTO"
            }

            if (
                len(labels) == 1
                and all(
                    item.get("decision") == "AUTO"
                    for item in predictions
                )
            ):

                classification = next(
                    iter(labels)
                )

            else:

                classification = "UNKNOWN"

        session.execute(
            text("""
                UPDATE email_messages

                SET rfc_in_reply_to=:reply,

                    rfc_references=:references,

                    body_digest=COALESCE(
                        :digest,
                        body_digest
                    ),

                    body_storage_ref=COALESCE(
                        :envelope,
                        body_storage_ref
                    ),

                    classification=COALESCE(
                        classification,
                        :classification
                    )

                WHERE company_id=:company
                  AND id=:message
                  AND deleted_at IS NULL
            """),
            {
                "company": lease["company"],
                "message": stored_id,
                "reply": message.in_reply_to,
                "references": list(
                    message.references
                ),
                "digest": digest,
                "envelope": envelope,
                "classification": classification,
            },
        )

    def mark_health(
        self,
        company,
        connection,
        *,
        readiness=None,
        error=None,
    ):

        allowed = {
            "MOCK_VERIFIED",
            "SANDBOX_VERIFIED",
            "LIVE_VERIFIED",
            "EXTERNAL_ACCESS_PENDING",
        }

        if (
            readiness is not None
            and readiness not in allowed
        ):

            raise ValueError(
                "Invalid connector readiness"
            )

        with self.factory.begin() as session:

            tenant(session, company)

            session.execute(
                text("""
                    UPDATE external_connections

                    SET last_error_category=:error,

                        readiness=COALESCE(
                            :readiness,
                            readiness
                        )

                    WHERE company_id=:company
                      AND id=:connection
                      AND disconnected_at IS NULL
                """),
                {
                    "company": company,
                    "connection": connection,
                    "readiness": readiness,
                    "error": error,
                },
            )
