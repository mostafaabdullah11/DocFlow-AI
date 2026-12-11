"""Read-only ETA records and posted-ledger forecasting."""

from dataclasses import asdict

from datetime import (
    datetime,
    timedelta,
    timezone,
)

from typing import Annotated, Literal
from uuid import UUID, uuid4

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    Response,
)

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    rows,
    scoped,
)

from app.api.live_features import audit
from app.api.workflow import CurrentUser
from app.core.permissions import check_permission

from app.integrations.eta_connector import EtaError

from app.services.business_reporting import forecast_rows


router = APIRouter(
    tags=["Live integrations and forecasting"]
)


def get_eta_connector_factory():

    def unavailable(connection):

        raise EtaError(
            "EXTERNAL_ACCESS_PENDING"
        )

    return unavailable


Factory = Annotated[
    object,
    Depends(get_eta_connector_factory),
]


class SyncInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid"
    )

    start: datetime
    end: datetime

    direction: Literal[
        "Sent",
        "Received",
    ]

    max_pages: int = Field(
        5,
        ge=1,
        le=5,
    )


@router.get("/eta/sync-status")
def eta_status(
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "company:settings",
    )

    private(response)

    with scoped(user) as session:

        accounts = rows(
            session,
            """
            SELECT
                id,
                account_label,
                readiness,
                connected_at,
                disconnected_at,
                last_error_category
            FROM external_connections
            WHERE company_id=:company
              AND provider='ETA'
            ORDER BY connected_at DESC
            """,
            {
                "company": user.company_id
            },
        )

        checked = session.execute(
            text("""
                SELECT max(status_checked_at)
                FROM external_invoice_records
                WHERE company_id=:company
                  AND authority='ETA'
            """),
            {
                "company": user.company_id
            },
        ).scalar_one()

    return payload({
        "connections": accounts,
        "last_record_checked_at": checked,
        "read_only": True,
        "requires_authorized_transport": True,
    })


@router.get("/eta/documents")
def eta_documents(
    user: CurrentUser,
    response: Response,
    status: Literal[
        "VALID",
        "INVALID",
        "SUBMITTED",
        "REJECTED",
        "CANCELLED",
    ] | None = None,
    direction: Literal[
        "Sent",
        "Received",
    ] | None = None,
    tax_id: str | None = Query(
        None,
        min_length=1,
        max_length=256,
    ),
    q: str = Query("", max_length=128),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
):

    check_permission(
        user.role,
        "company:settings",
    )

    private(response)

    if direction and not (
        tax_id and tax_id.strip()
    ):
        raise HTTPException(
            422,
            "A tax ID is required for a direction filter.",
        )

    p = {
        "company": user.company_id,
        "status": status,
        "direction": direction,
        "tax_id": tax_id.strip() if tax_id else None,
        "q": q.strip(),
        "size": size,
        "offset": (page - 1) * size,
    }

    with scoped(user) as session:

        result = rows(
            session,
            """
            SELECT
                e.id,
                e.official_uuid,
                e.internal_id,
                e.issuer_tax_id,
                e.receiver_tax_id,
                e.record_type,
                e.external_status,
                e.reported_currency,
                e.reported_total,
                e.status_checked_at,
                e.canonical_document_id,
                d.status AS local_approval_status,
                d.archived_at
            FROM external_invoice_records e
            LEFT JOIN documents d
              ON d.company_id=e.company_id
             AND d.id=e.canonical_document_id
            WHERE e.company_id=:company
              AND e.authority='ETA'
              AND (
                  CAST(:status AS text) IS NULL
                  OR upper(e.external_status)=:status
              )
              AND (
                  CAST(:direction AS text) IS NULL
                  OR (
                      :direction='Sent'
                      AND e.issuer_tax_id=:tax_id
                  )
                  OR (
                      :direction='Received'
                      AND e.receiver_tax_id=:tax_id
                  )
              )
              AND (
                  CAST(:q AS text)=''
                  OR strpos(
                      lower(e.official_uuid),
                      lower(:q)
                  )>0
                  OR strpos(
                      lower(coalesce(e.internal_id,'')),
                      lower(:q)
                  )>0
              )
            ORDER BY
                e.status_checked_at DESC NULLS LAST,
                e.id
            LIMIT :size OFFSET :offset
            """,
            p,
        )

    return payload({
        "items": result,
        "page": page,
        "size": size,
    })


