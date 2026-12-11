
"""Persistent financial notifications from canonical records.

This worker observes committed business state only.
It never approves, allocates, pays or changes an order.
"""

import argparse
import logging
import signal

from threading import Event
from uuid import UUID
from app.core.release_support import (
    list_worker_companies,
    worker_companies_for_cycle,
)

from sqlalchemy import text

from app.core.config import get_settings
from app.api.final_business import reconcile_alerts

from app.core.permissions import get_permissions

from app.db.session import get_session_factory

from app.repositories.processing_jobs_repository import tenant

from app.repositories.postgres_workspace_repository import (
    lock_company,
)


logger = logging.getLogger(
    "docflow.financial_notifications"
)


EVENT_MESSAGES = {

    "PO_CREATED": (
        "New purchase order",
        "A new effective purchase order is available.",
    ),

    "PO_CHANGED": (
        "Purchase order changed",
        "A new purchase order version requires attention.",
    ),

    "PO_CANCELLED": (
        "Purchase order cancelled",
        "Review the cancelled purchase order and its impact.",
    ),

    "ETA_INVOICE_IMPORTED": (
        "New ETA financial document",
        "An external ETA record is available for review.",
    ),

    "MATCH_PENDING": (
        "Pending financial matching",
        "An approved invoice requires additional matching review.",
    ),

    "ORDER_NOT_INVOICED": (
        "Purchase order not invoiced",
        "No invoice allocation is currently posted.",
    ),

    "ORDER_PARTIALLY_INVOICED": (
        "Purchase order partially invoiced",
        "A remaining purchase order balance is available.",
    ),

    "ORDER_FULLY_INVOICED": (
        "Purchase order fully invoiced",
        "Posted allocations cover the purchase order value.",
    ),

    "ORDER_OVER_INVOICED": (
        "Over-invoicing detected",
        "Posted invoice allocations exceed the order value.",
    ),

    "INVOICE_PARTIALLY_PAID": (
        "Invoice partially paid",
        "Verified payments cover only part of the invoice.",
    ),

    "MISSING_DOCUMENTS": (
        "Required documents missing",
        "A missing-document exception requires review.",
    ),

    "OVERDUE_INVOICE": (
        "Overdue invoice",
        "An overdue-invoice exception requires review.",
    ),

    "ORDER_EXCEPTION": (
        "Financial exception",
        "An open financial exception requires review.",
    ),
}


CANDIDATES_SQL = """
WITH candidates AS (

    SELECT

        CASE

            WHEN pv.status='CANCELLED'

                THEN 'PO_CANCELLED'

            WHEN pv.version_no=1

                THEN 'PO_CREATED'

            ELSE 'PO_CHANGED'

        END AS event_code,

        'purchase_order' AS subject_type,

        pv.purchase_order_id AS subject_id,

        pv.id::text AS event_key

    FROM po_versions pv

    WHERE pv.company_id=:company

      AND (
          pv.is_effective
          OR pv.status='CANCELLED'
      )

    UNION ALL

    SELECT

        'ETA_INVOICE_IMPORTED',

        'external_invoice',

        e.id,

        e.id::text

    FROM external_invoice_records e

    WHERE e.company_id=:company

      AND e.authority='ETA'

    UNION ALL

    SELECT

        CASE

            WHEN w.remaining_gross<0

                THEN 'ORDER_OVER_INVOICED'

            WHEN w.invoiced_gross=0

                THEN 'ORDER_NOT_INVOICED'

            WHEN w.remaining_gross=0

                THEN 'ORDER_FULLY_INVOICED'

            ELSE 'ORDER_PARTIALLY_INVOICED'

        END,

        'purchase_order',

        w.purchase_order_id,

        w.po_version_id::text

    FROM v_order_workspace w

    WHERE w.company_id=:company

      AND w.ordered_gross>0

    UNION ALL

    SELECT

        'MATCH_PENDING',

        'document',

        i.document_id,

        i.id::text

    FROM v_invoice_outstanding v

    JOIN invoices i

      ON i.company_id=v.company_id

     AND i.id=v.invoice_id

    JOIN documents d

      ON d.company_id=i.company_id

     AND d.id=i.document_id

    WHERE v.company_id=:company

      AND d.status='APPROVED'

      AND d.archived_at IS NULL

      AND v.allocated_gross<
          v.invoice_gross-v.credited_gross

    UNION ALL

    SELECT

        'INVOICE_PARTIALLY_PAID',

        'document',

        i.document_id,

        i.id::text

    FROM v_invoice_outstanding v

    JOIN invoices i

      ON i.company_id=v.company_id

     AND i.id=v.invoice_id

    JOIN documents d

      ON d.company_id=i.company_id

     AND d.id=i.document_id

    WHERE v.company_id=:company

      AND d.status='APPROVED'

      AND d.archived_at IS NULL

      AND v.paid_gross>0

      AND v.outstanding_gross>0

    UNION ALL

    SELECT

        CASE

            WHEN x.code IN (
                'MISSING_DOCUMENTS',
                'OVERDUE_INVOICE'
            )

                THEN x.code

            ELSE 'ORDER_EXCEPTION'

        END,

        'exception',

        x.id,

        x.id::text

    FROM exception_cases x

    WHERE x.company_id=:company

      AND x.status='OPEN'

)

SELECT DISTINCT

    event_code,

    subject_type,

    subject_id,

    event_key

FROM candidates c

WHERE NOT EXISTS (

    SELECT 1

    FROM business_notification_events b

    WHERE b.company_id=:company

      AND b.event_code=c.event_code

      AND b.idempotency_key=c.event_key

)

ORDER BY event_code,subject_id,event_key

LIMIT :limit
"""


