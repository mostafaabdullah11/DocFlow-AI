"""PostgreSQL-backed document upload and listing API.

This module persists original document files.
It does not trigger OCR or AI extraction.
"""

from __future__ import annotations

from datetime import datetime
from hashlib import sha256
from pathlib import PurePath
from typing import Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    BackgroundTasks,
    File,
    Form,
    HTTPException,
    Query,
    Response,
    UploadFile,
)

from pydantic import BaseModel
from sqlalchemy import text

from app.api.auth import AuthServiceDep
from app.core.config import get_settings
from app.core.dependencies import BearerTokenDep
from app.db.session import get_session_factory
from app.services.background_worker import schedule_document_processing


router = APIRouter(
    prefix="/documents",
    tags=["Documents"],
)


# ==========================================
# SUPPORTED FILE TYPES
# ==========================================

ALLOWED_MIME = {
    ".pdf": "application/pdf",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
}


# ==========================================
# RESPONSE SCHEMAS
# ==========================================

class StoredDocument(BaseModel):

    document_id: UUID
    company_id: UUID
    uploaded_by: UUID

    document_type: Literal[
        "INVOICE",
        "PO"
    ]

    status: Literal[
        "UPLOADED",
        "PROCESSING",
        "PENDING_REVIEW",
        "REVIEWED",
        "APPROVED",
        "DUPLICATE",
    ]

    file_name: str
    content_type: str
    file_size: int

    created_at: datetime
    updated_at: datetime

    extraction: None = None


class StoredDocumentList(BaseModel):

    items: list[StoredDocument]

    total: int
    page: int
    page_size: int


# ==========================================
# DATABASE ROW MAPPING
# ==========================================

def to_document(row) -> StoredDocument:

    return StoredDocument(
        document_id=row["id"],
        company_id=row["company_id"],
        uploaded_by=row["uploaded_by"],
        document_type=row["doc_type"],
        status=row["status"],
        file_name=row["original_filename"],
        content_type=row["mime_type"],
        file_size=row["size_bytes"],
        created_at=row["created_at"],
        updated_at=row["updated_at"],
        extraction=None,
    )


# ==========================================
# DATABASE MODE VALIDATION
# ==========================================

def require_postgres() -> None:

    if get_settings().AUTH_STORAGE != "postgres":

        raise HTTPException(
            status_code=503,
            detail=(
                "Document storage requires "
                "AUTH_STORAGE=postgres and "
                "migrated PostgreSQL."
            ),
        )


# ==========================================
# FILE SIGNATURE VALIDATION
# ==========================================

def check_signature(
    name: str,
    content_type: str,
    data: bytes,
) -> None:

    ext = PurePath(name).suffix.lower()
    expected_mime = ALLOWED_MIME.get(ext)

    if expected_mime != content_type:

        raise HTTPException(
            status_code=415,
            detail="Unsupported file type or MIME type.",
        )

    if (
        ext == ".pdf"
        and not data.startswith(b"%PDF-")
    ):

        raise HTTPException(
            status_code=415,
            detail="Invalid PDF signature.",
        )

    if (
        ext in (".jpg", ".jpeg")
        and not data.startswith(b"\xff\xd8\xff")
    ):

        raise HTTPException(
            status_code=415,
            detail="Invalid JPEG signature.",
        )

    if (
        ext == ".png"
        and not data.startswith(
            b"\x89PNG\r\n\x1a\n"
        )
    ):

        raise HTTPException(
            status_code=415,
            detail="Invalid PNG signature.",
        )


# ==========================================
# UPLOAD DOCUMENT
# ==========================================

