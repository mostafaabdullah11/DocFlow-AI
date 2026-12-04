import csv

from decimal import Decimal
from io import BytesIO, StringIO

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill

from app.services.duplicate_service import (
    document_number,
)

from app.services.validation_service import (
    get_extracted_data,
)

from app.services.workspace_service import (
    business_date,
)


DOCUMENT_HEADERS = [
    "Document ID",
    "Type",
    "Number",
    "Supplier",
    "Date",
    "Currency",
    "Subtotal",
    "Tax",
    "Discount",
    "Total",
    "Fixture",
]

ITEM_HEADERS = [
    "Description",
    "Quantity",
    "Unit price",
    "Line total",
]


def safe_cell(value):

    if value is None:
        return ""

    if isinstance(value, Decimal):
        return str(value)

    text = str(value)

    if (
        text.lstrip().startswith(
            ("=", "+", "-", "@")
        )
        or text.startswith(
            ("\t", "\r", "\n")
        )
    ):

        return "'" + text

    return text


def generate_export(
    documents,
    export_format: str,
) -> bytes:

    document_rows = []

    item_rows = []

    csv_rows = []

    for document in documents:

        data = get_extracted_data(document)

        if (
            document.status != "APPROVED"
            or data is None
        ):
            continue

        row = list(
            map(
                safe_cell,
                [
                    document.document_id,
                    document.document_type,
                    document_number(document),
                    data.supplier_name,
                    business_date(document),
                    data.currency,
                    # Invoice-only amounts; blank for purchase orders.
                    getattr(data, "subtotal", None),
                    getattr(data, "tax_amount", None),
                    getattr(data, "discount_amount", None),
                    data.total_amount,
                    document.is_fixture,
                ],
            )
        )

        document_rows.append(row)

        for item in data.line_items:

            values = list(
                map(
                    safe_cell,
                    [
                        item.description,
                        item.quantity,
                        item.unit_price,
                        item.line_total,
                    ],
                )
            )

            item_rows.append(
                [row[0], *values]
            )

            csv_rows.append(
                row + values
            )

        if not data.line_items:

            csv_rows.append(
                row + [""] * 4
            )

    if export_format == "csv":

        stream = StringIO(
            newline=""
        )

        writer = csv.writer(stream)

        writer.writerow(
            DOCUMENT_HEADERS + ITEM_HEADERS
        )

        writer.writerows(
            csv_rows
        )

        return stream.getvalue().encode(
            "utf-8-sig"
        )

    if export_format != "xlsx":
        raise ValueError(
            "Unsupported export format."
        )

    workbook = Workbook()

    sheet = workbook.active

    sheet.title = "Documents"

    sheet.append(
        DOCUMENT_HEADERS
    )

    for row in document_rows:
        sheet.append(row)

    items = workbook.create_sheet(
        "Line Items"
    )

    items.append(
        ["Document ID"] + ITEM_HEADERS
    )

    for row in item_rows:
        items.append(row)

    for worksheet in workbook.worksheets:

        worksheet.freeze_panes = "A2"

        worksheet.auto_filter.ref = (
            worksheet.dimensions
        )

        for cell in worksheet[1]:

            cell.font = Font(
                bold=True,
                color="FFFFFF",
            )

            cell.fill = PatternFill(
                fill_type="solid",
                fgColor="079B64",
            )

        for column in worksheet.columns:

            longest = max(
                len(str(cell.value or ""))
                for cell in column
            )

            worksheet.column_dimensions[
                column[0].column_letter
            ].width = min(
                max(longest + 3, 14),
                45,
            )

    output = BytesIO()

    workbook.save(output)

    return output.getvalue()