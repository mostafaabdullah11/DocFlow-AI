from contextlib import contextmanager
from datetime import date
from typing import Annotated
from urllib.parse import quote
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)

from app.api.auth import AuthServiceDep
from app.api.email_connections import router as email_router
from app.api.workflow import router as workflow_router

from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep
from app.core.permissions import check_permission

from app.repositories.postgres_workspace_repository import (
    PostgresWorkspace,
)

from app.repositories.tenant_scope import (
    BoundTenantSessionFactory,
    audit_success,
    tenant_session,
)

from app.schemas.workspace import (
    Bucket,
    DashboardCounts,
    DocumentChecks,
    DuplicateFlag,
    ExportRequest,
    Kind,
    NoteRequest,
    ResolveRequest,
    State,
    ValidationIssue,
    WorkspaceDocument,
    WorkspaceList,
)

from app.services.auth_service import UserRecord
from app.services.export_service import generate_export

from app.services.file_service import (
    clean_filename,
    inspect_file,
    render_preview,
)

from app.services.processing_service import (
    verify_processing_configuration,
)

from app.services.workspace_service import (
    MemoryWorkspace,
    workspace as memory_workspace,
)


settings = get_settings()

workspace = (
    PostgresWorkspace()
    if settings.AUTH_STORAGE == "postgres"
    else memory_workspace
)

router = APIRouter(tags=["Workspace"])


def workspace_user(
    token: BearerTokenDep,
    service: AuthServiceDep,
) -> UserRecord:

    settings = get_settings()

    if (
        settings.is_production
        and settings.AUTH_STORAGE != "postgres"
    ):
        raise HTTPException(
            503,
            "Persistent storage is required.",
        )

    return service.get_current_user_record(token)


CurrentUser = Annotated[
    UserRecord,
    Depends(workspace_user),
]


@contextmanager
def scoped_workspace(user, isolation=None):

    if isinstance(workspace, PostgresWorkspace):

        with tenant_session(
            workspace.sessions(),
            user.company_id,
            isolation=isolation,
        ) as session:

            yield (
                PostgresWorkspace(
                    BoundTenantSessionFactory(session)
                ),
                session,
            )

    else:
        yield workspace, None


def workspace_operation(
    user,
    method,
    *args,
    **kwargs,
):

    with scoped_workspace(user) as (store, _):

        return getattr(store, method)(
            user.company_id,
            *args,
            **kwargs,
        )


def private_response(
    content: bytes,
    media_type: str,
    filename: str | None = None,
):

    headers = {
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    }

    if filename:

        encoded = quote(filename, safe="")

        headers["Content-Disposition"] = (
            f"attachment; filename*=UTF-8''{encoded}"
        )

    return Response(
        content=content,
        media_type=media_type,
        headers=headers,
    )


@router.post(
    "/documents",
    response_model=WorkspaceDocument,
    status_code=201,
)
def upload_document(
    user: CurrentUser,
    request: Request,
    document_type: Kind = Form(...),
    file: UploadFile = File(...),
):

    check_permission(
        user.role,
        "documents:upload",
    )

    settings = get_settings()

    max_size = min(
        settings.MAX_UPLOAD_SIZE,
        10 * 1024 * 1024,
    )

    max_pages = min(
        settings.MAX_PDF_PAGES,
        10,
    )

    try:
        name = clean_filename(
            file.filename or ""
        )

        content = file.file.read(
            max_size + 1
        )

        mime = file.content_type or ""

    finally:
        file.file.close()

    if len(content) > max_size:

        raise HTTPException(
            413,
            "File exceeds the allowed size.",
        )

    page_count = inspect_file(
        name,
        mime,
        content,
        max_pages,
    )

    with scoped_workspace(user) as (store, session):

        if session is not None:

            verify_processing_configuration()

            document = store.add(
                user.company_id,
                user.id,
                document_type,
                name,
                mime,
                content,
                page_count=page_count,
                durable=True,
            )

            audit_success(
                session,
                user,
                request,
                "document.upload",
                "document",
                document.document_id,
                {
                    "document_type": document_type,
                },
            )

        else:

            document = store.add(
                user.company_id,
                user.id,
                document_type,
                name,
                mime,
                content,
                page_count=page_count,
            )

        return document


@router.get(
    "/documents",
    response_model=WorkspaceList,
)
def list_documents(
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(
        default=5,
        ge=1,
        le=100,
    ),
    search: str = Query(
        default="",
        max_length=255,
    ),
    document_type: Kind | None = None,
    status: State | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    bucket: Bucket | None = None,
):

    check_permission(
        user.role,
        "documents:view",
    )

    if (
        date_from
        and date_to
        and date_from > date_to
    ):

        raise HTTPException(
            422,
            "Start date must not follow end date.",
        )

    return workspace_operation(
        user,
        "list",
        page=page,
        page_size=page_size,
        search=search,
        kind=document_type,
        status=status,
        start=date_from,
        end=date_to,
        bucket=bucket,
    )


@router.get(
    "/documents/{document_id}",
    response_model=WorkspaceDocument,
)
def get_document(
    document_id: UUID,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:view",
    )

    return workspace_operation(
        user,
        "get",
        document_id,
    )


