from decimal import Decimal
from hashlib import sha256
from uuid import NAMESPACE_URL, uuid5

from app.schemas.workspace import (
    ValidationIssue,
    WorkspaceDocument,
)


TOLERANCE = Decimal("0.01")

CONFIDENCE_THRESHOLD = 0.8


def get_extracted_data(document):

    extraction = document.extraction

    if extraction is None:
        return None

    if document.document_type == "INVOICE":
        return extraction.invoice

    return extraction.purchase_order


def validate_document(
    document: WorkspaceDocument,
) -> list[ValidationIssue]:

    issues: list[ValidationIssue] = []

    data = get_extracted_data(document)

    if data is None:
        return issues

    revision = sha256(
        document.extraction.model_dump_json().encode()
    ).hexdigest()

    def add(rule, severity, field, message):

        issue_id = uuid5(
            NAMESPACE_URL,
            f"{document.document_id}:{revision}:{rule}:{field}",
        )

        issues.append(
            ValidationIssue(
                id=issue_id,
                document_id=document.document_id,
                rule_code=rule,
                severity=severity,
                field_key=field,
                message=message,
            )
        )

    # R4: Required fields

    number_key = (
        "invoice_number"
        if document.document_type == "INVOICE"
        else "po_number"
    )

    date_key = (
        "invoice_date"
        if document.document_type == "INVOICE"
        else "order_date"
    )

    required_fields = [
        number_key,
        "supplier_name",
        date_key,
        "total_amount",
    ]

    for key in required_fields:

        value = getattr(data, key, None)

        if value is None or (
            isinstance(value, str)
            and not value.strip()
        ):

            add(
                "R4",
                "ERROR",
                key,
                "Required value is missing.",
            )

    if not data.line_items:

        add(
            "R4",
            "ERROR",
            "line_items",
            "At least one line item is required.",
        )

    # R3 and R5: Line item calculations

    for index, item in enumerate(data.line_items):

        key = f"line_items[{index}]"

        values = (
            item.quantity,
            item.unit_price,
            item.line_total,
        )

        if any(value is None for value in values):

            add(
                "R4",
                "ERROR",
                key,
                "Quantity, price and line total are required.",
            )

        elif any(
            not value.is_finite() or value < 0
            for value in values
        ):

            add(
                "R5",
                "ERROR",
                key,
                "Invalid financial value.",
            )

        elif abs(
            item.quantity * item.unit_price
            - item.line_total
        ) > TOLERANCE:

            add(
                "R3",
                "ERROR",
                key,
                "Quantity multiplied by unit price differs "
                "from line total.",
            )

    # R5: Invalid monetary values

    amount_fields = ["total_amount"]

    if document.document_type == "INVOICE":

        amount_fields.extend(
            [
                "subtotal",
                "tax_amount",
                "discount_amount",
            ]
        )

    for key in amount_fields:

        value = getattr(data, key)

        if value is not None and (
            not value.is_finite()
            or value < 0
        ):

            add(
                "R5",
                "ERROR",
                key,
                "Invalid monetary value.",
            )

    # R1: Invoice total calculation

    if document.document_type == "INVOICE":

        if data.subtotal is None:

            add(
                "R4",
                "ERROR",
                "subtotal",
                "Subtotal is missing.",
            )

        elif data.total_amount is not None:

            subtotal = data.subtotal
            tax = data.tax_amount or Decimal("0")
            discount = data.discount_amount or Decimal("0")
            total = data.total_amount

            values = (
                subtotal,
                tax,
                discount,
                total,
            )

            if all(
                value.is_finite()
                for value in values
            ):

                expected = subtotal + tax - discount

                if abs(expected - total) > TOLERANCE:

                    add(
                        "R1",
                        "ERROR",
                        "total_amount",
                        "Subtotal + tax - discount differs "
                        "from the document total.",
                    )

    # R2: Subtotal and line totals

    expected = (
        data.subtotal
        if document.document_type == "INVOICE"
        else data.total_amount
    )

    totals = [
        item.line_total
        for item in data.line_items
    ]

    if (
        expected is not None
        and expected.is_finite()
        and totals
        and all(
            value is not None
            and value.is_finite()
            for value in totals
        )
    ):

        calculated = sum(totals, Decimal("0"))

        if abs(calculated - expected) > TOLERANCE:

            add(
                "R2",
                "ERROR",
                (
                    "subtotal"
                    if document.document_type == "INVOICE"
                    else "total_amount"
                ),
                "Sum of line totals does not match "
                "the document amount.",
            )

    # R6: Low-confidence extraction

    for confidence in document.extraction.confidences:

        if confidence.score >= CONFIDENCE_THRESHOLD:
            continue

        if any(
            issue.rule_code == "R6"
            and issue.field_key == confidence.field
            for issue in issues
        ):
            continue

        add(
            "R6",
            "WARNING",
            confidence.field,
            f"Low extraction confidence: "
            f"{confidence.score:.0%}.",
        )

    return issues