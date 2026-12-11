"""Tenant-scoped, read-only Financial Copilot."""

import json
from app.core.final_contract import request_fields, safe_intent, safe_slots

from collections import deque
from datetime import date
from decimal import Decimal
from threading import Lock
from time import monotonic

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
)

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
)

from sqlalchemy import text

from app.api.live_business import (
    payload,
    private,
    rows,
    scoped,
)

from app.api.order_intelligence import ai_modules
from app.api.workflow import CurrentUser

from app.core.permissions import (
    check_permission,
    get_permissions,
)


router = APIRouter(
    tags=["Financial Copilot"]
)


DOCUMENT_INTENTS = {
    "find_documents",
    "documents_by_status",
    "duplicates",
    "anomalies",
    "price_change",
}

LEDGER_INTENTS = {
    "total_spend",
    "monthly_trend",
    "top_suppliers",
    "supplier_profile",
    "compare_periods",
}

ORDER_INTENTS = {
    "remaining_to_invoice",
    "amendment_history",
}

SUPPORTED = (
    DOCUMENT_INTENTS
    | LEDGER_INTENTS
    | ORDER_INTENTS
)

FINANCIAL_INTENTS = (
    LEDGER_INTENTS
    | ORDER_INTENTS
    | {"anomalies", "price_change"}
)


RATE_LIMIT = 30
RATE_WINDOW = 60
MAX_RESULTS = 50

rate_lock = Lock()
rate_buckets = {}


class CopilotInput(BaseModel):

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    question: str = Field(
        min_length=1,
        max_length=500,
    )


def rate_limit(user):

    key = (
        str(user.company_id),
        str(user.id),
    )

    now = monotonic()

    with rate_lock:

        expired = [
            k for k, bucket in rate_buckets.items()
            if not bucket
            or now - bucket[-1] >= RATE_WINDOW
        ]

        for k in expired:
            del rate_buckets[k]

        bucket = rate_buckets.setdefault(
            key,
            deque(),
        )

        while (
            bucket
            and now - bucket[0] >= RATE_WINDOW
        ):
            bucket.popleft()

        if len(bucket) >= RATE_LIMIT:

            raise HTTPException(
                status_code=429,
                detail="Copilot rate limit exceeded. Try again in one minute.",
                headers={"Retry-After": "60"},
            )

        bucket.append(now)


def ai_packages():

    ai_modules()

    from ai.intelligence.copilot import (
        answers,
        nlu,
    )

    return nlu, answers


def permitted(user, intent):

    permissions = get_permissions(user.role)

    required = (
        "analytics:view"
        if intent in FINANCIAL_INTENTS
        else "documents:view"
    )

    return required in permissions


def own_documents_only(user):

    return "analytics:view" not in get_permissions(
        user.role
    )


def suggestion_list(user, answers):

    return [
        {
            "intent": intent,
            "en": examples["en"],
            "ar": examples["ar"],
        }
        for intent, examples in answers.EXAMPLES.items()
        if intent in SUPPORTED
        and permitted(user, intent)
    ]


