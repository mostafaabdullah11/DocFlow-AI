from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
)

from fastapi.encoders import jsonable_encoder

from sqlalchemy import select, text

from app.api.auth import AuthServiceDep

from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep
from app.core.permissions import check_permission

from app.db.models import Document

from app.repositories.postgres_workflow_repository import (
    PostgresWorkflow,
)

from app.repositories.processing_jobs_repository import (
    ProcessingJobs,
)

from app.repositories.tenant_scope import (
    tenant_repository_call,
    tenant_session,
)

from app.schemas.workflow import (
    MatchRequest,
    RevisionRequest,
    SaveDocumentRequest,
)

from app.schemas.workspace import WorkspaceDocument
from app.services.auth_service import UserRecord

from app.services.processing_service import (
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

    check_permission(
        user.role,
        "documents:view",
    )

    return tenant_repository_call(
        workflow,
        user.company_id,
        "status",
        document_id,
    )


@router.get("/documents/{document_id}/ocr-text")
def document_ocr_text(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    with tenant_session(
        workflow.sessions(),
        user.company_id,
    ) as session:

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
        durable=True,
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
    user: CurrentUser,
    workflow: WorkflowDep,
):

    check_permission(
        user.role,
        "documents:edit",
    )

    return schedule_processing(
        document_id,
        user,
        workflow,
    )


@router.post(
    "/documents/{document_id}/reprocess",
    status_code=202,
)
def reprocess_document(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
):

    check_permission(
        user.role,
        "documents:edit",
    )

    return schedule_processing(
        document_id,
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

    check_permission(
        user.role,
        "documents:edit",
    )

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

    check_permission(
        user.role,
        "documents:review",
    )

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

    check_permission(
        user.role,
        "documents:approve",
    )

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

    check_permission(
        user.role,
        "documents:view",
    )

    return jsonable_encoder(
        tenant_repository_call(
            workflow,
            user.company_id,
            "candidates",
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

    check_permission(
        user.role,
        "matches:manage",
    )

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

    check_permission(
        user.role,
        "documents:view",
    )

    return tenant_repository_call(
        workflow,
        user.company_id,
        "matches",
        document_id,
    )


@router.delete(
    "/documents/{document_id}/matches/{match_id}"
)
def remove_match(
    document_id: UUID,
    match_id: UUID,
    request: RevisionRequest,
    user: CurrentUser,
    workflow: WorkflowDep,
):

    check_permission(
        user.role,
        "matches:manage",
    )

    return workflow.remove_match(
        user.company_id,
        user.id,
        document_id,
        match_id,
        request.revision,
    )


def extraction_document(
    session,
    company_id,
    document_id,
):

    row = session.execute(
        text("""
            SELECT ai_raw, language

            FROM documents

            WHERE company_id = :company
              AND id = :document
        """),
        {
            "company": company_id,
            "document": document_id,
        },
    ).mappings().one_or_none()

    if row is None:

        raise HTTPException(
            404,
            "Document not found.",
        )

    return row


@router.get("/documents/{document_id}/evidence")
@router.get("/documents/{document_id}/extraction/evidence")
def extraction_evidence(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
    response: Response,
    extraction_run: Annotated[
        int | None,
        Query(ge=1),
    ] = None,
):

    check_permission(
        user.role,
        "documents:view",
    )

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    with tenant_session(
        workflow.sessions(),
        user.company_id,
    ) as session:

        document = extraction_document(
            session,
            user.company_id,
            document_id,
        )

        raw = document["ai_raw"] or {}

        run = (
            extraction_run
            if extraction_run is not None
            else raw.get("attempt", 1)
        )

        history = raw.get("extraction_history") or []

        entry = next(
            (item for item in history if item.get("attempt") == run),
            None,
        )

        run_id = entry.get("database_run_id") if entry else None

        legacy_only = bool(
            entry and not entry.get("legacy") and not run_id
        )

        rows = session.execute(
            text("""
                SELECT
                    id,
                    target,
                    CASE
                        WHEN target = 'LINE_ITEM'
                         AND to_jsonb(e)->>'line_no' IS NOT NULL
                        THEN 'items[' || (to_jsonb(e)->>'line_no') || ']'
                        ELSE field_name
                    END AS field_name,
                    line_item_id,
                    page,
                    bbox_x0,
                    bbox_y0,
                    bbox_x1,
                    bbox_y1,
                    source_text,
                    method,
                    confidence,
                    raw_confidence,
                    reasons,
                    CAST(:run AS INTEGER) AS extraction_run,
                    created_at

                FROM extraction_evidence e

                WHERE company_id = :company
                  AND document_id = :document
                  AND (
                    (
                        CAST(:run_id AS TEXT) IS NOT NULL
                        AND to_jsonb(e)->>'run_id' = CAST(:run_id AS TEXT)
                    )
                    OR
                    (
                        CAST(:run_id AS TEXT) IS NULL
                        AND extraction_run = :run
                        AND (
                            NOT :legacy_only
                            OR to_jsonb(e)->>'run_id' IS NULL
                        )
                    )
                  )

                ORDER BY page, field_name, id
            """),
            {
                "company": user.company_id,
                "document": document_id,
                "run": run,
                "run_id": run_id,
                "legacy_only": legacy_only,
            },
        ).mappings().all()

    items = []

    for row in rows:

        item = dict(row)

        item["bbox"] = [
            float(item.pop(key))
            for key in (
                "bbox_x0",
                "bbox_y0",
                "bbox_x1",
                "bbox_y1",
            )
        ]

        items.append(item)

    return {
        "document_id": document_id,
        "extraction_run": run,
        "items": items,
    }


@router.get(
    "/documents/{document_id}/extraction/history"
)
def extraction_history(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    with tenant_session(
        workflow.sessions(),
        user.company_id,
    ) as session:

        document = extraction_document(
            session,
            user.company_id,
            document_id,
        )

        raw = document["ai_raw"] or {}

    return {
        "document_id": document_id,
        "language": document["language"],
        "latest_attempt": raw.get("attempt", 0),
        "items": raw.get("extraction_history") or [],
    }


@router.get(
    "/documents/{document_id}/extraction/corrections"
)
def extraction_corrections(
    document_id: UUID,
    user: CurrentUser,
    workflow: WorkflowDep,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    response.headers["Cache-Control"] = (
        "private, no-store"
    )

    with tenant_session(
        workflow.sessions(),
        user.company_id,
    ) as session:

        extraction_document(
            session,
            user.company_id,
            document_id,
        )

        rows = session.execute(
            text("""
                SELECT
                    id,
                    field_name,
                    ai_value,
                    ai_confidence,
                    human_value,
                    corrected_by,
                    corrected_at

                FROM field_corrections

                WHERE company_id = :company
                  AND document_id = :document

                ORDER BY corrected_at DESC, id
            """),
            {
                "company": user.company_id,
                "document": document_id,
            },
        ).mappings().all()

    return {
        "document_id": document_id,
        "items": [
            dict(row)
            for row in rows
        ],
    }


@router.get("/processing/metrics")
def processing_metrics(
    user: CurrentUser,
    workflow: WorkflowDep,
):

    check_permission(
        user.role,
        "users:manage",
    )

    return ProcessingJobs(
        workflow.sessions()
    ).metrics(user.company_id)