@router.get("/eta/documents/{record_id}/timeline")
def eta_timeline(
    record_id: UUID,
    user: CurrentUser,
    response: Response,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=100),
):

    check_permission(
        user.role,
        "company:settings",
    )

    private(response)

    p = {
        "company": user.company_id,
        "record": record_id,
        "size": size,
        "offset": (page - 1) * size,
    }

    with scoped(user) as session:

        exists = session.execute(
            text("""
                SELECT 1
                FROM external_invoice_records
                WHERE company_id=:company
                  AND id=:record
                  AND authority='ETA'
            """),
            p,
        ).scalar_one_or_none()

        if exists is None:

            raise HTTPException(
                404,
                "ETA record not found.",
            )

        result = rows(
            session,
            """
            SELECT
                id,
                old_status,
                new_status,
                observed_at
            FROM external_invoice_status_events
            WHERE company_id=:company
              AND external_invoice_record_id=:record
            ORDER BY observed_at DESC,id
            LIMIT :size OFFSET :offset
            """,
            p,
        )

    return payload({
        "items": result,
        "page": page,
        "size": size,
    })


@router.post("/eta/connections/{connection_id}/sync")
def eta_sync(
    connection_id: UUID,
    body: SyncInput,
    user: CurrentUser,
    request: Request,
    response: Response,
    factory: Factory,
):

    check_permission(
        user.role,
        "company:settings",
    )

    private(response)

    if (
        body.start.tzinfo is None
        or body.end.tzinfo is None
        or body.end <= body.start
        or body.end - body.start > timedelta(days=30)
    ):
        raise HTTPException(
            422,
            "INVALID_WINDOW",
        )

    p = {
        "company": user.company_id,
        "connection": connection_id,
    }

    with scoped(user) as session:

        connection = session.execute(
            text("""
                SELECT
                    id,
                    company_id,
                    credential_envelope_ref,
                    connected_at,
                    readiness
                FROM external_connections
                WHERE company_id=:company
                  AND id=:connection
                  AND provider='ETA'
                  AND disconnected_at IS NULL
            """),
            p,
        ).mappings().one_or_none()

        if connection is None:

            raise HTTPException(
                404,
                "ETA connection not found.",
            )

        connection = dict(connection)

    if not connection["credential_envelope_ref"]:

        raise HTTPException(
            503,
            "EXTERNAL_ACCESS_PENDING",
        )

    observed = datetime.now(
        timezone.utc
    )

    try:

        connector = factory(connection)

        records, more = connector.search(
            body.start,
            body.end,
            body.direction,
            body.max_pages,
        )

    except EtaError as exc:

        code = str(exc)

        if code == "EXTERNAL_ACCESS_PENDING":

            raise HTTPException(
                503,
                code,
            ) from None

        if code == "INVALID_WINDOW":

            raise HTTPException(
                422,
                code,
            ) from None

        raise HTTPException(
            502,
            "ETA_PROVIDER_FAILED",
        ) from None

    except Exception:

        raise HTTPException(
            502,
            "ETA_PROVIDER_FAILED",
        ) from None

    if more:

        raise HTTPException(
            409,
            "ETA_WINDOW_TOO_LARGE: choose a shorter date range.",
        )

    if len(records) > 250:

        raise HTTPException(
            502,
            "ETA_PROVIDER_FAILED",
        )

    imported = 0
    changed = 0

    with scoped(user) as session:

        session.execute(
            text("""
                SELECT pg_advisory_xact_lock(
                    hashtextextended(:key,0)
                )
            """),
            {
                "key": "eta:" + str(user.company_id)
            },
        )

        current = session.execute(
            text("""
                SELECT
                    credential_envelope_ref,
                    connected_at
                FROM external_connections
                WHERE company_id=:company
                  AND id=:connection
                  AND provider='ETA'
                  AND disconnected_at IS NULL
                FOR UPDATE
            """),
            p,
        ).mappings().one_or_none()

        if current is None or any(
            current[k] != connection[k]
            for k in (
                "credential_envelope_ref",
                "connected_at",
            )
        ):

            raise HTTPException(
                409,
                "ETA connection changed during synchronization.",
            )

        for record in records:

            values = {
                **asdict(record),
                "company": user.company_id,
                "observed": observed,
            }

            old = session.execute(
                text("""
                    SELECT
                        id,
                        external_status,
                        status_checked_at
                    FROM external_invoice_records
                    WHERE company_id=:company
                      AND authority='ETA'
                      AND official_uuid=:official_uuid
                    FOR UPDATE
                """),
                values,
            ).mappings().one_or_none()

            if (
                old
                and old["status_checked_at"]
                and old["status_checked_at"] > observed
            ):
                continue

            record_id = session.execute(
                text("""
                    INSERT INTO external_invoice_records(
                        company_id,
                        authority,
                        official_uuid,
                        internal_id,
                        issuer_tax_id,
                        receiver_tax_id,
                        reported_currency,
                        reported_total,
                        record_type,
                        external_status,
                        status_checked_at,
                        source_payload_digest
                    )
                    VALUES (
                        :company,
                        'ETA',
                        :official_uuid,
                        :internal_id,
                        :issuer_tax_id,
                        :receiver_tax_id,
                        :reported_currency,
                        :reported_total,
                        :record_type,
                        :external_status,
                        :observed,
                        :digest
                    )
                    ON CONFLICT(
                        company_id,
                        authority,
                        official_uuid
                    )
                    DO UPDATE SET
                        external_status=EXCLUDED.external_status,
                        status_checked_at=EXCLUDED.status_checked_at,
                        source_payload_digest=EXCLUDED.source_payload_digest,
                        internal_id=EXCLUDED.internal_id,
                        issuer_tax_id=EXCLUDED.issuer_tax_id,
                        receiver_tax_id=EXCLUDED.receiver_tax_id,
                        reported_currency=EXCLUDED.reported_currency,
                        reported_total=EXCLUDED.reported_total,
                        record_type=EXCLUDED.record_type
                    RETURNING id
                """),
                values,
            ).scalar_one()

            if (
                old is None
                or old["external_status"]
                != record.external_status
            ):

                session.execute(
                    text("""
                        INSERT INTO external_invoice_status_events(
                            company_id,
                            external_invoice_record_id,
                            provider_event_key,
                            old_status,
                            new_status,
                            observed_at,
                            source_payload_digest
                        )
                        VALUES (
                            :company,
                            :record,
                            :event,
                            :old,
                            :external_status,
                            :observed,
                            :digest
                        )
                    """),
                    {
                        **values,
                        "record": record_id,
                        "event": str(uuid4()),
                        "old": (
                            old["external_status"]
                            if old
                            else None
                        ),
                    },
                )

                changed += 1

            imported += 1

        audit(
            session,
            user,
            request,
            "eta.sync",
            "external_connection",
            connection_id,
        )

    return {
        "observed_records": imported,
        "status_events": changed,
        "read_only": True,
        "has_more": False,
    }


