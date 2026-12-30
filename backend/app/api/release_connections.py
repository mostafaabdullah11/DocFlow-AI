
"""Tenant-scoped integration management."""

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
)

from pydantic import BaseModel, ConfigDict, Field

from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    rows,
    scoped,
)

from app.api.live_features import audit

from app.api.workflow import CurrentUser

from app.core.permissions import check_permission

from app.integrations.connector_runtime import (
    CONTROL_FOLDER,
    deployment_reference,
)

from app.integrations.mail_oauth import (
    describe_mail_connection,
    open_envelope,
)

from app.schemas.email_contracts import (
    EmailProviderError,
)


router = APIRouter(
    tags=["Integration Management v2"]
)


MAIL_PROVIDERS = {
    "GMAIL",
    "MICROSOFT365",
    "IMAP",
}


class EtaConnectionInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    account_label: str = Field(
        min_length=1,
        max_length=254,
    )

    consent: Literal[True]


class BackfillInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    days: int = Field(
        default=30,
        ge=1,
        le=90,
    )


class RetentionInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    older_than_days: int = Field(
        ge=1,
        le=3650,
    )

    confirm: Literal[True]


def manage(user):

    check_permission(
        user.role,
        "company:settings",
    )


def connection_row(
    session,
    user,
    connection_id,
    *,
    active=True,
):

    row = session.execute(
        text("""
            SELECT
                id,
                company_id,
                provider,
                account_label,
                readiness,
                disconnected_at

            FROM external_connections

            WHERE company_id=:company
              AND id=:connection
              AND COALESCE(
                  (to_jsonb(external_connections)->>'deleted_at') IS NULL,
                  TRUE
              )

            FOR UPDATE
        """),
        {
            "company": user.company_id,
            "connection": connection_id,
        },
    ).mappings().one_or_none()

    if row is None or (
        active
        and row["disconnected_at"] is not None
    ):

        raise HTTPException(
            404,
            "Connection not found.",
        )

    return dict(row)


def invalidate_leases(
    session,
    company,
    connection,
):

    session.execute(
        text("""
            UPDATE sync_cursors

            SET lease_owner=NULL,
                lease_until=NULL,
                updated_at=now()

            WHERE company_id=:company
              AND connection_id=:connection
              AND folder_key='INBOX'
        """),
        {
            "company": company,
            "connection": connection,
        },
    )


@router.get("/connections")
def list_connections(
    user: CurrentUser,
    response: Response,
):

    manage(user)

    private(response)

    with scoped(user) as session:

        result = rows(
            session,
            """
            SELECT
                c.id,
                c.company_id,
                c.provider,
                c.account_label,
                c.readiness,
                c.scopes,
                c.connected_at,
                c.disconnected_at,
                c.last_error_category,
                c.credential_envelope_ref,

                EXISTS (
                    SELECT 1
                    FROM sync_cursors p

                    WHERE p.company_id=c.company_id
                      AND p.connection_id=c.id
                      AND p.folder_key=:control
                      AND p.cursor_value='PAUSED'
                ) AS paused,

                (
                    SELECT max(s.watermark_at)
                    FROM sync_cursors s

                    WHERE s.company_id=c.company_id
                      AND s.connection_id=c.id
                      AND s.folder_key='INBOX'
                ) AS last_sync_at

            FROM external_connections c

            WHERE c.company_id=:company
              AND COALESCE(
                  (to_jsonb(c)->>'deleted_at') IS NULL,
                  TRUE
              )

            ORDER BY c.connected_at DESC,c.id
            """,
            {
                "company": user.company_id,
                "control": CONTROL_FOLDER,
            },
        )

    enriched = [
        (
            describe_mail_connection(item)
            if item["provider"] in MAIL_PROVIDERS
            else {k: v for k, v in item.items() if k != "credential_envelope_ref"}
        )
        for item in result
    ]

    return payload({
        "items": enriched,
        "read_only": True,
    })


