
"""Current legal documents and append-only, authenticated consent."""

from contextlib import contextmanager
from datetime import datetime
from typing import Literal

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel
from sqlalchemy import text

from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep
from app.services import registration


router = APIRouter(
    prefix="/legal",
    tags=["Legal Documents"],
)


class DocumentConsent(BaseModel):

    kind: Literal["terms", "privacy"]
    version: str
    accepted_at: datetime | None
    accepted: bool


class ConsentStatus(BaseModel):

    documents: list[DocumentConsent]
    acceptance_required: bool


def require_enabled():

    settings = get_settings()

    if (
        settings.AUTH_STORAGE != "postgres"
        or not settings.AUTH_EMAIL_VERIFICATION_REQUIRED
    ):

        raise HTTPException(
            503,
            "Legal consent is unavailable.",
        )


@contextmanager
def document_scope():

    require_enabled()

    from app.services import persistent_auth as live

    with live.transaction() as session:

        yield session


@contextmanager
def consent_scope(token):

    require_enabled()

    from app.core.security import decode_access_token
    from app.services import persistent_auth as live
    from app.services import step_up

    claims = decode_access_token(token)

    with live.transaction(claims.company_id) as session:

        user = step_up.active_user(
            session,
            claims,
            live,
        )

        yield session, {
            "company": user["company_id"],
            "user": user["id"],
        }


def current_status(session, params):

    rows = session.execute(
        text("""
            SELECT
                d.kind,
                d.version,
                c.accepted_at

            FROM legal_documents d

            LEFT JOIN user_consents c
              ON c.kind=d.kind
              AND c.version=d.version
              AND c.company_id=:company
              AND c.user_id=:user

            WHERE d.is_current

            ORDER BY d.kind
        """),
        params,
    ).mappings().all()

    if {
        row["kind"] for row in rows
    } != {"terms", "privacy"}:

        raise HTTPException(
            503,
            "Legal documents are not configured.",
        )

    documents = [
        DocumentConsent(
            kind=row["kind"],
            version=row["version"],
            accepted_at=row["accepted_at"],
            accepted=row["accepted_at"] is not None,
        )

        for row in rows
    ]

    return ConsentStatus(
        documents=documents,
        acceptance_required=any(
            not item.accepted
            for item in documents
        ),
    )


def accept_current(session, params, consent):

    documents = registration.current_documents(
        session,
    )

    registration.check_consent(
        consent,
        documents,
    )

    for document in documents.values():

        session.execute(
            text("""
                INSERT INTO user_consents (
                    company_id,
                    user_id,
                    kind,
                    version
                )

                VALUES (
                    :company,
                    :user,
                    :kind,
                    :version
                )

                ON CONFLICT (
                    company_id,
                    user_id,
                    kind,
                    version
                )

                DO NOTHING
            """),
            {
                **params,
                "kind": document.kind,
                "version": document.version,
            },
        )

    return current_status(
        session,
        params,
    )


def private(response):

    response.headers["Cache-Control"] = (
        "private, no-store"
    )


@router.get(
    "/terms",
    response_model=registration.LegalDocument,
)
def get_terms(response: Response):

    private(response)

    with document_scope() as session:

        return registration.current_documents(
            session,
        )["terms"]


@router.get(
    "/privacy-policy",
    response_model=registration.LegalDocument,
)
def get_privacy_policy(response: Response):

    private(response)

    with document_scope() as session:

        return registration.current_documents(
            session,
        )["privacy"]


@router.get(
    "/consent-status",
    response_model=ConsentStatus,
)
def get_consent_status(
    response: Response,
    token: BearerTokenDep,
):

    private(response)

    with consent_scope(token) as (session, params):

        return current_status(
            session,
            params,
        )


@router.post(
    "/accept",
    response_model=ConsentStatus,
)
def accept_policies(
    body: registration.RegistrationConsent,
    response: Response,
    token: BearerTokenDep,
):

    private(response)

    with consent_scope(token) as (session, params):

        return accept_current(
            session,
            params,
            body,
        )