@router.get("/analytics/forecast")
def ledger_forecast(
    user: CurrentUser,
    response: Response,
    currency: str = Query(
        pattern=r"^[A-Z]{3}$"
    ),
    supplier_id: UUID | None = None,
):

    check_permission(
        user.role,
        "analytics:view",
    )

    private(response)

    p = {
        "company": user.company_id,
        "currency": currency,
        "supplier": supplier_id,
    }

    with scoped(user) as session:

        series = rows(
            session,
            """
            WITH monthly AS (
                SELECT
                    date_trunc(
                        'month',
                        e.posted_at AT TIME ZONE 'UTC'
                    )::date AS month,
                    sum(e.signed_gross) AS gross
                FROM reconciliation_events e
                JOIN po_versions v
                  ON v.company_id=e.company_id
                 AND v.id=e.po_version_id
                JOIN purchase_orders p
                  ON p.company_id=v.company_id
                 AND p.id=v.purchase_order_id
                WHERE e.company_id=:company
                  AND e.currency=:currency
                  AND (
                      CAST(:supplier AS uuid) IS NULL
                      OR p.supplier_id=:supplier
                  )
                  AND e.posted_at >= (
                      date_trunc(
                          'month',
                          now() AT TIME ZONE 'UTC'
                      ) - INTERVAL '24 months'
                  ) AT TIME ZONE 'UTC'
                  AND e.posted_at <
                      date_trunc(
                          'month',
                          now() AT TIME ZONE 'UTC'
                      ) AT TIME ZONE 'UTC'
                GROUP BY 1
            ),
            calendar AS (
                SELECT generate_series(
                    min(month),
                    date_trunc(
                        'month',
                        now() AT TIME ZONE 'UTC'
                    ) - INTERVAL '1 month',
                    INTERVAL '1 month'
                )::date AS month
                FROM monthly
            )
            SELECT
                c.month AS date,
                coalesce(m.gross,0) AS gross
            FROM calendar c
            LEFT JOIN monthly m USING(month)
            ORDER BY c.month
            """,
            p,
        )

    history = [
        {
            **item,
            "currency": currency,
        }
        for item in series
    ]

    result = forecast_rows(
        history,
        currency,
    )

    return payload({
        **result,
        "history": history,
        "currency": currency,
        "source": "POSTED_RECONCILIATION_LEDGER",
        "basis": (
            "UTC posting month; signed gross, "
            "excluding current month; not payment forecast."
        ),
    })