
"""Release Copilot with whitelisted, tenant-scoped query execution."""

from time import perf_counter

from fastapi import (
    APIRouter,
    HTTPException,
    Request,
    Response,
)

from sqlalchemy import text

from app.api import live_copilot as core

from app.api.live_business import (
    payload,
    private,
    rows,
    scoped,
)

from app.api.live_copilot_extensions import (
    EXTRA_INTENTS,
    execute_extra,
    valid_extra_filters,
)

from app.api.workflow import CurrentUser

from app.core.observability import metrics

from app.core.permissions import (
    check_permission,
    get_permissions,
)

from app.services.business_reporting import forecast_rows


router = APIRouter(
    tags=["Financial Copilot"]
)


ADDITIONAL_INTENTS = {
    "forecast",
    "missing_documents",
    "overdue_invoices",
}


SUPPORTED = (
    core.SUPPORTED
    | EXTRA_INTENTS
    | ADDITIONAL_INTENTS
)


FINANCIAL_INTENTS = (
    core.FINANCIAL_INTENTS
    | {
        "forecast",
        "order_status",
        "unlinked_invoices",
        "payment_outstanding",
        "overdue_invoices",
        "missing_documents",
    }
)


def permitted(user, intent):

    required = (
        "analytics:view"
        if intent in FINANCIAL_INTENTS
        else "documents:view"
    )

    return required in get_permissions(user.role)


def available_suggestions(user, answers):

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


def valid_filters(intent, slots):

    if intent in EXTRA_INTENTS:

        return valid_extra_filters(
            intent,
            slots,
        )

    if intent == "forecast":

        return (
            set(slots) <= {
                "currency",
                "supplier",
                "period",
            }
            and not (
                slots.get("period") or {}
            ).get("compare_to")
        )

    if intent in {
        "missing_documents",
        "overdue_invoices",
    }:

        return (
            set(slots) <= {
                "document_number",
                "supplier",
                "currency",
                "period",
            }
            and not (
                slots.get("period") or {}
            ).get("compare_to")
        )

    return core.valid_filters(
        intent,
        slots,
    )


def execute_forecast(session, params):

    history = rows(
        session,
        """
        WITH monthly AS (

            SELECT
                e.currency,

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

              AND (
                  CAST(:currency AS text) IS NULL
                  OR e.currency=:currency
              )

              AND (
                  CAST(:supplier_id AS uuid) IS NULL
                  OR p.supplier_id=:supplier_id
              )

              AND e.posted_at>=(
                  date_trunc(
                      'month',
                      now() AT TIME ZONE 'UTC'
                  )-interval '24 months'
              ) AT TIME ZONE 'UTC'

              AND e.posted_at<
                  date_trunc(
                      'month',
                      now() AT TIME ZONE 'UTC'
                  ) AT TIME ZONE 'UTC'

            GROUP BY e.currency,month

        ),

        calendar AS (

            SELECT
                currency,

                generate_series(
                    min(month),

                    date_trunc(
                        'month',
                        now() AT TIME ZONE 'UTC'
                    )-interval '1 month',

                    interval '1 month'
                )::date AS month

            FROM monthly

            GROUP BY currency
        )

        SELECT

            c.currency,
            c.month AS date,

            COALESCE(m.gross,0) AS gross

        FROM calendar c

        LEFT JOIN monthly m

          ON m.currency=c.currency
         AND m.month=c.month

        ORDER BY c.currency,c.month

        LIMIT 481
        """,
        params,
    )

    if len(history) > 480:

        raise HTTPException(
            422,
            "Choose a specific currency.",
        )

    currencies = sorted({
        row["currency"]
        for row in history
    })

    if len(currencies) > 20:

        raise HTTPException(
            422,
            "Choose a specific currency.",
        )

    result = []

    for currency in currencies:

        prediction = forecast_rows(
            history,
            currency,
        )

        result.append({
            "currency": currency,
            **prediction,
        })

    return (
        result,
        len(result),
        "POSTED_RECONCILIATION_LEDGER",
        (
            "Forecast from completed UTC posting months, "
            "using the existing validated AI forecasting model. "
            "Currencies are calculated separately. "
            "Forecasts are not payment commitments."
        ),
    )


def execute_exceptions(
    session,
    intent,
    params,
):

    code = (
        "MISSING_DOCUMENTS"
        if intent == "missing_documents"
        else "OVERDUE_INVOICE"
    )

    result = rows(
        session,
        """
        SELECT
            x.id AS exception_id,

            COALESCE(
                x.document_id,
                p.document_id
            ) AS document_id,

            x.purchase_order_id,

            COALESCE(
                i.invoice_number,
                p.po_number
            ) AS number,

            x.code,
            x.severity,
            x.status,
            x.created_at,

            count(*) OVER() AS result_count

        FROM exception_cases x

        LEFT JOIN purchase_orders p

          ON p.company_id=x.company_id
         AND p.id=x.purchase_order_id

        LEFT JOIN invoices i

          ON i.company_id=x.company_id
         AND i.document_id=x.document_id

        WHERE x.company_id=:company
          AND x.status='OPEN'
          AND x.code=:exception_code

          AND (
              CAST(:number AS text) IS NULL

              OR upper(i.invoice_number)=upper(:number)

              OR upper(p.po_number)=upper(:number)
          )

          AND (
              CAST(:currency AS text) IS NULL

              OR COALESCE(i.currency,p.currency)=:currency
          )

          AND (
              CAST(:supplier_id AS uuid) IS NULL

              OR COALESCE(
                  i.supplier_id,
                  p.supplier_id
              )=:supplier_id
          )

          AND (
              CAST(:start AS date) IS NULL

              OR x.created_at>=CAST(:start AS date)
          )

          AND (
              CAST(:end AS date) IS NULL

              OR x.created_at<
                  CAST(:end AS date)+interval '1 day'
          )

        ORDER BY x.created_at DESC,x.id

        LIMIT :limit
        """,
        {
            **params,
            "exception_code": code,
        },
    )

    total = (
        result[0]["result_count"]
        if result
        else 0
    )

    for row in result:
        row.pop("result_count", None)

    return (
        result,
        total,
        "POSTGRESQL_EXCEPTION_CASES",
        (
            "Open persisted business exceptions only. "
            "Missing due dates or unconfigured document "
            "requirements are not inferred."
        ),
    )


