
"""Read-only source evidence for extended ingestion."""

from email.message import EmailMessage
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Response,
)

from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    scoped,
)

from app.api.workflow import CurrentUser

from app.core.permissions import (
    check_permission,
    get_permissions,
)

from app.integrations.extended_sources import (
    load_ai_ingestion,
)

from app.integrations.mail_oauth import (
    open_envelope,
)

from app.schemas.email_contracts import (
    EmailProviderError,
)


router = APIRouter(
    tags=["Extended Source Evidence"]
)


@router.get(
    "/documents/{document_id}/source-evidence"
)
def document_source_evidence(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    with scoped(user) as session:

        row = session.execute(
            text("""
                SELECT
                    id,
                    uploaded_by,
                    ai_raw

                FROM documents

                WHERE company_id=:company
                  AND id=:document
            """),
            {
                "company": user.company_id,
                "document": document_id,
            },
        ).mappings().one_or_none()

        if row is None:

            raise HTTPException(
                404,
                "Document not found.",
            )

        if (
            "analytics:view"
            not in get_permissions(user.role)
            and row["uploaded_by"] != user.id
        ):

            raise HTTPException(
                404,
                "Document not found.",
            )

        raw = row["ai_raw"] or {}

        extracted = (
            raw.get("ai_payload") or {}
        ).get("extended")

    if not extracted:

        return {
            "document_id": document_id,
            "source_evidence": None,
            "available": False,
        }

    return payload({
        "document_id": document_id,
        "source_evidence": extracted,
        "available": True,
        "review_required": True,
    })


@router.get(
    "/inbox/messages/{message_id}/source-evidence"
)
def email_source_evidence(
    message_id: UUID,
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "company:settings",
    )

    private(response)

    with scoped(user) as session:

        row = session.execute(
            text("""
                SELECT
                    m.id,
                    m.subject,
                    m.sender_address,
                    m.body_storage_ref,
                    c.provider

                FROM email_messages m

                JOIN external_connections c

                  ON c.company_id=m.company_id
                 AND c.id=m.connection_id

                WHERE m.company_id=:company
                  AND m.id=:message
                  AND m.deleted_at IS NULL
            """),
            {
                "company": user.company_id,
                "message": message_id,
            },
        ).mappings().one_or_none()

        if row is None:

            raise HTTPException(
                404,
                "Message not found.",
            )

        if not row["body_storage_ref"]:

            return {
                "message_id": message_id,
                "available": False,
                "source_evidence": None,
            }

        try:

            decoded = open_envelope({
                "company_id": user.company_id,
                "id": message_id,
                "provider": row["provider"],
                "credential_envelope_ref": (
                    row["body_storage_ref"]
                ),
            })

        except EmailProviderError:

            raise HTTPException(
                409,
                "Stored email body cannot be accessed.",
            ) from None

        if decoded.get("kind") != "email_body":

            raise HTTPException(
                409,
                "Invalid email content reference.",
            )

        subject = row["subject"] or ""

        subject = (
            subject.replace("\r", " ")
            .replace("\n", " ")
        )[:1000]

        source = EmailMessage()

        source["Subject"] = subject

        source.set_content(
            str(decoded.get("body") or "")[:200_000]
        )

    ingest, _ = load_ai_ingestion()

    result = ingest(
        source.as_bytes(),
        "email",
        str(message_id),
    )

    return payload({
        "message_id": message_id,
        "available": True,
        "source_evidence": result.model_dump(mode="json"),
        "review_required": True,
        "financial_posting": False,
    })
