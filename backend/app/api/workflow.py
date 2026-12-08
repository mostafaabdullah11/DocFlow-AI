from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Response,
)

from fastapi.encoders import jsonable_encoder

from sqlalchemy import select

from app.api.auth import AuthServiceDep
from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep
from app.core.permissions import check_permission
from app.db.models import Document

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.schemas.workflow import (
    MatchRequest,
    RevisionRequest,
    SaveDocumentRequest,
)

from app.schemas.workspace import WorkspaceDocument

from app.services.auth_service import UserRecord

from app.services.processing_service import (
    run_processing,
    verify_processing_configuration,
)


router = APIRouter(tags=["Document Workflow"])


def workflow_user(
    token: BearerTokenDep,
    service: AuthServiceDep,
) -> UserRecord:

    user = service.get_current_user_record(token)

    if get_settings().AUTH_STORAGE != "postgres":

        raise HTTPException(
            503,
            "The document workflow requires PostgreSQL.",
        )

    return user


CurrentUser = Annotated[
    UserRecord,
    Depends(workflow_user),
]


def get_workflow():
    return PostgresWorkflow()


WorkflowDep = Annotated[
    PostgresWorkflow,
    Depends(get_workflow),
]


@router.get("/documents/{document_id}/status")
def document_status(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:view")

    return workflow.status(
        user.company_id,
        document_id,
    )


@router.get("/documents/{document_id}/ocr-text")
def document_ocr_text(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
    response: Response,
):
    check_permission(user.role, "documents:view")

    response.headers["Cache-Control"] = "private, no-store"

    with workflow.sessions()() as session:

        row = session.execute(
            select(Document.ocr_text).where(
                Document.id == document_id,
                Document.company_id == user.company_id,
            )
        ).one_or_none()

    if row is None:

        raise HTTPException(
            404,
            "Document not found.",
        )

    return {
        "document_id": document_id,
        "text": row[0],
    }


def schedule_processing(
    document_id,
    background,
    user,
    workflow,
    retry=False,
):

    verify_processing_configuration()

    revision = workflow.begin_processing(
        user.company_id,
        user.id,
        document_id,
        retry=retry,
    )

    background.add_task(
        run_processing,
        user.company_id,
        document_id,
        revision,
        session_factory=workflow.sessions(),
    )

    return {
        "document_id": document_id,
        "status": "PROCESSING",
        "updated_at": revision,
    }


@router.post(
    "/documents/{document_id}/process",
    status_code=202,
)
def start_processing(
    document_id: UUID,
    background: BackgroundTasks,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:edit")

    return schedule_processing(
        document_id,
        background,
        user,
        workflow,
    )


@router.post(
    "/documents/{document_id}/reprocess",
    status_code=202,
)
def reprocess_document(
    document_id: UUID,
    background: BackgroundTasks,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:edit")

    return schedule_processing(
        document_id,
        background,
        user,
        workflow,
        retry=True,
    )


@router.put(
    "/documents/{document_id}/data",
    response_model=WorkspaceDocument,
)
def save_document_data(
    document_id: UUID,
    request: SaveDocumentRequest,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:edit")

    return workflow.save(
        user.company_id,
        user.id,
        document_id,
        request,
    )


@router.post(
    "/documents/{document_id}/review",
    response_model=WorkspaceDocument,
)
def review_document(
    document_id: UUID,
    request: RevisionRequest,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:review")

    return workflow.review(
        user.company_id,
        user.id,
        document_id,
        request.revision,
    )


@router.post(
    "/documents/{document_id}/approve",
    response_model=WorkspaceDocument,
)
def approve_document(
    document_id: UUID,
    request: RevisionRequest,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:approve")

    return workflow.approve(
        user.company_id,
        user.id,
        document_id,
        request.revision,
    )


@router.get("/documents/{document_id}/po-candidates")
def po_candidates(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:view")

    return jsonable_encoder(
        workflow.candidates(
            user.company_id,
            document_id,
        ),
        custom_encoder={
            Decimal: str,
        },
    )


@router.post("/matches", status_code=201)
def create_match(
    request: MatchRequest,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "matches:manage")

    return workflow.match(
        user.company_id,
        user.id,
        request,
    )


@router.get("/documents/{document_id}/matches")
def get_matches(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "documents:view")

    return workflow.matches(
        user.company_id,
        document_id,
    )


@router.delete("/documents/{document_id}/matches/{match_id}")
def remove_match(
    document_id: UUID,
    match_id: UUID,
    request: RevisionRequest,
    user: CurrentUser,
    workflow: WorkflowDep,
):
    check_permission(user.role, "matches:manage")

    return workflow.remove_match(
        user.company_id,
        user.id,
        document_id,
        match_id,
        request.revision,
    )
