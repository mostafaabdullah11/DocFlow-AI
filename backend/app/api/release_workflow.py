
from base64 import b64encode
from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Response,
)

from sqlalchemy import text

from app.api.live_business import (
    private,
    scoped,
)

from app.api.workflow import CurrentUser

from app.core.permissions import check_permission

from app.repositories.postgres_workspace_repository import (
    BUSINESS_JOINS,
    BUCKET_CONDITIONS,
    DOCUMENT_COLUMNS,
    document_metadata,
    document_row,
    full_document,
    lock_company,
)

from app.repositories.release_workflow_repository import (
    ReleaseWorkflow,
)

from app.schemas.workspace import (
    AdvancedDocument,
    AdvancedWorkspaceList,
    ArchiveRequest,
    Bucket,
    BulkItemResult,
    BulkRequest,
    BulkResponse,
    DocumentLanguage,
    Kind,
    RiskLevel,
    State,
    StoredExtraction,
    StoredInvoice,
    StoredPurchaseOrder,
)

from app.services.export_service import generate_export

from app.services.processing_service import (
    verify_processing_configuration,
)

from app.services.workflow_integration import (
    active_actor,
    audit_document,
    document_state,
)


router = APIRouter(
    tags=["Document Management v2"]
)


OPEN_FLAGS = """
(
    EXISTS (
        SELECT 1
        FROM validation_issues v
        WHERE v.company_id = d.company_id
          AND v.document_id = d.id
          AND NOT v.is_acknowledged
    )

    OR EXISTS (
        SELECT 1
        FROM duplicate_flags f
        WHERE f.company_id = d.company_id
          AND f.document_id = d.id
          AND f.resolution = 'UNRESOLVED'
    )

    OR EXISTS (
        SELECT 1
        FROM anomaly_flags a
        WHERE a.company_id = d.company_id
          AND a.document_id = d.id
          AND a.status = 'OPEN'
    )
)
"""


SORT_COLUMNS = {
    "date": "d.created_at",
    "amount": "COALESCE(i.total_amount, p.total_amount)",
    "status": "d.status",
    "supplier": "COALESCE(i.supplier_name, p.supplier_name)",
    "risk": """
        CASE d.risk_level
            WHEN 'CRITICAL' THEN 4
            WHEN 'HIGH' THEN 3
            WHEN 'MEDIUM' THEN 2
            WHEN 'LOW' THEN 1
            ELSE 0
        END
    """,
}


def document_summary(row):

    document = document_metadata(row)

    if (
        row["extraction_outcome"] is not None
        or row["invoice_number"]
        or row["po_number"]
    ):

        extraction = StoredExtraction(
            document_type=row["doc_type"],
            outcome=row["extraction_outcome"],
        )

        if row["doc_type"] == "INVOICE":

            extraction.invoice = StoredInvoice(
                invoice_number=row["invoice_number"],
                supplier_name=row["supplier_name"],
                invoice_date=row["invoice_date"],
                currency=row["currency"],
                total_amount=row["total_amount"],
            )

        else:

            extraction.purchase_order = StoredPurchaseOrder(
                po_number=row["po_number"],
                supplier_name=row["supplier_name"],
                order_date=row["order_date"],
                currency=row["currency"],
                total_amount=row["total_amount"],
            )

        document.extraction = extraction

    return AdvancedDocument(
        **document.model_dump(),
        risk_level=row["risk_level"],
        risk_score=row["risk_score"],
        language=row["language"],
        archived_at=row["archived_at"],
        archived_by=row["archived_by"],
        has_open_flags=row["has_open_flags"],
    )


