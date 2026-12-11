from fastapi import HTTPException

from app.api.live_business import rows


EXTRA_INTENTS = {
    "my_tasks",
    "unmatched_invoices",
    "unlinked_invoices",
    "payment_outstanding",
    "order_status",
}

EXTRA_FINANCIAL_INTENTS = EXTRA_INTENTS - {"my_tasks"}


def valid_extra_filters(intent, slots):
    if intent == "my_tasks":
        return not slots

    if intent == "order_status":
        return (
            bool(slots.get("document_number"))
            and set(slots) <= {
                "document_number", "currency", "supplier"
            }
        )

    return (
        set(slots) <= {
            "period", "currency", "supplier", "document_number"
        }
        and not (slots.get("period") or {}).get("compare_to")
    )


INVOICE_FILTERS = """
    FROM invoices i
    JOIN documents d
      ON d.company_id=i.company_id AND d.id=i.document_id
    WHERE i.company_id=:company
      AND d.archived_at IS NULL
      AND (NOT :own_only OR d.uploaded_by=:actor)
      AND (
          CAST(:currency AS text) IS NULL
          OR i.currency=:currency
      )
      AND (
          CAST(:supplier_id AS uuid) IS NULL
          OR i.supplier_id=CAST(:supplier_id AS uuid)
      )
      AND (
          CAST(:number AS text) IS NULL
          OR upper(i.invoice_number)=upper(:number)
      )
      AND (
          CAST(:start AS date) IS NULL
          OR i.invoice_date>=:start
      )
      AND (
          CAST(:end AS date) IS NULL
          OR i.invoice_date<=:end
      )
"""


def limited_results(session, sql, params):
    result = rows(session, sql, params)

    total = result[0]["result_count"] if result else 0

    for row in result:
        row.pop("result_count", None)

    return result, total


