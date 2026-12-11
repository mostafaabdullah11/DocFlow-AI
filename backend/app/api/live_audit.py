"""Tenant-scoped audit log, CSV export and integrity verification."""

import csv
import io
import json

from ipaddress import ip_address
from typing import Annotated, Literal
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
)
from fastapi.encoders import jsonable_encoder
from pydantic import AwareDatetime
from sqlalchemy import text

from app.api.live_business import scoped
from app.api.workflow import CurrentUser
from app.core.permissions import check_permission
from app.services.export_service import safe_cell


router = APIRouter(tags=["Audit log"])


COLUMNS = """
    id::text AS id,
    actor_user_id,
    actor_role,
    action,
    entity_type,
    entity_id,
    outcome,
    ip_address::text AS ip_address,
    user_agent,
    request_id,
    details,
    created_at
"""


def filters(
    actor: UUID | None = None,
    action: str | None = Query(None, max_length=100),
    entity: str | None = Query(None, max_length=100),
    entity_id: UUID | None = None,
    outcome: Literal["SUCCESS", "DENIED", "FAILURE"] | None = None,
    date_from: AwareDatetime | None = Query(None, alias="from"),
    date_to: AwareDatetime | None = Query(None, alias="to"),
):

    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "Invalid date range.")

    return {
        "actor": actor,
        "action": action,
        "entity": entity,
        "entity_id": entity_id,
        "outcome": outcome,
        "date_from": date_from,
        "date_to": date_to,
    }


AuditFilters = Annotated[dict, Depends(filters)]


WHERE = """
    company_id = :company
    AND (
        CAST(:actor AS uuid) IS NULL
        OR actor_user_id = :actor
    )
    AND (
        CAST(:action AS text) IS NULL
        OR action = :action
    )
    AND (
        CAST(:entity AS text) IS NULL
        OR entity_type = :entity
    )
    AND (
        CAST(:entity_id AS uuid) IS NULL
        OR entity_id = :entity_id
    )
    AND (
        CAST(:outcome AS text) IS NULL
        OR outcome = :outcome
    )
    AND (
        CAST(:date_from AS timestamptz) IS NULL
        OR created_at >= :date_from
    )
    AND (
        CAST(:date_to AS timestamptz) IS NULL
        OR created_at <= :date_to
    )
"""


@router.get("/audit-logs")
def list_audit(
    user: CurrentUser,
    response: Response,
    criteria: AuditFilters,
    page: int = Query(1, ge=1, le=100000),
    size: int = Query(25, ge=1, le=100),
):

    check_permission(user.role, "audit:view")

    response.headers["Cache-Control"] = "private, no-store"

    p = {
        **criteria,
        "company": user.company_id,
        "size": size,
        "offset": (page - 1) * size,
    }

    with scoped(user) as session:

        total = session.execute(
            text(
                f"SELECT count(*) FROM audit_logs WHERE {WHERE}"
            ),
            p,
        ).scalar_one()

        result = session.execute(
            text(f"""
                SELECT {COLUMNS}
                FROM audit_logs
                WHERE {WHERE}
                ORDER BY created_at DESC, audit_logs.id DESC
                LIMIT :size OFFSET :offset
            """),
            p,
        ).mappings().all()

    return jsonable_encoder({
        "items": [dict(r) for r in result],
        "total": total,
        "page": page,
        "size": size,
    })


@router.get("/audit-logs/verify")
def verify(
    user: CurrentUser,
    response: Response,
):

    check_permission(user.role, "audit:verify")

    response.headers["Cache-Control"] = "private, no-store"

    with scoped(user) as session:

        result = session.execute(
            text("""
                SELECT
                    valid,
                    first_broken_id::text AS first_broken_id,
                    checked
                FROM verify_audit_chain(:company)
            """),
            {"company": user.company_id},
        ).mappings().one()

        return dict(result)


def csv_content(items):

    out = io.StringIO(newline="")

    fields = [
        "id",
        "actor_user_id",
        "actor_role",
        "action",
        "entity_type",
        "entity_id",
        "outcome",
        "created_at",
        "ip_address",
        "user_agent",
        "request_id",
        "details",
    ]

    writer = csv.writer(out)

    writer.writerow(fields)

    for row in items:

        writer.writerow([
            safe_cell(
                json.dumps(
                    row.get(k),
                    ensure_ascii=False,
                )
                if k == "details"
                else row.get(k)
            )
            for k in fields
        ])

    return out.getvalue()


@router.get("/audit-logs/export")
def export(
    user: CurrentUser,
    request: Request,
    criteria: AuditFilters,
    format: Literal["csv"] = "csv",
):

    check_permission(user.role, "audit:export")

    p = {
        **criteria,
        "company": user.company_id,
    }

    with scoped(user) as session:

        result = session.execute(
            text(f"""
                SELECT {COLUMNS}
                FROM audit_logs
                WHERE {WHERE}
                ORDER BY created_at DESC, audit_logs.id DESC
                LIMIT 10001
            """),
            p,
        ).mappings().all()

        if len(result) > 10000:
            raise HTTPException(
                422,
                "Narrow the filters to export at most 10000 entries.",
            )

        content = csv_content(result)

        try:

            ip = (
                str(ip_address(request.client.host))
                if request.client
                else None
            )

        except ValueError:

            ip = None

        session.execute(
            text("""
                INSERT INTO audit_logs(
                    company_id,
                    actor_user_id,
                    actor_role,
                    action,
                    entity_type,
                    outcome,
                    ip_address,
                    user_agent,
                    request_id,
                    details
                )

                VALUES (
                    :company,
                    :actor,
                    :role,
                    'audit.export',
                    'audit_log',
                    'SUCCESS',
                    CAST(:ip AS inet),
                    :agent,
                    :request_id,
                    jsonb_build_object(
                        'export_format',
                        CAST(:format AS text)
                    )
                )
            """),
            {
                "company": user.company_id,
                "actor": user.id,
                "role": user.role.value,
                "ip": ip,
                "agent": request.headers.get(
                    "user-agent", ""
                )[:256],
                "request_id": getattr(
                    request.state,
                    "request_id",
                    None,
                ),
                "format": format,
            },
        )

    return Response(
        content="\ufeff" + content,
        media_type="text/csv",
        headers={
            "Cache-Control": "private, no-store",
            "Content-Disposition": (
                'attachment; filename="audit-logs.csv"'
            ),
        },
    )