@router.get("/documents/{document_id}/file")
def get_original_file(
    document_id: UUID,
    user: CurrentUser,
    request: Request,
):

    check_permission(
        user.role,
        "documents:view",
    )

    with scoped_workspace(user) as (store, session):

        document, content = store.original(
            user.company_id,
            document_id,
        )

        response = private_response(
            content,
            document.content_type,
            document.file_name,
        )

        audit_success(
            session,
            user,
            request,
            "document.download",
            "document",
            document_id,
        )

        return response


@router.get("/documents/{document_id}/preview/{page}")
def get_preview(
    document_id: UUID,
    page: int,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:view",
    )

    document, content = workspace_operation(
        user,
        "original",
        document_id,
    )

    if (
        page < 1
        or page > 10
        or (
            document.page_count is not None
            and page > document.page_count
        )
    ):

        raise HTTPException(
            404,
            "Page not found.",
        )

    preview = render_preview(
        content,
        document.content_type,
        page,
    )

    return private_response(
        preview,
        "image/png",
    )


@router.get(
    "/documents/{document_id}/checks",
    response_model=DocumentChecks,
)
def get_checks(
    document_id: UUID,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:view",
    )

    issues, duplicates = workspace_operation(
        user,
        "checks",
        document_id,
    )

    return DocumentChecks(
        issues=issues,
        duplicates=duplicates,
    )


@router.post(
    "/documents/{document_id}/checks/refresh",
    response_model=DocumentChecks,
)
def refresh_checks(
    document_id: UUID,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:review",
    )

    if isinstance(workspace, PostgresWorkspace):

        issues, duplicates = workspace_operation(
            user,
            "refresh_checks",
            document_id,
        )

    else:

        issues, duplicates = workspace_operation(
            user,
            "checks",
            document_id,
        )

    return DocumentChecks(
        issues=issues,
        duplicates=duplicates,
    )


@router.get(
    "/documents/{document_id}/issues",
    response_model=list[ValidationIssue],
)
def get_issues(
    document_id: UUID,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:view",
    )

    issues, _ = workspace_operation(
        user,
        "checks",
        document_id,
    )

    return issues


@router.post(
    "/issues/{issue_id}/acknowledge",
    response_model=ValidationIssue,
)
def acknowledge_issue(
    issue_id: UUID,
    request: NoteRequest,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:review",
    )

    return workspace_operation(
        user,
        "acknowledge",
        user.id,
        issue_id,
        request.note,
    )


@router.get(
    "/documents/{document_id}/duplicate-flags",
    response_model=list[DuplicateFlag],
)
def get_duplicate_flags(
    document_id: UUID,
    user: CurrentUser,
):

    check_permission(
        user.role,
        "documents:view",
    )

    _, duplicates = workspace_operation(
        user,
        "checks",
        document_id,
    )

    return duplicates


@router.post(
    "/duplicate-flags/{flag_id}/resolve",
    response_model=DuplicateFlag,
)
def resolve_duplicate(
    flag_id: UUID,
    body: ResolveRequest,
    user: CurrentUser,
    request: Request,
):

    check_permission(
        user.role,
        "flags:resolve",
    )

    with scoped_workspace(user) as (store, session):

        result = store.resolve(
            user.company_id,
            user.id,
            flag_id,
            body.resolution,
            body.note,
        )

        audit_success(
            session,
            user,
            request,
            "duplicate.resolve",
            "duplicate_flag",
            flag_id,
        )

        return result


@router.get(
    "/dashboard",
    response_model=DashboardCounts,
)
def get_dashboard(
    user: CurrentUser,
):

    check_permission(
        user.role,
        "analytics:view",
    )

    return workspace_operation(
        user,
        "dashboard",
    )


@router.post("/exports")
def export_documents(
    body: ExportRequest,
    user: CurrentUser,
    request: Request,
):

    check_permission(
        user.role,
        "exports:create",
    )

    # One snapshot for the document rows and their line items. The same
    # transaction records the audit entry, so it cannot be READ ONLY.
    with scoped_workspace(
        user,
        isolation="REPEATABLE READ",
    ) as (store, session):

        documents = store.export_documents(
            user.company_id,
            body,
        )

        content = generate_export(
            documents,
            body.format,
        )

        media_type = (
            "text/csv; charset=utf-8"
            if body.format == "csv"
            else (
                "application/vnd.openxmlformats-"
                "officedocument.spreadsheetml.sheet"
            )
        )

        filename = (
            f"docflow-approved-{date.today()}"
            f".{body.format}"
        )

        response = private_response(
            content,
            media_type,
            filename,
        )

        audit_success(
            session,
            user,
            request,
            "export.create",
            "export",
            details={
                "export_format": body.format,
            },
        )

        return response


@router.post("/dev/fixtures")
def create_fixtures(
    user: CurrentUser,
):

    if (
        not get_settings().is_development
        or not isinstance(
            workspace,
            MemoryWorkspace,
        )
    ):

        raise HTTPException(
            404,
            "Not found.",
        )

    check_permission(
        user.role,
        "users:manage",
    )

    created = workspace.seed(
        user.company_id,
        user.id,
    )

    return {
        "created": created,
        "temporary": True,
        "message": (
            "Development fixtures created."
            if created
            else "Development fixtures already exist."
        ),
    }


router.include_router(workflow_router)
router.include_router(email_router)