def execute(session, intent, slots, params):

    if intent in EXTRA_INTENTS:

        return execute_extra(
            session,
            intent,
            slots,
            params,
        )

    if intent == "forecast":

        return execute_forecast(
            session,
            params,
        )

    if intent in {
        "missing_documents",
        "overdue_invoices",
    }:

        return execute_exceptions(
            session,
            intent,
            params,
        )

    return core.execute(
        session,
        intent,
        slots,
        params,
    )


def answer_text(
    answers,
    query,
    result,
    total,
):

    arabic = query.language == "ar"

    if query.intent == "forecast":

        if not result:

            return (
                "لا توجد بيانات مالية كافية للتوقع."
                if arabic
                else "No eligible financial history is available."
            )

        lines = []

        for row in result:

            currency = row["currency"]

            predictions = row.get("forecast") or []

            if not predictions:

                lines.append(
                    (
                        f"{currency}: بيانات غير كافية"
                        if arabic
                        else f"{currency}: insufficient data"
                    )
                )

                continue

            for prediction in predictions:

                lines.append(
                    f'{prediction["month"]}: '
                    f'{prediction["forecast"]:,.2f} '
                    f"{currency}"
                )

        return "\n".join(lines)

    if query.intent in {
        "overdue_invoices",
        "missing_documents",
    } and total == 0:

        return (
            "لا توجد حالات مفتوحة مسجلة تطابق البحث. "
            "هذا لا يؤكد اكتمال جميع البيانات."
            if arabic
            else (
                "No matching open exceptions are recorded. "
                "This does not establish that all source data "
                "or due dates are complete."
            )
        )

    if query.intent == "payment_outstanding":

        totals = {}

        for row in result:

            currency = row["currency"]

            totals[currency] = row["currency_total"]

        if not totals:

            return (
                "لا توجد مبالغ مستحقة مطابقة."
                if arabic
                else "No matching outstanding amounts."
            )

        amounts = "; ".join(
            f"{value} {currency}"
            for currency, value in sorted(totals.items())
        )

        return (
            "المبالغ المستحقة: "
            if arabic
            else "Outstanding approved invoices: "
        ) + amounts

    return core.render_answer(
        answers,
        query,
        result,
        total,
    )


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

    _, answers = core.ai_packages()

    return available_suggestions(
        user,
        answers,
    )


@router.post("/copilot/query")
def query_copilot(
    body: core.CopilotInput,
    user: CurrentUser,
    request: Request,
    response: Response,
):

    started = perf_counter()

    check_permission(
        user.role,
        "documents:view",
    )

    private(response)

    core.rate_limit(user)

    try:

        nlu, answers = core.ai_packages()

        with scoped(user) as session:

            session.execute(
                text(
                    "SET LOCAL statement_timeout='5000ms'"
                )
            )

            query = nlu.parse(
                body.question,
                {
                    "suppliers": core.supplier_context(
                        session,
                        user,
                    ),
                },
            )

            available = available_suggestions(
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
                "total": 0,
            }

            if (
                query.intent == "UNSUPPORTED"
                or query.intent_confidence < 0.6
            ):

                rendered = answers.render(
                    "UNSUPPORTED",
                    query.language,
                    {
                        "suggestions": [
                            row[query.language]
                            for row in available[:3]
                        ],
                        "reason": query.reason,
                    },
                )

                core.audit_query(
                    session,
                    user,
                    request,
                    "UNSUPPORTED",
                    {},
                )

                return payload({
                    **base,
                    "intent": "UNSUPPORTED",
                    "source": "NONE",
                    "answer_text": rendered["text"],
                    "explanation": (
                        "No financial query was executed."
                    ),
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

                core.audit_query(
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
                        "الفلاتر المطلوبة غير متاحة."
                        if query.language == "ar"
                        else "The requested filters are unavailable."
                    ),
                    "explanation": (
                        "No unsupported financial calculation "
                        "was performed."
                    ),
                })

            params = core.build_params(
                user,
                query.slots,
            )

            result, total, source, explanation = execute(
                session,
                query.intent,
                query.slots,
                params,
            )

            answer = answer_text(
                answers,
                query,
                result,
                total,
            )

            core.audit_query(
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
                "chart_spec": core.build_chart(
                    query.intent,
                    result,
                ),
                "citations": core.document_citations(
                    result
                ),
            })

    finally:

        metrics.observe(
            "copilot.query",
            perf_counter() - started,
        )
