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
    Response,
    UploadFile,
)

from app.api.auth import AuthServiceDep
from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep

from app.schemas.auth import UserRole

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

from app.services.export_service import (
    generate_export,
)

from app.services.file_service import (
    clean_filename,
    inspect_file,
    render_preview,
)

from app.services.workspace_service import (
    workspace,
)


router = APIRouter(
    tags=["Local Workspace"],
)


def workspace_user(
    token: BearerTokenDep,
    service: AuthServiceDep,
) -> UserRecord:

    settings = get_settings()

    if (
        settings.AUTH_STORAGE != "memory"
        or settings.is_production
    ):

        raise HTTPException(
            503,
            "Local workspace is not available.",
        )

    return service.get_current_user_record(
        token
    )


CurrentUser = Annotated[
    UserRecord,
    Depends(workspace_user),
]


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

        encoded = quote(
            filename,
            safe="",
        )

        headers["Content-Disposition"] = (
            f"attachment; filename*=UTF-8''{encoded}"
        )

    return Response(
        content=content,
        media_type=media_type,
        headers=headers,
    )


# ==========================================
# DOCUMENT UPLOAD
# ==========================================

@router.post(
    "/documents",
    response_model=WorkspaceDocument,
    status_code=201,
)
def upload_document(
    user: CurrentUser,
    document_type: Kind = Form(...),
    file: UploadFile = File(...),
):

    settings = get_settings()

    try:

        name = clean_filename(
            file.filename or ""
        )

        content = file.file.read(
            settings.MAX_UPLOAD_SIZE + 1
        )

        mime = file.content_type or ""

    finally:

        file.file.close()

    if len(content) > settings.MAX_UPLOAD_SIZE:

        raise HTTPException(
            413,
            "File exceeds the allowed size.",
        )

    page_count = inspect_file(
        name,
        mime,
        content,
        settings.MAX_PDF_PAGES,
    )

    return workspace.add(
        user.company_id,
        user.id,
        document_type,
        name,
        mime,
        content,
        page_count=page_count,
    )


# ==========================================
# DOCUMENT LIST
# ==========================================

@router.get(
    "/documents",
    response_model=WorkspaceList,
)
def list_documents(
    user: CurrentUser,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=5, ge=1, le=100),
    search: str = Query(default="", max_length=255),
    document_type: Kind | None = None,
    status: State | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    bucket: Bucket | None = None,
):

    if (
        date_from
        and date_to
        and date_from > date_to
    ):

        raise HTTPException(
            422,
            "Start date must not follow end date.",
        )

    return workspace.list(
        user.company_id,
        page=page,
        page_size=page_size,
        search=search,
        kind=document_type,
        status=status,
        start=date_from,
        end=date_to,
        bucket=bucket,
    )


# ==========================================
# DOCUMENT DETAILS
# ==========================================

@router.get(
    "/documents/{document_id}",
    response_model=WorkspaceDocument,
)
def get_document(
    document_id: UUID,
    user: CurrentUser,
):

    return workspace.get(
        user.company_id,
        document_id,
    )


# ==========================================
# ORIGINAL FILE DOWNLOAD
# ==========================================

@router.get(
    "/documents/{document_id}/file",
)
def get_original_file(
    document_id: UUID,
    user: CurrentUser,
):

    document, content = workspace.original(
        user.company_id,
        document_id,
    )

    return private_response(
        content,
        document.content_type,
        document.file_name,
    )


# ==========================================
# PDF AND IMAGE VIEWER
# ==========================================

@router.get(
    "/documents/{document_id}/preview/{page}",
)
def get_preview(
    document_id: UUID,
    page: int,
    user: CurrentUser,
):

    document, content = workspace.original(
        user.company_id,
        document_id,
    )

    if not 1 <= page <= document.page_count:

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


# ==========================================
# VALIDATION AND DUPLICATE RESULTS
# ==========================================

@router.get(
    "/documents/{document_id}/checks",
    response_model=DocumentChecks,
)
def get_checks(
    document_id: UUID,
    user: CurrentUser,
):

    issues, duplicates = workspace.checks(
        user.company_id,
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

    issues, _ = workspace.checks(
        user.company_id,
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

    return workspace.acknowledge(
        user.company_id,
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

    _, duplicates = workspace.checks(
        user.company_id,
        document_id,
    )

    return duplicates


@router.post(
    "/duplicate-flags/{flag_id}/resolve",
    response_model=DuplicateFlag,
)
def resolve_duplicate(
    flag_id: UUID,
    request: ResolveRequest,
    user: CurrentUser,
):

    return workspace.resolve(
        user.company_id,
        user.id,
        flag_id,
        request.resolution,
        request.note,
    )


# ==========================================
# DASHBOARD
# ==========================================

@router.get(
    "/dashboard",
    response_model=DashboardCounts,
)
def get_dashboard(
    user: CurrentUser,
):

    return workspace.dashboard(
        user.company_id
    )


# ==========================================
# CSV / EXCEL EXPORT
# ==========================================

@router.post(
    "/exports",
)
def export_documents(
    request: ExportRequest,
    user: CurrentUser,
):

    documents = workspace.export_documents(
        user.company_id,
        request,
    )

    content = generate_export(
        documents,
        request.format,
    )

    media_type = (
        "text/csv; charset=utf-8"
        if request.format == "csv"
        else (
            "application/vnd.openxmlformats-"
            "officedocument.spreadsheetml.sheet"
        )
    )

    filename = (
        f"docflow-approved-{date.today()}"
        f".{request.format}"
    )

    return private_response(
        content,
        media_type,
        filename,
    )


# ==========================================
# DEVELOPMENT FIXTURES
# ==========================================

@router.post(
    "/dev/fixtures",
)
def create_fixtures(
    user: CurrentUser,
):

    if not get_settings().is_development:

        raise HTTPException(
            404,
            "Not found.",
        )

    if user.role != UserRole.ADMIN:

        raise HTTPException(
            403,
            "Administrator access is required.",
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