@router.post(
    "",
    response_model=StoredDocument,
    status_code=201,
)
async def upload_document(
    token: BearerTokenDep,
    service: AuthServiceDep,
    background_tasks: BackgroundTasks,
    document_type: Literal[
        "INVOICE",
        "PO"
    ] = Form(...),
    file: UploadFile = File(...),
):

    current_user = service.get_current_user_record(
        token
    )

    require_postgres()

    filename = PurePath(
        (file.filename or "").replace("\\", "/")
    ).name

    if not filename or len(filename) > 255:

        raise HTTPException(
            status_code=422,
            detail="Invalid filename.",
        )

    max_size = get_settings().MAX_UPLOAD_SIZE

    try:
        data = await file.read(max_size + 1)

    finally:
        await file.close()

    if not data:

        raise HTTPException(
            status_code=422,
            detail="Empty files are not supported.",
        )

    if len(data) > max_size:

        raise HTTPException(
            status_code=413,
            detail=(
                "File exceeds the configured size limit."
            ),
        )

    mime = file.content_type or ""

    check_signature(
        filename,
        mime,
        data,
    )

    document_id = uuid4()

    with get_session_factory().begin() as session:

        row = session.execute(
            text(
                """
                INSERT INTO documents (
                    id,
                    company_id,
                    uploaded_by,
                    doc_type,
                    status,
                    original_filename,
                    mime_type,
                    size_bytes,
                    sha256,
                    file_data
                )
                VALUES (
                    :id,
                    :company_id,
                    :uploaded_by,
                    :doc_type,
                    'UPLOADED',
                    :name,
                    :mime,
                    :size,
                    :hash,
                    :data
                )
                RETURNING
                    id,
                    company_id,
                    uploaded_by,
                    doc_type,
                    status,
                    original_filename,
                    mime_type,
                    size_bytes,
                    created_at,
                    updated_at
                """
            ),
            {
                "id": document_id,
                "company_id": current_user.company_id,
                "uploaded_by": current_user.id,
                "doc_type": document_type,
                "name": filename,
                "mime": mime,
                "size": len(data),
                "hash": sha256(data).hexdigest(),
                "data": data,
            },
        ).mappings().one()

        result = to_document(row)

    schedule_document_processing(
        background_tasks=background_tasks,
        document_id=document_id,
        company_id=current_user.company_id,
    )

    return result


# ==========================================
# LIST DOCUMENTS
# ==========================================

@router.get(
    "",
    response_model=StoredDocumentList,
)
def list_documents(
    token: BearerTokenDep,
    service: AuthServiceDep,

    page: int = Query(
        default=1,
        ge=1,
    ),

    page_size: int = Query(
        default=5,
        ge=1,
        le=100,
    ),

    search: str = Query(
        default="",
        max_length=255,
    ),

    document_type: Literal[
        "INVOICE",
        "PO"
    ] | None = Query(default=None),

    status: Literal[
        "UPLOADED",
        "PROCESSING",
        "PENDING_REVIEW",
        "REVIEWED",
        "APPROVED",
        "DUPLICATE",
    ] | None = Query(default=None),
):

    current_user = service.get_current_user_record(
        token
    )

    require_postgres()

    conditions = [
        "company_id = :company_id"
    ]

    params = {
        "company_id": current_user.company_id,
        "limit": page_size,
        "offset": (page - 1) * page_size,
    }

    if search.strip():

        escaped = (
            search.strip()
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )

        conditions.append(
            "original_filename ILIKE :pattern ESCAPE '\\'"
        )

        params["pattern"] = f"%{escaped}%"

    if document_type:

        conditions.append(
            "doc_type = :doc_type"
        )

        params["doc_type"] = document_type

    if status:

        conditions.append(
            "status = :status"
        )

        params["status"] = status

    where_clause = " AND ".join(
        conditions
    )

    with get_session_factory()() as session:

        total = session.execute(
            text(
                f"""
                SELECT COUNT(*)
                FROM documents
                WHERE {where_clause}
                """
            ),
            params,
        ).scalar_one()

        rows = session.execute(
            text(
                f"""
                SELECT
                    id,
                    company_id,
                    uploaded_by,
                    doc_type,
                    status,
                    original_filename,
                    mime_type,
                    size_bytes,
                    created_at,
                    updated_at
                FROM documents
                WHERE {where_clause}
                ORDER BY created_at DESC, id DESC
                LIMIT :limit
                OFFSET :offset
                """
            ),
            params,
        ).mappings().all()

    return StoredDocumentList(
        items=[
            to_document(row)
            for row in rows
        ],
        total=int(total),
        page=page,
        page_size=page_size,
    )


# ==========================================
# DOWNLOAD ORIGINAL FILE
# ==========================================

