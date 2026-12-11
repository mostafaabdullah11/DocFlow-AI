"""Live intelligence review endpoints."""

from datetime import datetime
from typing import Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
)

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
)

from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    scoped,
)

from app.api.live_features import audit

from app.api.workflow import CurrentUser

from app.core.permissions import check_permission

from app.repositories.postgres_workspace_repository import (
    document_row,
    full_document,
    lock_company,
)

from app.services.matching_service import (
    compare_documents,
)

from app.services.live_intelligence import (
    analyze_document,
    check_revision,
    get_document,
    json_value,
    query_rows,
    recalculate_risk,
    require_editable,
)


router = APIRouter(
    tags=["Live AI Intelligence"]
)


class RevisionInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
    )

    revision: AwareDatetime


class ResolveAnomalyInput(RevisionInput):

    status: Literal[
        "RESOLVED",
        "DISMISSED",
    ]

    note: str = Field(
        min_length=1,
        max_length=500,
    )


def permitted(user):

    check_permission(
        user.role,
        "flags:resolve",
    )


def load_anomalies(
    session,
    company,
    document_id,
):

    return query_rows(
        session,
        """
        SELECT

            id,
            code,
            severity,
            explanation,
            evidence,
            status,
            resolution_note,
            resolved_at,
            detected_at

        FROM anomaly_flags

        WHERE company_id=:company
          AND document_id=:document

        ORDER BY

            CASE status
                WHEN 'OPEN' THEN 0
                ELSE 1
            END,

            CASE severity
                WHEN 'CRITICAL' THEN 0
                WHEN 'HIGH' THEN 1
                WHEN 'MEDIUM' THEN 2
                ELSE 3
            END,

            detected_at DESC,

            id
        """,
        {
            "company": company,
            "document": document_id,
        },
    )


def load_duplicates(
    session,
    company,
    document_id,
):

    return query_rows(
        session,
        """
        SELECT

            f.id,

            f.document_id,

            f.matched_document_id,

            f.basis,

            f.similarity_score,

            f.explanation,

            f.resolution,

            f.resolution_note,

            d.original_filename AS matched_file_name,

            d.status AS matched_document_status,

            d.archived_at AS matched_archived_at,

            i.invoice_number AS matched_number,

            i.supplier_name AS matched_supplier,

            i.invoice_date AS matched_date,

            i.total_amount AS matched_total,

            i.currency AS matched_currency

        FROM duplicate_flags f

        JOIN documents d
          ON d.company_id=f.company_id
         AND d.id=f.matched_document_id

        LEFT JOIN invoices i
          ON i.company_id=d.company_id
         AND i.document_id=d.id

        WHERE f.company_id=:company

          AND f.document_id=:document

        ORDER BY

            CASE f.resolution

                WHEN 'UNRESOLVED' THEN 0

                ELSE 1

            END,

            f.similarity_score DESC NULLS LAST,

            f.id
        """,
        {
            "company": company,
            "document": document_id,
        },
    )


def load_suggestions(
    session,
    company,
    document_id,
):

    result = query_rows(
        session,
        """
        SELECT

            s.id,

            s.invoice_document_id,

            s.po_document_id,

            s.rank,

            s.score,

            s.breakdown,

            s.dismissed_at,

            s.created_at,

            inv.updated_at AS invoice_revision,

            po.updated_at AS po_revision,

            po.archived_at AS po_archived_at,

            EXISTS (

                SELECT 1

                FROM po_matches m

                JOIN invoices i
                  ON i.company_id=m.company_id
                 AND i.id=m.invoice_id

                JOIN purchase_orders p
                  ON p.company_id=m.company_id
                 AND p.id=m.purchase_order_id

                WHERE m.company_id=s.company_id

                  AND i.document_id=
                      s.invoice_document_id

                  AND p.document_id=
                      s.po_document_id

            ) AS comparison_exists

        FROM po_match_suggestions s

        JOIN documents inv
          ON inv.company_id=s.company_id
         AND inv.id=s.invoice_document_id

        JOIN documents po
          ON po.company_id=s.company_id
         AND po.id=s.po_document_id

        WHERE s.company_id=:company

          AND s.invoice_document_id=:document

          AND s.dismissed_at IS NULL

        ORDER BY s.rank,s.id

        LIMIT 3
        """,
        {
            "company": company,
            "document": document_id,
        },
    )

    for item in result:

        detail = item["breakdown"] or {}

        item["stale"] = (

            detail.get("invoice_revision")
            != item["invoice_revision"].isoformat()

            or detail.get("po_revision")
            != item["po_revision"].isoformat()

            or item["po_archived_at"] is not None

        )

    return result


