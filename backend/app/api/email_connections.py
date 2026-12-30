
"""Consent and bounded read-only synchronization API."""

from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from pydantic import BaseModel, ConfigDict, Field

from app.api.workflow import CurrentUser

from app.core.permissions import check_permission

from app.integrations.email_classifier import (
    configured_classifier,
)

from app.integrations.email_providers import (
    GmailProvider,
    GraphProvider,
)

from app.integrations.mail_oauth import (
    authorized_provider,
    finish_consent,
    reconcile_provider_error,
    start_consent,
)

from app.repositories.email_connections_repository import (
    EmailConnectionsRepository,
)

from app.schemas.email_contracts import EmailProviderError

from app.services.email_sync_service import EmailSyncService


router = APIRouter(
    prefix="/email",
    tags=["Email integrations"],
)


class ConnectRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    provider: Literal[
        "GMAIL",
        "MICROSOFT365",
        "IMAP",
    ]

    account_label: str = Field(
        min_length=1,
        max_length=254,
    )

    consent: Literal[True]


class SyncRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    days: int = Field(
        default=30,
        ge=1,
        le=90,
    )

    page_size: int = Field(
        default=20,
        ge=1,
        le=50,
    )

    max_pages: int = Field(
        default=5,
        ge=1,
        le=20,
    )


def get_connections():

    return EmailConnectionsRepository()


def get_provider_factory():

    return authorized_provider


Connections = Annotated[
    EmailConnectionsRepository,
    Depends(get_connections),
]


ProviderFactory = Annotated[
    object,
    Depends(get_provider_factory),
]


def manage(user):

    check_permission(
        user.role,
        "company:settings",
    )


def translate(exc):

    status = {
        "CONNECTION_UNAVAILABLE": 404,
        "CONNECTION_EXISTS": 409,

        "INVALID_OAUTH_STATE": 400,
        "INVALID_PROVIDER_SCOPE": 400,
        "TOKEN_EXCHANGE_FAILED": 400,
        "MAILBOX_IDENTITY_MISMATCH": 409,
        "INVALID_CREDENTIAL_BINDING": 409,
        "CONNECTION_CHANGED": 409,

        "DISCONNECT_BEFORE_REAUTHORIZING": 409,

        "PROVIDER_AUTHORIZATION_REQUIRED": 503,
        "TOKEN_PROVIDER_UNAVAILABLE": 503,
        "PROVIDER_UNAVAILABLE": 503,
        "PROVIDER_RETRY": 503,

        "SYNC_BUSY": 409,
        "SYNC_LEASE_LOST": 409,

        "EXTERNAL_ACCESS_PENDING": 503,

        "ATTACHMENT_UNAVAILABLE": 404,
        "ATTACHMENT_NOT_REVIEWABLE": 409,
        "ATTACHMENT_ID_CHANGED": 409,
        "ATTACHMENT_REFETCH_REQUIRED": 409,

    }.get(exc.category, 502)

    return HTTPException(
        status,
        (
            exc.category
            if status != 502
            else "EMAIL_SYNC_FAILED"
        ),
    )


@router.post(
    "/connections",
    status_code=201,
)
def connect_email(
    request: ConnectRequest,
    user: CurrentUser,
    repo: Connections,
):

    manage(user)

    scopes = {
        "GMAIL": GmailProvider.SCOPES,
        "MICROSOFT365": GraphProvider.SCOPES,
        "IMAP": (),
    }[request.provider]

    try:

        return repo.connect(
            user.company_id,
            user.id,
            request.provider,
            request.account_label,
            scopes,
        )

    except EmailProviderError as exc:

        raise translate(exc) from None