@router.post(
    "/eta/connections",
    status_code=201,
)
def create_eta_connection(
    body: EtaConnectionInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    manage(user)

    private(response)

    connection_id = uuid4()

    params = {
        "id": connection_id,
        "company": user.company_id,
        "actor": user.id,
        "label": body.account_label,
        "reference": deployment_reference(
            "ETA",
            user.company_id,
            connection_id,
        ),
    }

    with scoped(user) as session:

        existing = session.execute(
            text("""
                SELECT id,disconnected_at

                FROM external_connections

                WHERE company_id=:company
                  AND provider='ETA'
                  AND account_label=:label

                FOR UPDATE
            """),
            params,
        ).mappings().one_or_none()

        if existing:

            if existing["disconnected_at"] is None:

                raise HTTPException(
                    409,
                    "Connection already exists.",
                )

            connection_id = existing["id"]

            params["id"] = connection_id

            params["reference"] = deployment_reference(
                "ETA",
                user.company_id,
                connection_id,
            )

            session.execute(
                text("""
                    UPDATE external_connections

                    SET disconnected_at=NULL,
                        connected_at=now(),
                        consented_by=:actor,
                        credential_envelope_ref=:reference,
                        readiness='EXTERNAL_ACCESS_PENDING',
                        last_error_category=NULL

                    WHERE company_id=:company
                      AND id=:id
                """),
                params,
            )

        else:

            session.execute(
                text("""
                    INSERT INTO external_connections(
                        id,
                        company_id,
                        provider,
                        account_label,
                        consented_by,
                        credential_envelope_ref,
                        scopes,
                        readiness
                    )

                    VALUES (
                        :id,
                        :company,
                        'ETA',
                        :label,
                        :actor,
                        :reference,
                        ARRAY['DOCUMENTS_READ'],
                        'EXTERNAL_ACCESS_PENDING'
                    )
                """),
                params,
            )

        audit(
            session,
            user,
            request,
            "eta.connect",
            "external_connection",
            connection_id,
        )

    return {
        "id": connection_id,
        "provider": "ETA",
        "readiness": "EXTERNAL_ACCESS_PENDING",
        "requires_deployment_credentials": True,
        "read_only": True,
    }


@router.get(
    "/connections/{connection_id}/health"
)
def connection_health(
    connection_id: UUID,
    user: CurrentUser,
    response: Response,
):

    manage(user)

    private(response)

    with scoped(user) as session:

        connection = connection_row(
            session,
            user,
            connection_id,
            active=False,
        )

        health = session.execute(
            text("""
                SELECT
                    c.last_error_category,

                    (
                        SELECT max(s.watermark_at)
                        FROM sync_cursors s

                        WHERE s.company_id=c.company_id
                          AND s.connection_id=c.id
                          AND s.folder_key='INBOX'
                    ) AS last_sync_at,

                    EXISTS (
                        SELECT 1
                        FROM sync_cursors p

                        WHERE p.company_id=c.company_id
                          AND p.connection_id=c.id
                          AND p.folder_key=:control
                          AND p.cursor_value='PAUSED'
                    ) AS paused

                FROM external_connections c

                WHERE c.company_id=:company
                  AND c.id=:connection
            """),
            {
                "company": user.company_id,
                "connection": connection_id,
                "control": CONTROL_FOLDER,
            },
        ).mappings().one()

    return payload({
        "connection": connection,
        **dict(health),
        "read_only": True,
    })


def change_pause(
    connection_id,
    user,
    request,
    *,
    paused,
):

    manage(user)

    with scoped(user) as session:

        connection = connection_row(
            session,
            user,
            connection_id,
        )

        if connection["provider"] not in MAIL_PROVIDERS:

            raise HTTPException(
                409,
                "Pause is supported for email connectors.",
            )

        params = {
            "company": user.company_id,
            "connection": connection_id,
            "mailbox": connection["account_label"],
            "folder": CONTROL_FOLDER,
            "state": (
                "PAUSED"
                if paused
                else "ACTIVE"
            ),
        }

        session.execute(
            text("""
                INSERT INTO sync_cursors(
                    company_id,
                    connection_id,
                    mailbox,
                    folder_key,
                    cursor_value
                )

                VALUES (
                    :company,
                    :connection,
                    :mailbox,
                    :folder,
                    :state
                )

                ON CONFLICT(
                    company_id,
                    connection_id,
                    mailbox,
                    folder_key
                )

                DO UPDATE SET

                    cursor_value=EXCLUDED.cursor_value,

                    updated_at=now()
            """),
            params,
        )

        if paused:

            invalidate_leases(
                session,
                user.company_id,
                connection_id,
            )

        audit(
            session,
            user,
            request,
            (
                "connection.pause"
                if paused
                else "connection.resume"
            ),
            "external_connection",
            connection_id,
        )

    return {
        "connection_id": connection_id,
        "paused": paused,
    }


@router.post(
    "/connections/{connection_id}/pause"
)
@router.post(
    "/email/connections/{connection_id}/pause"
)
def pause_connection(
    connection_id: UUID,
    user: CurrentUser,
    request: Request,
):

    return change_pause(
        connection_id,
        user,
        request,
        paused=True,
    )


@router.post(
    "/connections/{connection_id}/resume"
)
@router.post(
    "/email/connections/{connection_id}/resume"
)
def resume_connection(
    connection_id: UUID,
    user: CurrentUser,
    request: Request,
):

    return change_pause(
        connection_id,
        user,
        request,
        paused=False,
    )


@router.post(
    "/email/connections/{connection_id}/backfill"
)
def request_backfill(
    connection_id: UUID,
    body: BackfillInput,
    user: CurrentUser,
    request: Request,
):

    manage(user)

    start = (
        datetime.now(timezone.utc)
        - timedelta(days=body.days)
    )

    with scoped(user) as session:

        connection = connection_row(
            session,
            user,
            connection_id,
        )

        if connection["provider"] not in MAIL_PROVIDERS:

            raise HTTPException(
                409,
                "Email connection required.",
            )

        invalidate_leases(
            session,
            user.company_id,
            connection_id,
        )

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

                DO UPDATE SET
                    cursor_value=NULL,
                    history_start_at=:start,
                    watermark_at=NULL,
                    lease_owner=NULL,
                    lease_until=NULL,
                    updated_at=now()
            """),
            {
                "company": user.company_id,
                "connection": connection_id,
                "mailbox": connection["account_label"],
                "start": start,
            },
        )

        audit(
            session,
            user,
            request,
            "connection.backfill_requested",
            "external_connection",
            connection_id,
        )

    return {
        "connection_id": connection_id,
        "history_start_at": start,
        "state": "BACKFILL_REQUESTED",
    }


def purge_mail(
    session,
    company,
    connection,
    *,
    cutoff=None,
):

    params = {
        "company": company,
        "connection": connection,
        "cutoff": cutoff,
    }

    session.execute(
        text("""
            UPDATE email_attachments a

            SET content_storage_ref=NULL

            FROM email_messages m

            WHERE a.company_id=m.company_id
              AND a.email_message_id=m.id
              AND m.company_id=:company
              AND m.connection_id=:connection

              AND (
                  CAST(:cutoff AS timestamptz) IS NULL

                  OR m.received_at<:cutoff
              )
        """),
        params,
    )

    deleted = session.execute(
        text("""
            UPDATE email_messages

            SET body_storage_ref=NULL,
                subject=NULL,
                sender_address=NULL,
                recipient_addresses=NULL,
                rfc_in_reply_to=NULL,
                rfc_references=NULL,
                deleted_at=now()

            WHERE company_id=:company
              AND connection_id=:connection
              AND deleted_at IS NULL

              AND (
                  CAST(:cutoff AS timestamptz) IS NULL

                  OR received_at<:cutoff
              )

            RETURNING id
        """),
        params,
    ).scalars().all()

    session.execute(
        text("""
            UPDATE email_threads t

            SET subject=NULL

            WHERE company_id=:company
              AND connection_id=:connection

              AND NOT EXISTS (
                  SELECT 1
                  FROM email_messages m

                  WHERE m.company_id=t.company_id
                    AND m.thread_id=t.id
                    AND m.deleted_at IS NULL
              )
        """),
        params,
    )

    return len(deleted)


@router.post(
    "/email/connections/{connection_id}/retention"
)
def apply_retention(
    connection_id: UUID,
    body: RetentionInput,
    user: CurrentUser,
    request: Request,
):

    manage(user)

    cutoff = (
        datetime.now(timezone.utc)
        - timedelta(
            days=body.older_than_days
        )
    )

    with scoped(user) as session:

        connection = connection_row(
            session,
            user,
            connection_id,
            active=False,
        )

        if connection["provider"] not in MAIL_PROVIDERS:

            raise HTTPException(
                409,
                "Email connection required.",
            )

        invalidate_leases(
            session,
            user.company_id,
            connection_id,
        )

        deleted = purge_mail(
            session,
            user.company_id,
            connection_id,
            cutoff=cutoff,
        )

        audit(
            session,
            user,
            request,
            "connection.retention",
            "external_connection",
            connection_id,
        )

    return {
        "messages_deleted": deleted,
        "financial_documents_preserved": True,
    }


@router.post(
    "/connections/{connection_id}/disconnect",
    status_code=204,
)
@router.post(
    "/email/connections/{connection_id}/disconnect",
    status_code=204,
)
def disconnect(
    connection_id: UUID,
    user: CurrentUser,
    request: Request,
    purge: bool = Query(False),
):

    manage(user)

    with scoped(user) as session:

        connection = connection_row(
            session,
            user,
            connection_id,
        )

        invalidate_leases(
            session,
            user.company_id,
            connection_id,
        )

        session.execute(
            text("""
                UPDATE external_connections

                SET disconnected_at=now(),
                    credential_envelope_ref=NULL,
                    readiness='EXTERNAL_ACCESS_PENDING'

                WHERE company_id=:company
                  AND id=:connection
            """),
            {
                "company": user.company_id,
                "connection": connection_id,
            },
        )

        if (
            purge
            and connection["provider"] in MAIL_PROVIDERS
        ):

            purge_mail(
                session,
                user.company_id,
                connection_id,
            )

        audit(
            session,
            user,
            request,
            "connection.disconnect",
            "external_connection",
            connection_id,
        )

    return Response(
        status_code=204
    )


@router.delete(
    "/connections/{connection_id}",
    status_code=204,
)
@router.delete(
    "/email/connections/{connection_id}",
    status_code=204,
)
def delete_connection(
    connection_id: UUID,
    user: CurrentUser,
    request: Request,
):

    manage(user)

    with scoped(user) as session:

        connection = connection_row(
            session,
            user,
            connection_id,
            active=False,
        )

        invalidate_leases(
            session,
            user.company_id,
            connection_id,
        )

        if connection["provider"] in MAIL_PROVIDERS:
            session.execute(
                text(
                    "SELECT connection_purge_content(:connection, :actor, 'Mailbox connection deleted')"
                ),
                {
                    "connection": connection_id,
                    "actor": user.id,
                },
            )

        session.execute(
            text("""
                UPDATE external_connections
                SET disconnected_at = COALESCE(disconnected_at, now()),
                    deleted_at = now(),
                    credential_envelope_ref = NULL,
                    readiness = 'EXTERNAL_ACCESS_PENDING'
                WHERE company_id = :company
                  AND id = :connection
            """),
            {
                "company": user.company_id,
                "connection": connection_id,
            },
        )

        audit(
            session,
            user,
            request,
            "connection.delete",
            "external_connection",
            connection_id,
        )

    return Response(
        status_code=204
    )


@router.get("/inbox")
def unified_inbox(
    user: CurrentUser,
    response: Response,

    source: Literal[
        "GMAIL",
        "MICROSOFT365",
        "IMAP",
    ] | None = None,

    sender: str = Query(
        "",
        max_length=254,
    ),

    classification: str | None = Query(
        None,
        max_length=50,
    ),

    needs_review: bool | None = None,

    date_from: datetime | None = None,

    date_to: datetime | None = None,

    page: int = Query(1, ge=1),

    size: int = Query(
        20,
        ge=1,
        le=100,
    ),
):

    manage(user)

    private(response)

    params = {
        "company": user.company_id,
        "source": source,
        "sender": sender.strip(),
        "classification": classification,
        "review": needs_review,
        "from": date_from,
        "to": date_to,
        "offset": (page - 1) * size,
        "size": size,
    }

    with scoped(user) as session:

        result = rows(
            session,
            """
            SELECT
                m.id,
                m.thread_id,
                m.connection_id,
                m.subject,
                m.sender_address,
                m.received_at,
                m.classification,
                c.provider,

                m.body_storage_ref IS NOT NULL
                    AS body_available,

                EXISTS (
                    SELECT 1

                    FROM email_attachments a

                    WHERE a.company_id=m.company_id
                      AND a.email_message_id=m.id
                      AND a.processing_result='PENDING_REVIEW'
                ) AS needs_review

            FROM email_messages m

            JOIN external_connections c

              ON c.company_id=m.company_id
             AND c.id=m.connection_id

            WHERE m.company_id=:company
              AND m.deleted_at IS NULL

              AND (
                  CAST(:source AS text) IS NULL
                  OR c.provider=:source
              )

              AND strpos(
                  lower(COALESCE(m.sender_address,'')),
                  lower(:sender)
              )>0

              AND (
                  CAST(:classification AS text) IS NULL
                  OR m.classification=:classification
              )

              AND (
                  CAST(:from AS timestamptz) IS NULL
                  OR m.received_at>=:from
              )

              AND (
                  CAST(:to AS timestamptz) IS NULL
                  OR m.received_at<=:to
              )

              AND (
                  CAST(:review AS boolean) IS NULL

                  OR :review=EXISTS (
                      SELECT 1
                      FROM email_attachments a
                      WHERE a.company_id=m.company_id
                        AND a.email_message_id=m.id
                        AND a.processing_result='PENDING_REVIEW'
                  )
              )

            ORDER BY m.received_at DESC NULLS LAST,m.id

            LIMIT :size OFFSET :offset
            """,
            params,
        )

    return payload({
        "items": result,
        "page": page,
        "size": size,
    })


@router.get("/threads/{thread_id}")
def thread_detail(
    thread_id: UUID,
    user: CurrentUser,
    response: Response,

    page: int = Query(1, ge=1),

    size: int = Query(
        20,
        ge=1,
        le=50,
    ),
):

    manage(user)

    private(response)

    params = {
        "company": user.company_id,
        "thread": thread_id,
        "offset": (page - 1) * size,
        "size": size,
    }

    with scoped(user) as session:

        thread = session.execute(
            text("""
                SELECT
                    id,
                    subject,
                    connection_id,
                    last_message_at

                FROM email_threads

                WHERE company_id=:company
                  AND id=:thread
            """),
            params,
        ).mappings().one_or_none()

        if thread is None:

            raise HTTPException(
                404,
                "Thread not found.",
            )

        messages = rows(
            session,
            """
            SELECT
                m.id,
                m.subject,
                m.sender_address,
                m.received_at,
                m.classification,
                m.body_storage_ref,
                c.provider

            FROM email_messages m

            JOIN external_connections c

              ON c.company_id=m.company_id
             AND c.id=m.connection_id

            WHERE m.company_id=:company
              AND m.thread_id=:thread
              AND m.deleted_at IS NULL

            ORDER BY m.received_at,m.id

            LIMIT :size OFFSET :offset
            """,
            params,
        )

        for message in messages:

            envelope = message.pop(
                "body_storage_ref",
                None,
            )

            message["body"] = None

            if envelope:

                try:

                    content = open_envelope({
                        "company_id": user.company_id,
                        "id": message["id"],
                        "provider": message["provider"],
                        "credential_envelope_ref": envelope,
                    })

                    if content.get("kind") == "email_body":

                        message["body"] = content.get(
                            "body"
                        )

                except EmailProviderError:

                    message["body_unavailable"] = True

        attachments = rows(
            session,
            """
            SELECT
                a.id,
                a.email_message_id,
                a.normalized_filename,
                a.mime_type,
                a.size_bytes,
                a.processing_result,

                (
                    SELECT l.document_id

                    FROM source_links l

                    WHERE l.company_id=a.company_id
                      AND l.source_kind='EMAIL_ATTACHMENT'
                      AND l.source_id=a.id

                    ORDER BY l.linked_at DESC

                    LIMIT 1
                ) AS document_id

            FROM email_attachments a

            JOIN email_messages m

              ON m.company_id=a.company_id
             AND m.id=a.email_message_id

            WHERE a.company_id=:company
              AND m.thread_id=:thread
              AND m.deleted_at IS NULL

            ORDER BY a.imported_at,a.id

            LIMIT 500
            """,
            params,
        )

    return payload({
        "thread": dict(thread),
        "messages": messages,
        "attachments": attachments,
        "page": page,
        "size": size,
    })