def invoice_header(
    session,
    company,
    document_id,
):

    row = session.execute(
        text("""
            SELECT

                invoice_number AS number,

                supplier_name AS supplier,

                invoice_date AS date,

                currency,

                total_amount AS total

            FROM invoices

            WHERE company_id=:company
              AND document_id=:document
        """),
        {
            "company": company,
            "document": document_id,
        },
    ).mappings().one_or_none()

    return dict(row) if row else None


@router.get(
    "/documents/{document_id}/intelligence"
)
def intelligence(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
):

    permitted(user)

    private(response)

    with scoped(user) as session:

        document = get_document(
            session,
            user.company_id,
            document_id,
        )

        return payload({

            "document_id": document_id,

            "document_type": document["doc_type"],

            "status": document["status"],

            "archived": (
                document["archived_at"] is not None
            ),

            "revision": document["updated_at"],

            "risk_score": document["risk_score"],

            "risk_level": document["risk_level"],

            "invoice": invoice_header(
                session,
                user.company_id,
                document_id,
            ),

            "anomalies": load_anomalies(
                session,
                user.company_id,
                document_id,
            ),

            "duplicates": load_duplicates(
                session,
                user.company_id,
                document_id,
            ),

            "suggestions": load_suggestions(
                session,
                user.company_id,
                document_id,
            ),

        })