@router.get("/connections")
def list_email_connections(
    user: CurrentUser,
    repo: Connections,
    response: Response,
):

    manage(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    return repo.list(
        user.company_id,
    )


@router.post(
    "/connections/{connection_id}/disconnect",
    status_code=204,
)
def disconnect_email(
    connection_id: UUID,
    user: CurrentUser,
    repo: Connections,
):

    manage(user)

    try:

        repo.disconnect(
            user.company_id,
            connection_id,
        )

    except EmailProviderError as exc:

        raise translate(exc) from None

    return Response(
        status_code=204,
    )


@router.delete(
    "/connections/{connection_id}",
    status_code=204,
)
def delete_email_connection(
    connection_id: UUID,
    user: CurrentUser,
    repo: Connections,
):

    manage(user)

    try:

        repo.delete(
            user.company_id,
            user.id,
            connection_id,
        )

    except EmailProviderError as exc:

        raise translate(exc) from None

    return Response(
        status_code=204,
    )


@router.post(
    "/connections/{connection_id}/sync"
)
def sync_email(
    connection_id: UUID,
    request: SyncRequest,
    user: CurrentUser,
    repo: Connections,
    provider_factory: ProviderFactory,
):

    manage(user)

    try:

        connection = repo.get(
            user.company_id,
            connection_id,
        )

        provider = provider_factory(
            connection,
        )

        return EmailSyncService().sync(
            user.company_id,
            connection_id,
            provider,
            classify=configured_classifier(),
            **request.model_dump(),
        )

    except EmailProviderError as exc:

        reconcile_provider_error(
            user.company_id,
            connection_id,
            exc,
        )

        raise translate(exc) from None


@router.get(
    "/connections/{connection_id}/messages"
)
def email_inbox(
    connection_id: UUID,
    user: CurrentUser,
    repo: Connections,
    response: Response,

    limit: int = Query(
        20,
        ge=1,
        le=100,
    ),

    offset: int = Query(
        0,
        ge=0,
    ),
):

    manage(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    return repo.inbox(
        user.company_id,
        connection_id,
        limit=limit,
        offset=offset,
    )


@router.get(
    "/connections/{connection_id}/messages/"
    "{message_id}/attachments"
)
def email_attachments(
    connection_id: UUID,
    message_id: UUID,
    user: CurrentUser,
    repo: Connections,
    response: Response,
):

    manage(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    return repo.attachments(
        user.company_id,
        connection_id,
        message_id,
    )


class ImportAttachmentRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    document_type: Literal[
        "INVOICE",
        "PO",
    ]


@router.post(
    "/connections/{connection_id}/messages/"
    "{message_id}/attachments/{attachment_id}/import"
)
def import_email_attachment(
    connection_id: UUID,
    message_id: UUID,
    attachment_id: UUID,
    request: ImportAttachmentRequest,
    user: CurrentUser,
    repo: Connections,
    provider_factory: ProviderFactory,
):

    manage(user)

    check_permission(
        user.role,
        "documents:upload",
    )

    try:

        connection = repo.get(
            user.company_id,
            connection_id,
        )

        provider = provider_factory(
            connection,
        )

        return EmailSyncService().import_reviewed(
            user.company_id,
            connection_id,
            message_id,
            attachment_id,
            user.id,
            provider,
            request.document_type,
        )

    except EmailProviderError as exc:

        reconcile_provider_error(
            user.company_id,
            connection_id,
            exc,
        )

        raise translate(exc) from None


class OAuthCallbackRequest(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    state: str = Field(
        min_length=32,
        max_length=256,
    )

    code: str = Field(
        min_length=1,
        max_length=4096,
    )


@router.post(
    "/connections/{connection_id}/oauth/start"
)
def oauth_start(
    connection_id: UUID,
    user: CurrentUser,
    response: Response,
    reconnect: bool = Query(False),
):

    manage(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    try:

        return start_consent(
            user.company_id,
            connection_id,
            user.id,
            reconnect=reconnect,
        )

    except EmailProviderError as exc:

        raise translate(exc) from None


@router.post(
    "/connections/{connection_id}/oauth/callback"
)
def oauth_callback(
    connection_id: UUID,
    body: OAuthCallbackRequest,
    user: CurrentUser,
    response: Response,
):

    manage(user)

    response.headers[
        "Cache-Control"
    ] = "private, no-store"

    try:

        return finish_consent(
            user.company_id,
            connection_id,
            user.id,
            body.state,
            body.code,
        )

    except EmailProviderError as exc:

        raise translate(exc) from None
