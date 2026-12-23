
"""Safe extended document ingestion and spreadsheet evidence."""

import sys

from contextlib import contextmanager
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException

from openpyxl import load_workbook
from openpyxl.utils.cell import range_boundaries
from pydantic import ValidationError

from app.schemas.workflow import (
    EditableDocumentData,
    EditableLineItem,
)


XLSX_MIME = (
    "application/vnd.openxmlformats-officedocument."
    "spreadsheetml.sheet"
)

MAX_BYTES = 10 * 1024 * 1024
MAX_EXPANDED_BYTES = 40 * 1024 * 1024

MAX_ROWS = 2000
MAX_COLS = 50
MAX_SHEETS = 10
MAX_XML_MEMBERS = 2000

PROJECT_ROOT = Path(__file__).resolve().parents[3]


def load_ai_ingestion():

    root = str(PROJECT_ROOT)

    if root not in sys.path:
        sys.path.insert(0, root)

    from ai.ingestion import ingest, check_xlsx

    return ingest, check_xlsx


def validate_spreadsheet(content):

    if not content or len(content) > MAX_BYTES:
        raise ValueError("Invalid workbook size.")

    if not content.startswith(b"PK\x03\x04"):
        raise ValueError("Invalid XLSX signature.")

    with ZipFile(BytesIO(content)) as archive:

        members = archive.infolist()

        if len(members) > MAX_XML_MEMBERS:
            raise ValueError("Too many workbook entries.")

        expanded = sum(item.file_size for item in members)

        if expanded > MAX_EXPANDED_BYTES:
            raise ValueError("Workbook exceeds expansion limit.")

        names = set(archive.namelist())

        if "xl/workbook.xml" not in names:
            raise ValueError("Workbook metadata missing.")

        for name in names:

            lower = name.lower()

            if (
                lower.endswith("vbaproject.bin")
                or lower.startswith("xl/externallinks/")
            ):
                raise ValueError(
                    "Macros and external workbook links are prohibited."
                )

            if not lower.endswith((".xml", ".rels")):
                continue

            raw = archive.read(name)

            try:
                root = ElementTree.fromstring(
                    raw,
                    forbid_dtd=True,
                    forbid_entities=True,
                    forbid_external=True,
                )
            except (ElementTree.ParseError, DefusedXmlException) as exc:
                raise ValueError("Invalid or unsafe workbook XML.") from exc

            if not (
                lower.startswith("xl/worksheets/")
                and lower.endswith(".xml")
                and "/_rels/" not in lower
            ):
                continue

            for node in root.iter():

                local = node.tag.rsplit("}", 1)[-1]

                reference = None

                if local in {"dimension", "mergeCell"}:
                    reference = node.get("ref")

                elif local == "c":
                    reference = node.get("r")

                if reference:

                    _, _, max_col, max_row = range_boundaries(
                        reference
                    )

                    if (
                        max_col is None
                        or max_row is None
                        or max_col > MAX_COLS
                        or max_row > MAX_ROWS
                    ):
                        raise ValueError(
                            "Workbook dimensions exceed safe limits."
                        )

    _, check_xlsx = load_ai_ingestion()

    warnings = check_xlsx(content)

    if any(
        warning in {
            "MACROS_PRESENT_IGNORED",
            "EXTERNAL_LINKS_IGNORED",
        }
        for warning in warnings
    ):
        raise ValueError("Unsupported active workbook content.")


@contextmanager
def spreadsheet(content):

    validate_spreadsheet(content)

    workbook = load_workbook(
        BytesIO(content),
        read_only=True,
        data_only=True,
        keep_links=False,
        keep_vba=False,
    )

    try:

        if len(workbook.worksheets) > MAX_SHEETS:
            raise ValueError("Workbook contains too many sheets.")

        visible = [
            sheet
            for sheet in workbook.worksheets
            if sheet.sheet_state == "visible"
        ]

        if not visible:
            raise ValueError("No visible worksheet.")

        for sheet in visible:

            if (
                (sheet.max_row or 0) > MAX_ROWS
                or (sheet.max_column or 0) > MAX_COLS
            ):
                raise ValueError("Worksheet exceeds permitted size.")

        yield visible

    finally:
        workbook.close()


def spreadsheet_pages(content):

    with spreadsheet(content) as sheets:
        return len(sheets)


