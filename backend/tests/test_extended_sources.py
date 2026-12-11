
"""Extended-source safety and contract tests."""

from io import BytesIO
from zipfile import ZipFile

import pytest

from fastapi import HTTPException
from openpyxl import Workbook
from PIL import Image

from app.integrations.extended_sources import (
    XLSX_MIME,
    extract_spreadsheet,
    spreadsheet_pages,
    spreadsheet_text,
    validate_spreadsheet,
)

from app.schemas.documents import (
    ExtractionMethod,
)

from app.services.file_service import (
    inspect_file,
    render_preview,
)


@pytest.fixture
def workbook_bytes():

    workbook = Workbook()

    sheet = workbook.active

    sheet.title = "Invoice"

    sheet.append([
        "Invoice Number",
        "INV-100",
    ])

    sheet.append([
        "Supplier Name",
        "Example Supplies",
    ])

    sheet.append([
        "Currency",
        "EGP",
    ])

    sheet.append([
        "Total Amount",
        5000,
    ])

    output = BytesIO()

    workbook.save(output)

    workbook.close()

    return output.getvalue()


def test_valid_workbook(workbook_bytes):

    validate_spreadsheet(
        workbook_bytes
    )

    assert spreadsheet_pages(
        workbook_bytes
    ) == 1


def test_spreadsheet_contains_actual_values(
    workbook_bytes,
):

    result = spreadsheet_text(
        workbook_bytes
    )

    assert "INV-100" in result

    assert "5000" in result


def test_inspection_supports_xlsx(
    workbook_bytes,
):

    assert inspect_file(
        "invoice.xlsx",
        XLSX_MIME,
        workbook_bytes,
        10,
    ) == 1


def test_xlsx_wrong_mime_is_rejected(
    workbook_bytes,
):

    with pytest.raises(HTTPException) as exc:

        inspect_file(
            "invoice.xlsx",
            "application/pdf",
            workbook_bytes,
            10,
        )

    assert exc.value.status_code == 415


def test_invalid_xlsx_bytes():

    with pytest.raises(ValueError):

        validate_spreadsheet(
            b"not a workbook"
        )


def test_spreadsheet_preview(
    workbook_bytes,
):

    result = render_preview(
        workbook_bytes,
        XLSX_MIME,
        1,
    )

    assert result.startswith(
        b"\x89PNG"
    )

    with Image.open(
        BytesIO(result)
    ) as image:

        assert image.width > 0

        assert image.height > 0


def test_invalid_worksheet(
    workbook_bytes,
):

    with pytest.raises(HTTPException) as exc:

        render_preview(
            workbook_bytes,
            XLSX_MIME,
            9,
        )

    assert exc.value.status_code == 404


def test_active_content_is_rejected(
    workbook_bytes,
):

    output = BytesIO()

    with ZipFile(
        BytesIO(workbook_bytes)
    ) as original:

        with ZipFile(
            output,
            "w",
        ) as changed:

            for name in original.namelist():

                changed.writestr(
                    name,
                    original.read(name),
                )

            changed.writestr(
                "xl/vbaProject.bin",
                b"test active content",
            )

    with pytest.raises(ValueError):

        validate_spreadsheet(
            output.getvalue()
        )


def test_formulas_are_not_evaluated():

    workbook = Workbook()

    worksheet = workbook.active

    worksheet["A1"] = "=500+500"

    output = BytesIO()

    workbook.save(output)

    workbook.close()

    extracted = spreadsheet_text(
        output.getvalue()
    )

    assert "=500+500" not in extracted

    assert "1000" not in extracted


def test_spreadsheet_extraction_requires_review(
    workbook_bytes,
):

    result = extract_spreadsheet(
        workbook_bytes,
        "INVOICE",
    )

    assert result.outcome == "PARTIAL"

    assert result.method == "XLSX"

    assert result.raw["is_mock"] is False

    assert (
        result.raw["ai_payload"]["contract_version"]
        == 3
    )

    assert (
        result.raw["ai_payload"]["extended"]["source_type"]
        == "xlsx"
    )


def test_xlsx_method_contract():

    assert ExtractionMethod.XLSX.value == "XLSX"


def test_unsupported_financial_document_type(
    workbook_bytes,
):

    with pytest.raises(ValueError):

        extract_spreadsheet(
            workbook_bytes,
            "OTHER",
        )
