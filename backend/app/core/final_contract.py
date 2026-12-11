
"""Safe audit metadata and shared HTTP error contract."""

from datetime import date
from decimal import Decimal, InvalidOperation
from ipaddress import ip_address
from uuid import UUID


# ==========================================
# REQUEST AUDIT METADATA
# ==========================================

def request_fields(request):

    try:

        ip = str(
            ip_address(request.client.host)
        )

    except (AttributeError, TypeError, ValueError):

        ip = None

    return {
        "ip": ip,

        "agent": request.headers.get(
            "user-agent",
            "",
        )[:256],
    }


# ==========================================
# SUPPORTED COPILOT INTENTS
# ==========================================

INTENTS = {

    "find_documents",
    "documents_by_status",
    "duplicates",
    "anomalies",
    "price_change",
    "total_spend",
    "monthly_trend",
    "top_suppliers",
    "supplier_profile",
    "compare_periods",
    "remaining_to_invoice",
    "amendment_history",
    "my_tasks",
    "unmatched_invoices",
    "unlinked_invoices",
    "payment_outstanding",
    "order_status",
    "forecast",
    "missing_documents",
    "overdue_invoices",
}


def safe_intent(intent):

    if (
        isinstance(intent, str)
        and intent in INTENTS
    ):

        return intent

    return "UNSUPPORTED"


# ==========================================
# SAFE COPILOT AUDIT SLOTS
# ==========================================

def safe_slots(slots):

    if not isinstance(slots, dict):

        return {}

    result = {}

    currency = slots.get("currency")

    if (
        isinstance(currency, str)
        and len(currency) == 3
        and currency.isascii()
        and currency.isalpha()
    ):

        result["currency"] = currency.upper()

    allowed_values = {

        "status": {

            "UPLOADED",
            "PROCESSING",
            "PENDING_REVIEW",
            "REVIEWED",
            "APPROVED",
            "REJECTED",
            "DUPLICATE",
            "PENDING_APPROVAL",
            "NEEDS_REVIEW",
            "UNPAID",
            "PARTIALLY_PAID",
            "PAID",
            "OVERDUE",
        },

        "risk_level": {

            "LOW",
            "MEDIUM",
            "HIGH",
            "CRITICAL",
        },
    }

    for key, allowed in allowed_values.items():

        value = slots.get(key)

        if (
            isinstance(value, str)
            and value in allowed
        ):

            result[key] = value

    for key in (
        "amount_min",
        "amount_max",
    ):

        try:

            value = Decimal(
                str(slots.get(key))
            )

            if (
                value.is_finite()

                and -6 <= value.as_tuple().exponent <= 18

                and 0 <= value <= Decimal(
                    "999999999999999999"
                )
            ):

                result[key] = format(
                    value,
                    "f",
                )

        except (InvalidOperation, ValueError):

            pass

    n = slots.get("top_n")

    if type(n) is int and 1 <= n <= 20:

        result["top_n"] = n

    supplier = slots.get("supplier")

    if isinstance(supplier, dict):

        try:

            result["supplier"] = {
                "id": str(
                    UUID(
                        str(supplier.get("id"))
                    )
                ),
            }

        except (ValueError, TypeError):

            pass

    def dates(value):

        clean = {}

        if isinstance(value, dict):

            for key in (
                "start",
                "end",
            ):

                try:

                    clean[key] = date.fromisoformat(
                        value.get(key)
                    ).isoformat()

                except (TypeError, ValueError):

                    pass

        return clean

    period = slots.get("period")

    if isinstance(period, dict):

        result["period"] = dates(period)

        comparison = dates(
            period.get("compare_to")
        )

        if comparison:

            result["period"]["compare_to"] = comparison

    # Never persist arbitrary document-search text.

    if slots.get("document_number"):

        result["document_number_present"] = True

    return result


# ==========================================
# STANDARD OPENAPI ERROR CONTRACT
# ==========================================

def install_error_contract(app):

    original = app.openapi

    def openapi():

        schema = original()

        schemas = schema.setdefault(
            "components",
            {},
        ).setdefault(
            "schemas",
            {},
        )

        schemas["DocFlowErrorEnvelope"] = {

            "type": "object",

            "required": ["error"],

            "properties": {

                "error": {

                    "type": "object",

                    "required": [
                        "code",
                        "message",
                        "details",
                    ],

                    "properties": {

                        "code": {
                            "type": "string",
                        },

                        "message": {
                            "type": "string",
                        },

                        "details": {

                            "anyOf": [

                                {
                                    "type": "object",

                                    "additionalProperties": True,
                                },

                                {
                                    "type": "null",
                                },
                            ],
                        },
                    },
                },
            },
        }

        for operations in schema.get(
            "paths",
            {},
        ).values():

            for operation in operations.values():

                if not isinstance(operation, dict):

                    continue

                response = operation.get(
                    "responses",
                    {},
                ).get(
                    "422",
                    {},
                )

                media = response.get(
                    "content",
                    {},
                ).get(
                    "application/json",
                    {},
                )

                if media.get(
                    "schema",
                    {},
                ).get(
                    "$ref"
                ) == "#/components/schemas/HTTPValidationError":

                    media["schema"] = {

                        "$ref":
                            "#/components/schemas/DocFlowErrorEnvelope",
                    }

                    media["example"] = {

                        "error": {

                            "code": "VALIDATION_ERROR",

                            "message":
                                "The request contains invalid or missing data.",

                            "details": {

                                "issues": [

                                    {
                                        "field": "body.example",

                                        "type": "missing",
                                    },
                                ],
                            },
                        },
                    }

        return schema

    app.openapi = openapi
