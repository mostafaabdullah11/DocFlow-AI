from collections import defaultdict
from decimal import Decimal
from hashlib import sha256

from app.services.duplicate_service import normalize
from app.services.validation_service import get_extracted_data


MONEY_TOLERANCE = Decimal("0.01")


def fingerprint(document) -> str:

    data = get_extracted_data(document)

    if data is None:
        return ""

    return sha256(
        data.model_dump_json().encode("utf-8")
    ).hexdigest()


def display_value(value):

    if value is None:
        return None

    return str(value)


def compare_documents(invoice, purchase_order) -> dict:

    if invoice.document_type != "INVOICE":
        raise ValueError(
            "The first document must be an invoice."
        )

    if purchase_order.document_type != "PO":
        raise ValueError(
            "The second document must be a purchase order."
        )

    if invoice.company_id != purchase_order.company_id:
        raise ValueError(
            "Documents belong to different companies."
        )

    inv = get_extracted_data(invoice)
    po = get_extracted_data(purchase_order)

    if inv is None or po is None:
        raise ValueError(
            "Both documents require structured data."
        )

    differences = []
    comparisons = []

    def add_comparison(
        field,
        invoice_value,
        po_value,
        *,
        numeric=False,
        tolerance=Decimal("0"),
    ):

        delta = None

        if numeric:

            if (
                invoice_value is None
                or po_value is None
            ):
                equal = False

            else:
                a = Decimal(invoice_value)
                b = Decimal(po_value)

                delta = a - b

                equal = abs(delta) <= tolerance

        else:

            a = normalize(invoice_value)
            b = normalize(po_value)

            equal = bool(a and b and a == b)

        entry = {
            "field": field,
            "invoice": display_value(invoice_value),
            "purchase_order": display_value(po_value),
            "difference": display_value(delta),
            "matched": equal,
        }

        comparisons.append(entry)

        if not equal:
            differences.append(entry)

    add_comparison(
        "Supplier",
        inv.supplier_name,
        po.supplier_name,
    )

    add_comparison(
        "Currency",
        inv.currency,
        po.currency,
    )

    add_comparison(
        "Total amount",
        inv.total_amount,
        po.total_amount,
        numeric=True,
        tolerance=MONEY_TOLERANCE,
    )

    invoice_items = defaultdict(list)
    po_items = defaultdict(list)

    for item in inv.line_items:
        invoice_items[
            normalize(item.description)
        ].append(item)

    for item in po.line_items:
        po_items[
            normalize(item.description)
        ].append(item)

    def order_item(item):

        return tuple(
            (
                getattr(item, field) is None,
                getattr(item, field)
                if getattr(item, field) is not None
                else Decimal("0"),
            )
            for field in (
                "quantity",
                "unit_price",
                "line_total",
            )
        )

    if not invoice_items and not po_items:

        add_comparison(
            "Line items",
            None,
            None,
        )

    descriptions = sorted(
        set(invoice_items)
        | set(po_items)
    )

    for description in descriptions:

        left = sorted(
            invoice_items[description],
            key=order_item,
        )

        right = sorted(
            po_items[description],
            key=order_item,
        )

        label = description or "Unnamed item"

        if not description:

            add_comparison(
                "Missing item description",
                None,
                None,
            )

        add_comparison(
            f"{label}: row count",
            len(left),
            len(right),
            numeric=True,
        )

        for index in range(
            max(len(left), len(right))
        ):

            a = (
                left[index]
                if index < len(left)
                else None
            )

            b = (
                right[index]
                if index < len(right)
                else None
            )

            prefix = (
                f"{label} #{index + 1}"
            )

            for field, title, tolerance in (
                (
                    "quantity",
                    "Quantity",
                    Decimal("0"),
                ),
                (
                    "unit_price",
                    "Unit price",
                    MONEY_TOLERANCE,
                ),
                (
                    "line_total",
                    "Line total",
                    MONEY_TOLERANCE,
                ),
            ):

                add_comparison(
                    f"{prefix}: {title}",
                    getattr(a, field, None),
                    getattr(b, field, None),
                    numeric=True,
                    tolerance=tolerance,
                )

    return {
        "result": (
            "MATCHED"
            if not differences
            else "HAS_DIFFERENCES"
        ),
        "comparisons": comparisons,
        "differences": differences,
        "invoice_fingerprint": fingerprint(invoice),
        "po_fingerprint": fingerprint(purchase_order),
    }