def spreadsheet_text(content, limit=40_000):

    parts = []
    remaining = limit

    with spreadsheet(content) as sheets:

        for sheet in sheets:

            for row in sheet.iter_rows(
                min_row=1,
                max_row=min(sheet.max_row or 1, MAX_ROWS),
                max_col=min(sheet.max_column or 1, MAX_COLS),
            ):

                for cell in row:

                    if cell.value is None:
                        continue

                    value = (
                        f"{sheet.title}!{cell.coordinate}: "
                        f"{cell.value}"
                    )

                    value = value[:remaining]

                    parts.append(value)

                    remaining -= len(value) + 1

                    if remaining <= 0:
                        return "\n".join(parts)[:limit]

    return "\n".join(parts)[:limit]


def document_text(content, filename, mime, limit=40_000):

    suffix = Path(filename).suffix.lower()

    if mime == XLSX_MIME and suffix == ".xlsx":
        return spreadsheet_text(content, limit)

    allowed = {
        ".pdf",
        ".png",
        ".jpg",
        ".jpeg",
    }

    if suffix not in allowed:
        return ""

    if not content or len(content) > MAX_BYTES:
        return ""

    root = str(PROJECT_ROOT)

    if root not in sys.path:
        sys.path.insert(0, root)

    from ai.text_extraction import extract_document_text

    with TemporaryDirectory(
        prefix="docflow-mail-text-"
    ) as temporary:

        path = Path(temporary) / f"document{suffix}"

        path.write_bytes(content)

        result = extract_document_text(path)

        return result.text[:limit]


def field_value(fields, key):

    field = fields.get(key)

    return (
        field.value
        if field is not None
        else None
    )


def validated_model(model, values):

    values = dict(values)

    rejected = []

    while True:

        try:
            return model.model_validate(values), rejected

        except ValidationError as exc:

            invalid = {
                error["loc"][0]
                for error in exc.errors()
                if error.get("loc")
                and isinstance(error["loc"][0], str)
            }

            removable = invalid.intersection(values)

            if not removable:
                raise

            for name in removable:

                rejected.append(name)
                values.pop(name, None)


def extract_spreadsheet(content, kind):

    if kind not in {"INVOICE", "PO"}:
        raise ValueError("Unsupported workspace document type.")

    # Full structural validation before passing bytes to the AI.
    with spreadsheet(content):
        pass

    ingest, _ = load_ai_ingestion()

    source_id = sha256(content).hexdigest()

    result = ingest(
        content,
        "xlsx",
        source_id,
        document_type=kind,
    )

    header = result.header

    number_field = (
        "invoice_number"
        if kind == "INVOICE"
        else "po_number"
    )

    date_field = (
        "invoice_date"
        if kind == "INVOICE"
        else "po_date"
    )

    header_values = {
        "number": field_value(header, number_field),
        "business_date": field_value(header, date_field),
        "supplier_name": field_value(header, "supplier_name"),
        "currency": field_value(header, "currency"),
        "subtotal": field_value(header, "subtotal"),
        "tax_amount": field_value(header, "tax_amount"),
        "discount_amount": field_value(header, "discount_amount"),
        "total_amount": field_value(header, "gross_amount"),
    }

    if kind == "INVOICE":
        header_values["po_reference"] = field_value(
            header,
            "po_number",
        )

    items = []

    review_reasons = list(result.warnings)

    for line in result.lines[:500]:

        fields = line.fields

        description = field_value(fields, "description")

        if not description:

            review_reasons.append(
                f"MISSING_LINE_DESCRIPTION:{line.line_no}"
            )

            continue

        item, rejected = validated_model(
            EditableLineItem,
            {
                "description": description,
                "quantity": field_value(fields, "quantity"),
                "unit_price": field_value(fields, "unit_price"),
                "line_total": field_value(fields, "gross_amount"),
            },
        )

        items.append(item)

        review_reasons.extend(
            f"INVALID_LINE_FIELD:{line.line_no}:{field}"
            for field in rejected
        )

    if len(result.lines) > 500:
        review_reasons.append("LINE_LIMIT_REACHED")

    header_values["items"] = items

    data, rejected = validated_model(
        EditableDocumentData,
        header_values,
    )

    review_reasons.extend(
        f"INVALID_HEADER_FIELD:{name}"
        for name in rejected
    )

    review_reasons.append("SPREADSHEET_HUMAN_REVIEW_REQUIRED")

    from app.integrations.real_ai_adapter import (
        AdapterOutput,
        warning_from_ai,
    )

    warnings = [
        warning_from_ai(value)
        for value in review_reasons
    ]

    return AdapterOutput(
        data=data,
        outcome="PARTIAL",
        method="XLSX",
        confidences={},
        warnings=warnings,
        raw={
            "method": "XLSX",
            "is_mock": False,
            "warnings": warnings,
            "ai_payload": {
                "contract_version": 3,
                "source_type": "xlsx",
                "extended": result.model_dump(mode="json"),
            },
        },
        ocr_text=None,
        extraction_v2=None,
    )