@router.get(
    "/{document_id}/file"
)
def download_document(
    document_id: UUID,
    token: BearerTokenDep,
    service: AuthServiceDep,
):

    current_user = service.get_current_user_record(
        token
    )

    require_postgres()

    with get_session_factory()() as session:

        row = session.execute(
            text(
                """
                SELECT
                    original_filename,
                    mime_type,
                    file_data
                FROM documents
                WHERE id = :id
                AND company_id = :company_id
                """
            ),
            {
                "id": document_id,
                "company_id": current_user.company_id,
            },
        ).mappings().first()

    if not row:

        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    safe_ascii = (
        row["original_filename"]
        .encode(
            "ascii",
            errors="ignore"
        )
        .decode()
    )

    safe_ascii = (
        safe_ascii
        .replace('"', "")
        .replace("\\", "")
        .replace("/", "")
        or "document"
    )

    return Response(
        content=bytes(row["file_data"]),
        media_type="application/octet-stream",
        headers={
            "Content-Disposition": (
                f'attachment; filename="{safe_ascii}"'
            ),
            "X-Content-Type-Options": "nosniff",
        },
    )


# ==========================================
# DOCUMENT PROCESSING STATUS
# ==========================================

class DocumentProcessingStatus(BaseModel):
    document_id: UUID
    status: Literal[
        "UPLOADED",
        "PROCESSING",
        "PENDING_REVIEW",
        "REVIEWED",
        "APPROVED",
        "DUPLICATE",
    ]
    extraction_outcome: Literal[
        "SUCCESS",
        "PARTIAL",
        "FAILED",
    ] | None = None
    error_message: str | None = None
    updated_at: datetime


@router.get(
    "/{document_id}/status",
    response_model=DocumentProcessingStatus,
)
def get_document_processing_status(
    document_id: UUID,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    current_user = service.get_current_user_record(token)
    require_postgres()

    with get_session_factory()() as session:
        row = session.execute(
            text(
                """
                SELECT
                    id,
                    status,
                    extraction_outcome,
                    error_message,
                    updated_at
                FROM documents
                WHERE id = :document_id
                  AND company_id = :company_id
                """
            ),
            {
                "document_id": document_id,
                "company_id": current_user.company_id,
            },
        ).mappings().first()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="Document not found.",
        )

    return DocumentProcessingStatus(
        document_id=row["id"],
        status=row["status"],
        extraction_outcome=row["extraction_outcome"],
        error_message=row["error_message"],
        updated_at=row["updated_at"],
    )

# ==========================================
# REPROCESS FAILED DOCUMENT
# ==========================================

@router.post(
    "/{document_id}/reprocess",
    response_model=DocumentProcessingStatus,
    status_code=202,
)
def reprocess_document(
    document_id: UUID,
    background_tasks: BackgroundTasks,
    token: BearerTokenDep,
    service: AuthServiceDep,
):
    """Schedule a new extraction attempt for a failed document.

    Atomically reserves the document by moving it back to
    UPLOADED. This prevents duplicate reprocess requests
    from scheduling competing background jobs.
    """

    current_user = service.get_current_user_record(token)
    require_postgres()

    with get_session_factory().begin() as session:

        row = session.execute(
            text(
                """
                UPDATE documents
                SET
                    status = 'UPLOADED',
                    extraction_outcome = NULL,
                    ai_raw = NULL,
                    ocr_text = NULL,
                    error_message = NULL,
                    updated_at = NOW()
                WHERE id = :document_id
                  AND company_id = :company_id
                  AND status = 'PENDING_REVIEW'
                  AND extraction_outcome = 'FAILED'
                RETURNING
                    id,
                    status,
                    extraction_outcome,
                    error_message,
                    updated_at
                """
            ),
            {
                "document_id": document_id,
                "company_id": current_user.company_id,
            },
        ).mappings().first()

        if row is None:
            existing = session.execute(
                text(
                    """
                    SELECT id
                    FROM documents
                    WHERE id = :document_id
                      AND company_id = :company_id
                    """
                ),
                {
                    "document_id": document_id,
                    "company_id": current_user.company_id,
                },
            ).first()

            if existing is None:
                raise HTTPException(
                    status_code=404,
                    detail="Document not found.",
                )

            raise HTTPException(
                status_code=409,
                detail=(
                    "Document cannot be reprocessed. "
                    "Only documents with a failed extraction "
                    "are eligible."
                ),
            )

    # The database transaction has committed.
    # The worker can now claim the UPLOADED document.
    schedule_document_processing(
        background_tasks=background_tasks,
        document_id=document_id,
        company_id=current_user.company_id,
    )

    return DocumentProcessingStatus(
        document_id=row["id"],
        status=row["status"],
        extraction_outcome=row["extraction_outcome"],
        error_message=row["error_message"],
        updated_at=row["updated_at"],
    )