@router.get(
    "/documents",
    response_model=AdvancedWorkspaceList,
)
@router.get(
    "/operations/live/documents",
    response_model=AdvancedWorkspaceList,
)
def list_documents(
    user: CurrentUser,
    response: Response,
    page: int = Query(1, ge=1),
    page_size: int = Query(5, ge=1, le=100),
    search: str = Query("", max_length=255),
    supplier: str = Query("", max_length=255),
    document_type: Kind | None = None,
    status: State | None = None,
    bucket: Bucket | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    amount_from: Decimal | None = Query(
        None,
        ge=0,
    ),
    amount_to: Decimal | None = Query(
        None,
        ge=0,
    ),
    currency: str | None = Query(
        None,
        pattern=r"^[A-Z]{3}$",
    ),
    risk_level: RiskLevel | None = None,
    language: DocumentLanguage | None = None,
    has_open_flags: bool | None = None,
    uploader: UUID | None = None,
    archived: Literal[
        "active",
        "archived",
        "all",
    ] = "active",
    sort: Literal[
        "date",
        "amount",
        "status",
        "risk",
        "supplier",
    ] = "date",
    direction: Literal[
        "asc",
        "desc",
    ] = "desc",
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    if (
        date_from
        and date_to
        and date_from > date_to
    ):

        raise HTTPException(
            422,
            "Invalid date range.",
        )

    if (
        amount_from is not None
        and amount_to is not None
        and amount_from > amount_to
    ):

        raise HTTPException(
            422,
            "Invalid amount range.",
        )

    conditions = [
        "d.company_id = :company",
    ]

    params = {
        "company": user.company_id,
        "limit": page_size,
        "offset": (page - 1) * page_size,
    }

    def add(condition, key, value):

        conditions.append(condition)

        params[key] = value

    if search.strip():

        add(
            """
            (
                strpos(
                    lower(d.original_filename),
                    lower(:search)
                ) > 0

                OR strpos(
                    lower(COALESCE(
                        i.invoice_number,
                        p.po_number,
                        ''
                    )),
                    lower(:search)
                ) > 0

                OR strpos(
                    lower(COALESCE(
                        i.supplier_name,
                        p.supplier_name,
                        ''
                    )),
                    lower(:search)
                ) > 0
            )
            """,
            "search",
            search.strip(),
        )

    if supplier.strip():

        add(
            """
            strpos(
                lower(COALESCE(
                    i.supplier_name,
                    p.supplier_name,
                    ''
                )),
                lower(:supplier)
            ) > 0
            """,
            "supplier",
            supplier.strip(),
        )

    if document_type:

        add(
            "d.doc_type = :kind",
            "kind",
            document_type,
        )

    if status == "FAILED":

        conditions.append(
            "d.extraction_outcome = 'FAILED'"
        )

    elif status == "PROCESSED":

        conditions.append(
            BUCKET_CONDITIONS["processed"]
        )

    elif status:

        add(
            "d.status = :status",
            "status",
            (
                "PENDING_REVIEW"
                if status == "REVIEW_REQUIRED"
                else status
            ),
        )

    if bucket:

        conditions.append(
            BUCKET_CONDITIONS[bucket]
        )

    if date_from:

        add(
            """
            d.created_at >= (
                CAST(CAST(:start AS date) AS timestamp)
                AT TIME ZONE 'UTC'
            )
            """,
            "start",
            date_from,
        )

    if date_to:

        add(
            """
            d.created_at < (
                (CAST(:end AS date) + INTERVAL '1 day')
                AT TIME ZONE 'UTC'
            )
            """,
            "end",
            date_to,
        )

    if amount_from is not None:

        add(
            """
            COALESCE(i.total_amount, p.total_amount)
                >= :amount_from
            """,
            "amount_from",
            amount_from,
        )

    if amount_to is not None:

        add(
            """
            COALESCE(i.total_amount, p.total_amount)
                <= :amount_to
            """,
            "amount_to",
            amount_to,
        )

    if currency:

        add(
            "COALESCE(i.currency, p.currency) = :currency",
            "currency",
            currency,
        )

    if risk_level:

        add(
            "d.risk_level = :risk",
            "risk",
            risk_level,
        )

    if language:

        add(
            "d.language = :language",
            "language",
            language,
        )

    if uploader:

        add(
            "d.uploaded_by = :uploader",
            "uploader",
            uploader,
        )

    if has_open_flags is not None:

        conditions.append(
            OPEN_FLAGS
            if has_open_flags
            else f"NOT {OPEN_FLAGS}"
        )

    if archived == "active":

        conditions.append(
            "d.archived_at IS NULL"
        )

    elif archived == "archived":

        conditions.append(
            "d.archived_at IS NOT NULL"
        )

    where = " AND ".join(conditions)

    order_column = SORT_COLUMNS[sort]

    order_direction = direction.upper()

    with scoped(user) as session:

        total = session.execute(
            text(f"""
                SELECT COUNT(*)
                FROM documents d
                {BUSINESS_JOINS}
                WHERE {where}
            """),
            params,
        ).scalar_one()

        rows = session.execute(
            text(f"""
                SELECT
                    {DOCUMENT_COLUMNS},

                    d.risk_level,
                    d.risk_score,
                    d.language,

                    d.archived_at,
                    d.archived_by,

                    {OPEN_FLAGS} AS has_open_flags,

                    i.invoice_number,
                    p.po_number,

                    i.invoice_date,
                    p.order_date,

                    COALESCE(
                        i.supplier_name,
                        p.supplier_name
                    ) AS supplier_name,

                    COALESCE(
                        i.currency,
                        p.currency
                    ) AS currency,

                    COALESCE(
                        i.total_amount,
                        p.total_amount
                    ) AS total_amount

                FROM documents d

                {BUSINESS_JOINS}

                WHERE {where}

                ORDER BY
                    {order_column}
                    {order_direction}
                    NULLS LAST,
                    d.id DESC

                LIMIT :limit
                OFFSET :offset
            """),
            params,
        ).mappings().all()

        items = [
            document_summary(row)
            for row in rows
        ]

    return AdvancedWorkspaceList(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
    )


def change_archive_state(
    session,
    user,
    document_id,
    *,
    archive,
    note,
    revision=None,
):

    actor = active_actor(
        session,
        user.company_id,
        user.id,
    )

    check_permission(
        actor.role,
        (
            "documents:archive"
            if archive
            else "documents:restore"
        ),
    )

    lock_company(
        session,
        user.company_id,
    )

    doc = document_state(
        session,
        user.company_id,
        document_id,
    )

    if (
        revision is not None
        and revision != doc["updated_at"]
    ):

        raise HTTPException(
            409,
            "Document changed. Refresh before continuing.",
        )

    if doc["status"] in {
        "APPROVED",
        "PROCESSING",
    }:

        raise HTTPException(
            409,
            "Approved or processing documents cannot be archived or restored.",
        )

    if archive and doc["archived_at"] is not None:

        return {
            "document_id": document_id,
            "archived": True,
            "message": "Document is already archived.",
        }

    if not archive and doc["archived_at"] is None:

        return {
            "document_id": document_id,
            "archived": False,
            "message": "Document is already active.",
        }

    params = {
        "company": user.company_id,
        "document": document_id,
        "actor": user.id,
    }

    if archive:

        session.execute(
            text("""
                UPDATE documents

                SET archived_at = clock_timestamp(),
                    archived_by = :actor,
                    updated_at = clock_timestamp()

                WHERE company_id = :company
                  AND id = :document
            """),
            params,
        )

    else:

        session.execute(
            text("""
                UPDATE documents

                SET archived_at = NULL,
                    archived_by = NULL,

                    status = CASE
                        WHEN status = 'REVIEWED'
                            THEN 'PENDING_REVIEW'
                        ELSE status
                    END,

                    reviewed_by = CASE
                        WHEN status = 'REVIEWED'
                            THEN NULL
                        ELSE reviewed_by
                    END,

                    reviewed_at = CASE
                        WHEN status = 'REVIEWED'
                            THEN NULL
                        ELSE reviewed_at
                    END,

                    updated_at = clock_timestamp()

                WHERE company_id = :company
                  AND id = :document
            """),
            params,
        )

    audit_document(
        session,
        doc,
        actor,
        (
            "document.archive"
            if archive
            else "document.restore"
        ),
        {
            "archived": archive,
            "reason": note,
        },
    )

    return {
        "document_id": document_id,
        "archived": archive,
        "message": (
            "Document archived."
            if archive
            else "Document restored."
        ),
    }


@router.post(
    "/documents/{document_id}/archive"
)
def archive_document(
    document_id: UUID,
    body: ArchiveRequest,
    user: CurrentUser,
    response: Response,
):

    private(response)

    check_permission(
        user.role,
        "documents:archive",
    )

    with scoped(user) as session:

        return change_archive_state(
            session,
            user,
            document_id,
            archive=True,
            note=body.note,
            revision=body.revision,
        )


@router.post(
    "/documents/{document_id}/restore"
)
def restore_document(
    document_id: UUID,
    body: ArchiveRequest,
    user: CurrentUser,
    response: Response,
):

    private(response)

    check_permission(
        user.role,
        "documents:restore",
    )

    with scoped(user) as session:

        return change_archive_state(
            session,
            user,
            document_id,
            archive=False,
            note=body.note,
            revision=body.revision,
        )


def bulk_export(user, body):

    check_permission(
        user.role,
        "exports:create",
    )

    documents = []
    results = []

    for document_id in body.ids:

        try:

            with scoped(user) as session:

                lock_company(
                    session,
                    user.company_id,
                )

                actor = active_actor(
                    session,
                    user.company_id,
                    user.id,
                )

                check_permission(
                    actor.role,
                    "exports:create",
                )

                state = document_state(
                    session,
                    user.company_id,
                    document_id,
                )

                if (
                    state["status"] != "APPROVED"
                    or state["archived_at"] is not None
                ):

                    raise HTTPException(
                        409,
                        "Only active approved documents can be exported.",
                    )

                document = full_document(
                    session,
                    document_row(
                        session,
                        user.company_id,
                        document_id,
                    ),
                )

                if document.extraction is None:

                    raise HTTPException(
                        409,
                        "Document has no extracted data.",
                    )

                audit_document(
                    session,
                    state,
                    actor,
                    "document.export",
                    {
                        "export_format": body.format,
                    },
                )

            documents.append(document)

            results.append(
                BulkItemResult(
                    document_id=document_id,
                    success=True,
                    message="Selected for export.",
                )
            )

        except HTTPException as exc:

            results.append(
                BulkItemResult(
                    document_id=document_id,
                    success=False,
                    message=str(exc.detail),
                )
            )

    encoded = None

    if documents:

        content = generate_export(
            documents,
            body.format,
        )

        encoded = b64encode(
            content
        ).decode("ascii")

    return BulkResponse(
        action="export",
        total=len(results),
        succeeded=len(documents),
        failed=len(results) - len(documents),
        results=results,
        export_base64=encoded,
        export_filename=(
            f"docflow_documents.{body.format}"
            if encoded
            else None
        ),
    )


@router.post(
    "/documents/bulk",
    response_model=BulkResponse,
)
def bulk_documents(
    body: BulkRequest,
    user: CurrentUser,
    response: Response,
):

    private(response)

    permission = {
        "archive": "documents:archive",
        "restore": "documents:restore",
        "reprocess": "documents:edit",
        "export": "exports:create",
    }[body.action]

    check_permission(
        user.role,
        permission,
    )

    if body.action == "export":

        return bulk_export(
            user,
            body,
        )

    if body.action == "reprocess":

        verify_processing_configuration()

    results = []

    for document_id in body.ids:

        try:

            if body.action == "reprocess":

                ReleaseWorkflow().begin_processing(
                    user.company_id,
                    user.id,
                    document_id,
                    retry=True,
                    durable=True,
                )

                message = "Processing job queued."

            else:

                with scoped(user) as session:

                    result = change_archive_state(
                        session,
                        user,
                        document_id,
                        archive=(
                            body.action == "archive"
                        ),
                        note=body.note,
                    )

                    message = result["message"]

            results.append(
                BulkItemResult(
                    document_id=document_id,
                    success=True,
                    message=message,
                )
            )

        except HTTPException as exc:

            results.append(
                BulkItemResult(
                    document_id=document_id,
                    success=False,
                    message=str(exc.detail),
                )
            )

    succeeded = sum(
        item.success
        for item in results
    )

    return BulkResponse(
        action=body.action,
        total=len(results),
        succeeded=succeeded,
        failed=len(results) - succeeded,
        results=results,
    )