@router.get("/copilot/suggestions")
def suggestions(
    user: CurrentUser,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    _, answers = ai_packages()

    return suggestion_list(
        user,
        answers,
    )


def supplier_context(session, user):

    return rows(
        session,
        """
        SELECT
            s.id::text AS id,
            s.display_name AS name

        FROM suppliers s

        WHERE s.company_id=:company

          AND (
              NOT :own_only

              OR EXISTS (
                  SELECT 1

                  FROM invoices i

                  JOIN documents d
                    ON d.company_id=i.company_id
                   AND d.id=i.document_id

                  WHERE i.company_id=s.company_id
                    AND i.supplier_id=s.id
                    AND d.uploaded_by=:actor
                    AND d.archived_at IS NULL
              )

              OR EXISTS (
                  SELECT 1

                  FROM purchase_orders p

                  JOIN documents d
                    ON d.company_id=p.company_id
                   AND d.id=p.document_id

                  WHERE p.company_id=s.company_id
                    AND p.supplier_id=s.id
                    AND d.uploaded_by=:actor
                    AND d.archived_at IS NULL
              )
          )

        ORDER BY s.display_name,s.id

        LIMIT 5000
        """,
        {
            "company": user.company_id,
            "actor": user.id,
            "own_only": own_documents_only(user),
        },
    )


def build_params(user, slots):

    period = slots.get("period") or {}

    supplier = slots.get("supplier") or {}

    raw_status = slots.get("status")

    status = {
        "PENDING_APPROVAL": "REVIEWED",
        "NEEDS_REVIEW": "PENDING_REVIEW",
    }.get(
        raw_status,
        raw_status,
    )

    return {
        "company": user.company_id,
        "actor": user.id,
        "own_only": own_documents_only(user),

        "start": (
            date.fromisoformat(period["start"])
            if period.get("start")
            else None
        ),

        "end": (
            date.fromisoformat(period["end"])
            if period.get("end")
            else None
        ),

        "currency": slots.get("currency"),

        "supplier_id": supplier.get("id"),

        "number": slots.get("document_number"),

        "amount_min": slots.get("amount_min"),

        "amount_max": slots.get("amount_max"),

        "status": status,

        "risk": slots.get("risk_level", "HIGH"),

        "top_n": max(
            1,
            min(
                20,
                int(slots.get("top_n", 5)),
            ),
        ),

        "limit": MAX_RESULTS,
    }


DOCUMENT_SQL = """
WITH records AS (

    SELECT

        d.id AS document_id,
        d.original_filename AS name,
        d.doc_type,
        d.status,
        d.risk_score,
        d.risk_level,
        d.uploaded_by,

        coalesce(
            i.invoice_number,
            p.po_number
        ) AS number,

        coalesce(
            i.supplier_name,
            p.supplier_name
        ) AS supplier,

        coalesce(
            i.supplier_id,
            p.supplier_id
        ) AS supplier_id,

        coalesce(
            i.invoice_date,
            p.order_date
        ) AS document_date,

        coalesce(
            i.currency,
            p.currency
        ) AS currency,

        coalesce(
            i.total_amount,
            p.total_amount
        ) AS amount

    FROM documents d

    LEFT JOIN invoices i
      ON i.company_id=d.company_id
     AND i.document_id=d.id

    LEFT JOIN purchase_orders p
      ON p.company_id=d.company_id
     AND p.document_id=d.id

    WHERE d.company_id=:company
      AND d.archived_at IS NULL

      AND (
          NOT :own_only
          OR d.uploaded_by=:actor
      )
)

SELECT

    r.document_id,
    r.name,
    r.doc_type,
    r.number,
    r.supplier,
    r.document_date,
    r.status,
    r.currency,
    r.amount,
    r.risk_score,
    r.risk_level,

    count(*) OVER() AS result_count

FROM records r

WHERE

    (
        CAST(:start AS date) IS NULL
        OR r.document_date >= :start
    )

    AND (
        CAST(:end AS date) IS NULL
        OR r.document_date <= :end
    )

    AND (
        CAST(:currency AS text) IS NULL
        OR r.currency=:currency
    )

    AND (
        CAST(:supplier_id AS uuid) IS NULL
        OR r.supplier_id=CAST(:supplier_id AS uuid)
    )

    AND (
        CAST(:number AS text) IS NULL
        OR upper(r.number)=upper(:number)
    )

    AND (
        CAST(:amount_min AS numeric) IS NULL
        OR r.amount>=:amount_min
    )

    AND (
        CAST(:amount_max AS numeric) IS NULL
        OR r.amount<=:amount_max
    )

    AND (
        CAST(:status AS text) IS NULL
        OR r.status=:status
    )

    AND (

        :mode IN (
            'find_documents',
            'documents_by_status'
        )

        OR (

            :mode='duplicates'

            AND EXISTS (

                SELECT 1

                FROM duplicate_flags f

                WHERE f.company_id=:company

                  AND (
                      f.document_id=r.document_id

                      OR
                      f.matched_document_id=r.document_id
                  )

                  AND f.resolution IN (
                      'UNRESOLVED',
                      'CONFIRMED'
                  )
            )
        )

        OR (

            :mode='anomalies'

            AND r.doc_type='INVOICE'

            AND r.risk_level=:risk

            AND EXISTS (

                SELECT 1

                FROM anomaly_flags a

                WHERE a.company_id=:company
                  AND a.document_id=r.document_id
                  AND a.status='OPEN'
            )
        )

        OR (

            :mode='price_change'

            AND r.doc_type='INVOICE'

            AND EXISTS (

                SELECT 1

                FROM anomaly_flags a

                WHERE a.company_id=:company
                  AND a.document_id=r.document_id
                  AND a.code='A2'
                  AND a.status='OPEN'
            )
        )
    )

ORDER BY

    r.document_date DESC NULLS LAST,
    r.document_id

LIMIT :limit
"""


LEDGER_BASE = """
WITH posted AS (

    SELECT

        e.currency,

        e.signed_gross AS gross,

        (
            e.posted_at AT TIME ZONE 'UTC'
        )::date AS posting_date,

        p.supplier_id,

        coalesce(
            s.display_name,
            p.supplier_name,
            'Unknown supplier'
        ) AS supplier

    FROM reconciliation_events e

    JOIN po_versions v
      ON v.company_id=e.company_id
     AND v.id=e.po_version_id

    JOIN purchase_orders p
      ON p.company_id=v.company_id
     AND p.id=v.purchase_order_id

    LEFT JOIN suppliers s
      ON s.company_id=p.company_id
     AND s.id=p.supplier_id

    WHERE e.company_id=:company

      AND (
          CAST(:currency AS text) IS NULL
          OR e.currency=:currency
      )

      AND (
          CAST(:supplier_id AS uuid) IS NULL
          OR p.supplier_id=CAST(:supplier_id AS uuid)
      )

      AND (
          CAST(:start AS date) IS NULL

          OR (
              e.posted_at AT TIME ZONE 'UTC'
          )::date >= :start
      )

      AND (
          CAST(:end AS date) IS NULL

          OR (
              e.posted_at AT TIME ZONE 'UTC'
          )::date <= :end
      )
)
"""


TOTAL_SQL = LEDGER_BASE + """
SELECT

    currency,

    sum(gross) AS gross,

    count(*) AS posting_count

FROM posted

GROUP BY currency

ORDER BY currency

LIMIT 101
"""


MONTHLY_SQL = LEDGER_BASE + """
SELECT

    currency,

    date_trunc(
        'month',
        posting_date
    )::date AS month,

    sum(gross) AS gross,

    count(*) AS posting_count

FROM posted

GROUP BY currency,month

ORDER BY currency,month

LIMIT 101
"""


SUPPLIER_SQL = LEDGER_BASE + """
SELECT

    supplier_id,
    supplier,
    currency,

    sum(gross) AS gross,

    count(*) AS posting_count,

    avg(gross) AS average_per_posting,

    max(posting_date) AS last_posting

FROM posted

GROUP BY

    supplier_id,
    supplier,
    currency

ORDER BY currency,gross DESC,supplier,supplier_id

LIMIT 101
"""


TOP_SQL = LEDGER_BASE + """
, totals AS (

    SELECT

        supplier_id,
        supplier,
        currency,

        sum(gross) AS gross,

        count(*) AS posting_count

    FROM posted

    GROUP BY supplier_id,supplier,currency
),

ranked AS (

    SELECT

        totals.*,

        row_number() OVER (

            PARTITION BY currency

            ORDER BY gross DESC,supplier,supplier_id

        ) AS rank

    FROM totals
)

SELECT *

FROM ranked

WHERE rank<=:top_n

ORDER BY currency,rank

LIMIT 101
"""


ORDER_SQL = """
SELECT

    w.purchase_order_id,

    p.document_id,

    w.po_number,

    p.supplier_name AS supplier,

    w.currency,

    w.ordered_gross,

    w.invoiced_gross,

    w.remaining_gross,

    w.invoicing_progress

FROM v_order_workspace w

JOIN purchase_orders p
  ON p.company_id=w.company_id
 AND p.id=w.purchase_order_id

WHERE w.company_id=:company

  AND upper(w.po_number)=upper(:number)

  AND (
      CAST(:currency AS text) IS NULL
      OR w.currency=:currency
  )

  AND (
      CAST(:supplier_id AS uuid) IS NULL
      OR p.supplier_id=CAST(:supplier_id AS uuid)
  )

ORDER BY w.purchase_order_id

LIMIT 101
"""


VERSION_SQL = """
SELECT

    p.document_id,

    p.po_number,

    v.id AS version_id,

    v.version_no,

    v.status,

    v.currency,

    v.effective_at,

    v.created_at

FROM po_versions v

JOIN purchase_orders p
  ON p.company_id=v.company_id
 AND p.id=v.purchase_order_id

WHERE v.company_id=:company

  AND upper(p.po_number)=upper(:number)

  AND (
      CAST(:currency AS text) IS NULL
      OR v.currency=:currency
  )

  AND (
      CAST(:supplier_id AS uuid) IS NULL
      OR p.supplier_id=CAST(:supplier_id AS uuid)
  )

ORDER BY p.id,v.version_no DESC

LIMIT 101
"""


def audit_query(
    session,
    user,
    request,
    intent,
    slots,
    outcome="SUCCESS",
):

    session.execute(
        text("""
            INSERT INTO audit_logs (

                company_id,
                actor_user_id,
                actor_role,
                action,
                entity_type,
                entity_id,
                outcome,
                request_id,
                ip_address,
                user_agent,
                details
            )

            VALUES (

                :company,
                :actor,
                :role,
                'copilot.query',
                'copilot',
                NULL,
                :outcome,
                :request_id,
                CAST(:ip AS inet),
                :agent,
                CAST(:details AS jsonb)
            )
        """),
        {
            "company": user.company_id,
            "actor": user.id,
            "role": user.role.value,
            "outcome": outcome,

            "request_id": getattr(
                request.state,
                "request_id",
                None,
            ),

            **request_fields(request),
            "details": json.dumps(
                {
                    "intent": safe_intent(intent),
                    "slots": safe_slots(slots),
                },
                ensure_ascii=False,
                default=str,
            ),
        },
    )


def valid_filters(intent, slots):

    keys = set(slots)

    if intent in LEDGER_INTENTS:

        allowed = {
            "period",
            "currency",
            "supplier",
        }

        if intent == "top_suppliers":
            allowed.add("top_n")

        if not keys <= allowed:
            return False

        if (
            intent == "supplier_profile"
            and not slots.get("supplier")
        ):
            return False

        if (
            intent == "compare_periods"
            and not (
                slots.get("period") or {}
            ).get("compare_to")
        ):
            return False

    elif intent in ORDER_INTENTS:

        if not keys <= {
            "document_number",
            "currency",
            "supplier",
        }:
            return False

        if not slots.get("document_number"):
            return False

    elif intent in DOCUMENT_INTENTS:

        allowed = {
            "period",
            "currency",
            "supplier",
            "document_number",
            "amount_min",
            "amount_max",
            "status",
        }

        if intent == "anomalies":
            allowed.add("risk_level")

        if not keys <= allowed:
            return False

        if intent == "documents_by_status":

            if slots.get("status") not in {
                "APPROVED",
                "REJECTED",
                "PENDING_APPROVAL",
                "NEEDS_REVIEW",
            }:
                return False

    if (
        intent != "compare_periods"
        and (
            slots.get("period") or {}
        ).get("compare_to")
    ):
        return False

    return True


def document_citations(result):

    seen = set()

    citations = []

    for row in result:

        identifier = row.get("document_id")

        if identifier is None:
            continue

        identifier = str(identifier)

        if identifier in seen:
            continue

        seen.add(identifier)

        citations.append({
            "document_id": identifier,
            "label": (
                row.get("number")
                or row.get("po_number")
                or row.get("name")
                or "Source document"
            ),
        })

    return citations


def execute(
    session,
    intent,
    slots,
    params,
):

    if intent in DOCUMENT_INTENTS:

        result = rows(
            session,
            DOCUMENT_SQL,
            {
                **params,
                "mode": intent,
            },
        )

        total = (
            result[0]["result_count"]
            if result
            else 0
        )

        for row in result:

            row.pop(
                "result_count",
                None,
            )

        explanation = (
            "Active company documents. "
            "Date filters use invoice or PO dates. "
            "Amount bounds are inclusive. "
            "Employees see their own uploaded records. "
            "Risk queries use persisted open flags."
        )

        return (
            result,
            total,
            "POSTGRESQL_DOCUMENTS",
            explanation,
        )

    if intent in ORDER_INTENTS:

        sql = (
            ORDER_SQL
            if intent == "remaining_to_invoice"
            else VERSION_SQL
        )

        result = rows(
            session,
            sql,
            params,
        )

        explanation = (
            "Effective PO version balances."
            if intent == "remaining_to_invoice"
            else "Persisted purchase order version history."
        )

        source = "POSTGRESQL_PO_VERSIONS"

    elif intent == "compare_periods":

        first = slots["period"]
        second = first["compare_to"]

        result = []

        for period in (first, second):

            selected = rows(
                session,
                TOTAL_SQL,
                {
                    **params,

                    "start": date.fromisoformat(
                        period["start"]
                    ),

                    "end": date.fromisoformat(
                        period["end"]
                    ),
                },
            )

            if len(selected) > 100:

                raise HTTPException(
                    422,
                    "Select a specific currency.",
                )

            result.extend(
                {
                    **row,
                    "period": period["label"],
                }
                for row in selected
            )

        source = "POSTED_RECONCILIATION_LEDGER"

        explanation = (
            "Comparison of net signed gross postings "
            "by UTC posting date and currency. "
            "Not cash payments."
        )

    else:

        sql = {
            "total_spend": TOTAL_SQL,
            "monthly_trend": MONTHLY_SQL,
            "top_suppliers": TOP_SQL,
            "supplier_profile": SUPPLIER_SQL,
        }[intent]

        result = rows(
            session,
            sql,
            params,
        )

        source = "POSTED_RECONCILIATION_LEDGER"

        explanation = (
            "Net signed gross reconciliation postings. "
            "Currencies are never combined. "
            "Dates are UTC posting dates. "
            "Posting counts are not invoice counts. "
            "These amounts do not establish payment."
        )

    if len(result) > 100:

        raise HTTPException(
            422,
            "Too many results. Narrow the period or currency.",
        )

    return (
        result,
        len(result),
        source,
        explanation,
    )


def build_chart(intent, result):

    if intent not in {
        "monthly_trend",
        "top_suppliers",
        "compare_periods",
    }:

        return None

    currencies = {
        row["currency"]
        for row in result
        if row.get("currency")
    }

    if len(currencies) != 1:
        return None

    field = {
        "monthly_trend": "month",
        "top_suppliers": "supplier",
        "compare_periods": "period",
    }[intent]

    return {
        "type": (
            "line"
            if intent == "monthly_trend"
            else "bar"
        ),

        "currency": next(iter(currencies)),

        "x": [
            str(row[field])
            for row in result
        ],

        "y": [
            str(row["gross"])
            for row in result
        ],
    }


def render_answer(
    answers,
    query,
    result,
    total,
):

    ar = query.language == "ar"

    if not result:

        return (
            "لا توجد بيانات مطابقة للفلاتر المطلوبة."
            if ar
            else "No matching records were found."
        )

    if query.intent == "total_spend":

        values = []

        for row in result:

            gross = Decimal(
                str(row["gross"])
            )

            values.append(
                f"{gross:,.2f} {row['currency']}"
            )

        joined = (
            "، " if ar else "; "
        ).join(values)

        return (
            f"صافي القيود المالية المسجلة: {joined}."
            if ar
            else f"Net posted ledger amounts: {joined}."
        )

    if query.intent == "remaining_to_invoice":

        values = []

        for row in result:

            values.append(
                f"{row['po_number']}: "
                f"{row['remaining_gross']} "
                f"{row['currency']}"
            )

        return (
            "المتبقي للفوترة: "
            if ar
            else "Remaining to invoice: "
        ) + "; ".join(values)

    if query.intent == "documents_by_status":

        rendered = answers.render(
            query.intent,
            query.language,
            {
                "count": total,

                "status": query.slots.get(
                    "status",
                    "",
                ),

                "period": query.slots.get(
                    "period"
                ),
            },
        )

        return rendered["text"]

    if total > len(result):

        return (
            f"تم العثور على {total} نتيجة. "
            f"يتم عرض أول {len(result)} نتيجة."
            if ar
            else (
                f"Found {total} matching records. "
                f"Showing the first {len(result)}."
            )
        )

    return (
        f"تم العثور على {total} نتيجة مطابقة."
        if ar
        else f"Found {total} matching results."
    )


@router.post("/copilot/query")
def query_copilot(
    body: CopilotInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    rate_limit(user)

    nlu, answers = ai_packages()

    with scoped(user) as session:

        session.execute(
            text(
                "SET LOCAL statement_timeout = '5000ms'"
            )
        )

        suppliers = supplier_context(
            session,
            user,
        )

        query = nlu.parse(
            body.question,
            {
                "suppliers": suppliers,
            },
        )

        available = suggestion_list(
            user,
            answers,
        )

        base = {
            "language": query.language,
            "intent": query.intent,
            "intent_confidence": query.intent_confidence,
            "slots": query.slots,
            "suggestions": available,
            "data": [],
            "citations": [],
            "chart_spec": None,
        }

        if (
            query.intent == "UNSUPPORTED"
            or query.intent_confidence < 0.6
        ):

            examples = [
                row[query.language]
                for row in available[:3]
            ]

            rendered = answers.render(
                "UNSUPPORTED",
                query.language,
                {
                    "suggestions": examples,
                    "reason": query.reason,
                },
            )

            audit_query(
                session,
                user,
                request,
                "UNSUPPORTED",
                query.slots,
            )

            return payload({
                **base,

                "intent": "UNSUPPORTED",

                "source": "NONE",

                "answer_text": rendered["text"],

                "explanation": (
                    "No financial data query was executed."
                ),

                "total": 0,
            })

        if not permitted(
            user,
            query.intent,
        ):

            raise HTTPException(
                403,
                "You do not have permission for this question.",
            )

        if (
            query.intent not in SUPPORTED
            or not valid_filters(
                query.intent,
                query.slots,
            )
        ):

            audit_query(
                session,
                user,
                request,
                query.intent,
                query.slots,
            )

            return payload({
                **base,

                "source": "UNAVAILABLE",

                "answer_text": (
                    "هذا الاستعلام أو هذه الفلاتر غير متاحة حالياً. "
                    "جرّب أحد الأسئلة المقترحة."
                    if query.language == "ar"
                    else (
                        "This query or filter combination is "
                        "not available yet. Try a suggested question."
                    )
                ),

                "explanation": (
                    "No unverified balance or synthetic data "
                    "was returned."
                ),

                "total": 0,
            })

        params = build_params(
            user,
            query.slots,
        )

        result, total, source, explanation = execute(
            session,
            query.intent,
            query.slots,
            params,
        )

        answer = render_answer(
            answers,
            query,
            result,
            total,
        )

        audit_query(
            session,
            user,
            request,
            query.intent,
            query.slots,
        )

        return payload({
            **base,

            "source": source,

            "data": result,

            "total": total,

            "answer_text": answer,

            "explanation": explanation,

            "chart_spec": build_chart(
                query.intent,
                result,
            ),

            "citations": document_citations(
                result
            ),
        })