@router.post(
    "/documents/{document_id}/intelligence/refresh"
)
def refresh(
    document_id: UUID,
    body: RevisionInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    permitted(user)

    private(response)

    with scoped(user) as session:

        lock_company(
            session,
            user.company_id,
        )

        document = get_document(
            session,
            user.company_id,
            document_id,
            lock=True,
        )

        require_editable(document)

        check_revision(
            document,
            body.revision,
        )

        result = analyze_document(
            session,
            user.company_id,
            document_id,
            user.id,
        )

        audit(
            session,
            user,
            request,
            "intelligence.refresh",
            "document",
            document_id,
        )

        return payload(result)


@router.get(
    "/documents/{document_id}/anomalies"
)
def anomalies(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
):

    permitted(user)

    private(response)

    with scoped(user) as session:

        document = get_document(
            session,
            user.company_id,
            document_id,
        )

        return payload({

            "document_id": document_id,

            "risk_score": document["risk_score"],

            "risk_level": document["risk_level"],

            "items": load_anomalies(
                session,
                user.company_id,
                document_id,
            ),

        })


@router.post(
    "/anomalies/{flag_id}/resolve"
)
def resolve_anomaly(
    flag_id: UUID,
    body: ResolveAnomalyInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    permitted(user)

    private(response)

    note = body.note.strip()

    if not note:

        raise HTTPException(
            422,
            "A resolution note is required.",
        )

    with scoped(user) as session:

        lock_company(
            session,
            user.company_id,
        )

        flag = session.execute(
            text("""
                SELECT

                    id,
                    document_id,
                    status

                FROM anomaly_flags

                WHERE company_id=:company
                  AND id=:flag

                FOR UPDATE
            """),
            {
                "company": user.company_id,
                "flag": flag_id,
            },
        ).mappings().one_or_none()

        if flag is None:

            raise HTTPException(
                404,
                "Anomaly flag not found.",
            )

        if flag["status"] != "OPEN":

            raise HTTPException(
                409,
                "This anomaly has already been reviewed.",
            )

        document_id = flag["document_id"]

        document = get_document(
            session,
            user.company_id,
            document_id,
            lock=True,
        )

        require_editable(document)

        check_revision(
            document,
            body.revision,
        )

        session.execute(
            text("""
                UPDATE anomaly_flags

                SET

                    status=:status,

                    resolution_note=:note,

                    resolved_by=:actor,

                    resolved_at=clock_timestamp()

                WHERE company_id=:company
                  AND id=:flag
                  AND status='OPEN'
            """),
            {
                "company": user.company_id,
                "flag": flag_id,
                "actor": user.id,
                "status": body.status,
                "note": note,
            },
        )

        score, level = recalculate_risk(
            session,
            user.company_id,
            document_id,
        )

        revision = session.execute(
            text("""
                UPDATE documents

                SET updated_at=clock_timestamp()

                WHERE company_id=:company
                  AND id=:document

                RETURNING updated_at
            """),
            {
                "company": user.company_id,
                "document": document_id,
            },
        ).scalar_one()

        audit(
            session,
            user,
            request,
            "anomaly.resolve",
            "anomaly_flag",
            flag_id,
        )

        return payload({

            "id": flag_id,

            "status": body.status,

            "risk_score": score,

            "risk_level": level,

            "revision": revision,

        })


@router.get(
    "/documents/{document_id}/po-suggestions"
)
def suggestions(
    document_id: UUID,
    user: CurrentUser,
    response: Response,
):

    permitted(user)

    private(response)

    with scoped(user) as session:

        get_document(
            session,
            user.company_id,
            document_id,
        )

        return payload({

            "items": load_suggestions(
                session,
                user.company_id,
                document_id,
            ),

        })


def get_suggestion(
    session,
    company,
    suggestion_id,
):

    suggestion = session.execute(
        text("""
            SELECT *

            FROM po_match_suggestions

            WHERE company_id=:company
              AND id=:suggestion

            FOR UPDATE
        """),
        {
            "company": company,
            "suggestion": suggestion_id,
        },
    ).mappings().one_or_none()

    if suggestion is None:

        raise HTTPException(
            404,
            "PO suggestion not found.",
        )

    if suggestion["dismissed_at"] is not None:

        raise HTTPException(
            409,
            "This suggestion was already dismissed.",
        )

    return dict(suggestion)


def validate_suggestion(
    session,
    company,
    suggestion,
    revision,
):

    invoice = get_document(
        session,
        company,
        suggestion["invoice_document_id"],
        lock=True,
    )

    po = get_document(
        session,
        company,
        suggestion["po_document_id"],
        lock=True,
    )

    require_editable(invoice)

    check_revision(
        invoice,
        revision,
    )

    detail = suggestion["breakdown"] or {}

    try:

        invoice_revision = datetime.fromisoformat(
            detail["invoice_revision"]
        )

        po_revision = datetime.fromisoformat(
            detail["po_revision"]
        )

    except (
        KeyError,
        ValueError,
        TypeError,
    ):

        raise HTTPException(
            409,
            "Refresh legacy suggestions before accepting.",
        ) from None

    if (

        invoice["updated_at"] != invoice_revision

        or po["updated_at"] != po_revision

        or po["archived_at"] is not None

        or po["status"] not in {

            "PENDING_REVIEW",
            "REVIEWED",
            "APPROVED",

        }

    ):

        raise HTTPException(
            409,
            "Suggestion is outdated. Run intelligence again.",
        )

    return invoice, po


@router.post(
    "/po-suggestions/{suggestion_id}/dismiss"
)
def dismiss_suggestion(
    suggestion_id: UUID,
    body: RevisionInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    permitted(user)

    check_permission(
        user.role,
        "matches:manage",
    )

    private(response)

    with scoped(user) as session:

        lock_company(
            session,
            user.company_id,
        )

        suggestion = get_suggestion(
            session,
            user.company_id,
            suggestion_id,
        )

        invoice = get_document(
            session,
            user.company_id,
            suggestion["invoice_document_id"],
            lock=True,
        )

        require_editable(invoice)

        check_revision(
            invoice,
            body.revision,
        )

        session.execute(
            text("""
                UPDATE po_match_suggestions

                SET dismissed_at=clock_timestamp()

                WHERE company_id=:company
                  AND id=:suggestion
                  AND dismissed_at IS NULL
            """),
            {
                "company": user.company_id,
                "suggestion": suggestion_id,
            },
        )

        audit(
            session,
            user,
            request,
            "po_suggestion.dismiss",
            "po_match_suggestion",
            suggestion_id,
        )

        return {
            "id": suggestion_id,
            "status": "DISMISSED",
        }


@router.post(
    "/po-suggestions/{suggestion_id}/accept"
)
def accept_suggestion(
    suggestion_id: UUID,
    body: RevisionInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    permitted(user)

    check_permission(
        user.role,
        "matches:manage",
    )

    private(response)

    with scoped(user) as session:

        lock_company(
            session,
            user.company_id,
        )

        suggestion = get_suggestion(
            session,
            user.company_id,
            suggestion_id,
        )

        invoice, po = validate_suggestion(
            session,
            user.company_id,
            suggestion,
            body.revision,
        )

        if (

            invoice["doc_type"] != "INVOICE"

            or po["doc_type"] != "PO"

        ):

            raise HTTPException(
                422,
                "Invoice and purchase order required.",
            )

        detail = suggestion["breakdown"] or {}

        if detail.get("conflicts"):

            raise HTTPException(
                409,
                "The suggestion contains conflicting evidence. "
                "Review the documents manually.",
            )

        invoice_model = full_document(
            session,
            document_row(
                session,
                user.company_id,
                invoice["id"],
            ),
        )

        po_model = full_document(
            session,
            document_row(
                session,
                user.company_id,
                po["id"],
            ),
        )

        try:

            comparison = compare_documents(
                invoice_model,
                po_model,
            )

        except ValueError as error:

            raise HTTPException(
                422,
                str(error),
            ) from error

        params = {

            "company": user.company_id,

            "invoice_document": invoice["id"],

            "po_document": po["id"],

            "actor": user.id,

            "result": comparison["result"],

            "differences": json_value(
                comparison
            ),

        }

        match_id = session.execute(
            text("""
                INSERT INTO po_matches(

                    company_id,
                    invoice_id,
                    purchase_order_id,
                    result,
                    differences,
                    created_by

                )

                SELECT

                    :company,
                    i.id,
                    p.id,
                    :result,
                    CAST(:differences AS jsonb),
                    :actor

                FROM invoices i

                CROSS JOIN purchase_orders p

                WHERE i.company_id=:company

                  AND p.company_id=:company

                  AND i.document_id=:invoice_document

                  AND p.document_id=:po_document

                ON CONFLICT(
                    invoice_id,
                    purchase_order_id
                )

                DO UPDATE SET

                    result=EXCLUDED.result,

                    differences=EXCLUDED.differences,

                    created_by=EXCLUDED.created_by,

                    created_at=clock_timestamp()

                WHERE po_matches.company_id=
                    EXCLUDED.company_id

                RETURNING id
            """),
            params,
        ).scalar_one()

        revision = session.execute(
            text("""
                UPDATE documents

                SET

                    status='PENDING_REVIEW',

                    reviewed_by=NULL,

                    reviewed_at=NULL,

                    updated_at=clock_timestamp()

                WHERE company_id=:company

                  AND id=:invoice_document

                RETURNING updated_at
            """),
            params,
        ).scalar_one()

        audit(
            session,
            user,
            request,
            "po_suggestion.accept",
            "po_match_suggestion",
            suggestion_id,
        )

        return payload({

            "suggestion_id": suggestion_id,

            "match_id": match_id,

            "status": "COMPARISON_SAVED",

            "revision": revision,

            "financial_posting_created": False,

            "comparison": comparison,

        })