def execute_extra(session, intent, slots, params):
    if not valid_extra_filters(intent, slots):
        raise HTTPException(422, "Unsupported filter combination.")

    if intent == "my_tasks":
        result, total = limited_results(
            session,
            """
            SELECT id AS document_id,
                   original_filename AS name,
                   status,
                   updated_at,
                   count(*) OVER() AS result_count
            FROM documents
            WHERE company_id=:company
              AND uploaded_by=:actor
              AND archived_at IS NULL
              AND status IN ('PENDING_REVIEW','REJECTED')
            ORDER BY updated_at DESC,id
            LIMIT :limit
            """,
            params,
        )

        return (
            result, total, "POSTGRESQL_DOCUMENTS",
            "Your uploaded documents requiring review or correction. "
            "Eligible approval tasks are available in the approval queue.",
        )

    if intent in {"unmatched_invoices", "unlinked_invoices"}:
        sql = """
            SELECT i.document_id,
                   i.invoice_number AS number,
                   i.supplier_name AS supplier,
                   i.currency,
                   i.total_amount,
                   d.status,
                   count(*) OVER() AS result_count
        """ + INVOICE_FILTERS

        if intent == "unmatched_invoices":
            sql += """
                AND NOT EXISTS (
                    SELECT 1 FROM po_matches m
                    WHERE m.company_id=i.company_id
                      AND m.invoice_id=i.id
                )
            """

            explanation = "Invoices without a saved PO comparison."

        else:
            sql += """
                AND NOT EXISTS (
                    SELECT 1
                    FROM invoice_items il
                    JOIN invoice_po_line_allocations a
                      ON a.company_id=il.company_id
                     AND a.invoice_item_id=il.id
                    JOIN reconciliation_events e
                      ON e.company_id=a.company_id
                     AND e.allocation_id=a.id
                    JOIN po_versions v
                      ON v.company_id=e.company_id
                     AND v.id=e.po_version_id
                    WHERE il.company_id=i.company_id
                      AND il.invoice_id=i.id
                      AND v.is_effective
                    GROUP BY a.id
                    HAVING sum(e.signed_quantity)>0
                        OR sum(e.signed_gross)>0
                )
            """

            explanation = (
                "Invoices without an active net financial allocation. "
                "A saved AI comparison alone is not a financial posting."
            )

        sql += """
            ORDER BY i.invoice_date DESC NULLS LAST,i.id
            LIMIT :limit
        """

        result, total = limited_results(session, sql, params)

        return (
            result, total,
            "POSTGRESQL_MATCHING_AND_LEDGER",
            explanation,
        )

    if intent == "payment_outstanding":
        sql = """
            WITH selected AS (
                SELECT i.id AS invoice_id,
                       i.document_id,
                       i.invoice_number AS number,
                       i.supplier_name AS supplier,
                       i.currency
        """ + INVOICE_FILTERS + """
                  AND d.status='APPROVED'
            ),
            outstanding AS (
                SELECT s.*,
                       v.invoice_gross,
                       v.credited_gross,
                       v.paid_gross,
                       v.outstanding_gross
                FROM selected s
                JOIN v_invoice_outstanding v
                  ON v.company_id=:company
                 AND v.invoice_id=s.invoice_id
                WHERE v.outstanding_gross>0
            )
            SELECT *,
                   sum(outstanding_gross) OVER(
                       PARTITION BY currency
                   ) AS currency_total,
                   count(*) OVER() AS result_count
            FROM outstanding
            ORDER BY currency,outstanding_gross DESC,invoice_id
            LIMIT :limit
        """

        result, total = limited_results(session, sql, params)

        return (
            result, total,
            "POSTGRESQL_INVOICE_BALANCE",
            "Approved invoice gross minus posted credits and verified "
            "payments. Currency totals are separate. "
            "This is outstanding payables, not an overdue calculation.",
        )

    if intent == "order_status":
        result = rows(
            session,
            """
            SELECT p.document_id,
                   p.id AS purchase_order_id,
                   p.po_number,
                   p.currency,
                   d.status AS approval_status,
                   v.version_no,
                   v.status AS version_status,
                   b.ordered_gross,
                   b.invoiced_gross,
                   b.remaining_gross,
                   CASE
                       WHEN b.po_version_id IS NULL
                           THEN 'NOT_EVALUATED'
                       WHEN b.invoiced_gross<0
                           THEN 'REVIEW_REQUIRED'
                       WHEN b.remaining_gross<0
                           THEN 'OVER_INVOICED'
                       WHEN b.invoiced_gross=0
                           THEN 'NOT_INVOICED'
                       WHEN b.remaining_gross=0
                           THEN 'FULLY_INVOICED'
                       ELSE 'PARTIALLY_INVOICED'
                   END AS invoicing_status
            FROM purchase_orders p
            JOIN documents d
              ON d.company_id=p.company_id
             AND d.id=p.document_id
            LEFT JOIN LATERAL (
                SELECT id,version_no,status,is_effective
                FROM po_versions
                WHERE company_id=p.company_id
                  AND purchase_order_id=p.id
                ORDER BY is_effective DESC,version_no DESC
                LIMIT 1
            ) v ON TRUE
            LEFT JOIN v_po_balance b
              ON b.company_id=p.company_id
             AND b.po_version_id=v.id
            WHERE p.company_id=:company
              AND d.archived_at IS NULL
              AND upper(p.po_number)=upper(:number)
              AND (
                  CAST(:currency AS text) IS NULL
                  OR p.currency=:currency
              )
              AND (
                  CAST(:supplier_id AS uuid) IS NULL
                  OR p.supplier_id=CAST(:supplier_id AS uuid)
              )
            ORDER BY p.id
            LIMIT 101
            """,
            params,
        )

        if len(result) > 100:
            raise HTTPException(422, "Narrow your search.")

        return (
            result, len(result),
            "POSTGRESQL_PO_VERSIONS",
            "Order approval, version and invoicing status. "
            "Payment and delivery are independent lifecycle states.",
        )

    raise HTTPException(422, "Unsupported intent.")