class FinancialNotificationWorker:

    def __init__(
        self,
        factory=None,
    ):

        self.factory = (
            factory
            or get_session_factory()
        )

    def recipients(
        self,
        session,
        company,
    ):

        users = session.execute(
            text("""
                SELECT id,role

                FROM users

                WHERE company_id=:company

                  AND is_active
            """),
            {
                "company": company,
            },
        ).mappings().all()

        return [
            user["id"]

            for user in users

            if "analytics:view" in get_permissions(
                user["role"]
            )
        ]

    def publish(
        self,
        session,
        company,
        event,
        recipients,
    ):

        code = event["event_code"]

        if code not in EVENT_MESSAGES:

            return False

        title, body = EVENT_MESSAGES[code]

        params = {
            "company": company,
            "code": code,
            "subject_type": event["subject_type"],
            "subject": event["subject_id"],
            "key": event["event_key"],
            "title": title,
            "body": body,
        }

        inserted = session.execute(
            text("""
                INSERT INTO business_notification_events(
                    company_id,
                    event_code,
                    subject_type,
                    subject_id,
                    idempotency_key
                )

                VALUES (
                    :company,
                    :code,
                    :subject_type,
                    :subject,
                    :key
                )

                ON CONFLICT(
                    company_id,
                    event_code,
                    idempotency_key
                )

                DO NOTHING

                RETURNING id
            """),
            params,
        ).scalar_one_or_none()

        if inserted is None:

            return False

        for recipient in recipients:

            session.execute(
                text("""
                    INSERT INTO notifications(
                        company_id,
                        user_id,
                        event_code,
                        title,
                        body,
                        entity_type,
                        entity_id
                    )

                    SELECT

                        :company,
                        :recipient,
                        :code,
                        :title,
                        :body,
                        :subject_type,
                        :subject

                    WHERE COALESCE(

                        (
                            SELECT in_app_enabled

                            FROM user_notification_preferences

                            WHERE company_id=:company

                              AND user_id=:recipient

                              AND event_code=:code
                        ),

                        TRUE

                    )
                """),
                {
                    **params,
                    "recipient": recipient,
                },
            )

        return True

    def run_once(
        self,
        company,
        limit=200,
    ):

        if not 1 <= limit <= 500:

            raise ValueError(
                "Invalid event batch limit."
            )

        with self.factory.begin() as session:

            session.execute(
                text("SET LOCAL ROLE docflow_app")
            )

            tenant(
                session,
                company,
            )

            lock_company(
                session,
                company,
            )

            reconcile_alerts(session, company)

            recipients = self.recipients(
                session,
                company,
            )

            if not recipients:

                return 0

            events = session.execute(
                text(CANDIDATES_SQL),
                {
                    "company": company,
                    "limit": limit,
                },
            ).mappings().all()

            published = 0

            for event in events:

                if self.publish(
                    session,
                    company,
                    event,
                    recipients,
                ):

                    published += 1

            return published


def main():

    parser = argparse.ArgumentParser(
        description=__doc__,
    )

    parser.add_argument(
        "--company",
        action="append",
        type=UUID,
        required=False,
    )

    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=300,
    )

    args = parser.parse_args()

    if args.interval_seconds < 30:

        parser.error(
            "Minimum interval is 30 seconds."
        )

    if get_settings().AUTH_STORAGE != "postgres":

        parser.error(
            "Financial notifications require PostgreSQL."
        )

    logging.basicConfig(
        level=logging.INFO,
    )

    worker = FinancialNotificationWorker()

    stop = Event()

    def shutdown(signum, frame):

        stop.set()

    signal.signal(
        signal.SIGINT,
        shutdown,
    )

    if hasattr(signal, "SIGTERM"):

        signal.signal(
            signal.SIGTERM,
            shutdown,
        )

    companies = list(
        dict.fromkeys(args.company or [])
    )

    try:
        list_worker_companies(companies)

    except Exception:

        parser.error(
            "Automatic discovery requires the approved "
            "database worker interface. "
            "Use an explicit --company until configured."
        )

    logger.info(
        "Financial notification worker started."
    )

    while not stop.is_set():

        for company in worker_companies_for_cycle(companies):

            if stop.is_set():

                break

            try:

                worker.run_once(
                    company
                )

            except Exception as exc:

                logger.warning(
                    "Financial notification cycle failed: %s",
                    type(exc).__name__,
                )

        stop.wait(
            args.interval_seconds
        )

    logger.info(
        "Financial notification worker stopped."
    )


if __name__ == "__main__":

    main()
