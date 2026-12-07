"""Typed ingestion adapter (AI-02-O): extended schema, evidence and XLSX safety."""

import io
import zipfile
from pathlib import Path

import openpyxl
import pytest

from ai import ingestion
from ai.ingestion import IngestionError, ingest

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "ai-eval" / "documents" / "invoice_with_items_01.pdf"


def _workbook(build) -> bytes:
    wb = openpyxl.Workbook()
    build(wb)
    buffer = io.BytesIO()
    wb.save(buffer)
    return buffer.getvalue()


def _invoice_sheet(wb):
    ws = wb.active
    ws.title = "Invoice"
    ws["A1"], ws["B1"] = "Invoice Number", "INV-2026-55"
    ws["A2"], ws["B2"] = "PO Number", "PO-2026-010"
    ws["A3"], ws["B3"] = "Supplier", "Nile Valley Trading Co."
    ws["A4"], ws["B4"] = "Invoice Date", "15/03/2026"
    ws["A5"], ws["B5"] = "Currency", "EGP"
    ws["A6"], ws["B6"] = "Payment Terms", "Net 30"
    ws.append([])
    ws.append(["Item Code", "Description", "Qty", "Unit Price", "Amount"])      # row 8
    ws.append(["C-1", "Office chair", 2, 150, 300])
    ws.append(["D-2", "Desk", 1, "1,250.50", None])
    ws.append([None, "Total", None, None, 1550.5])


def _rezip(data: bytes, extra: dict[str, bytes]) -> bytes:
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        for name, payload in extra.items():
            dst.writestr(name, payload)
    return out.getvalue()


def test_xlsx_header_lines_and_cell_evidence():
    doc = ingest(_workbook(_invoice_sheet), "xlsx", "wb-1", "INVOICE", run_id="run-1")
    h = doc.header
    assert h["invoice_number"].value == "INV-2026-55"
    assert h["po_number"].value == "PO-2026-010"
    assert h["supplier_name"].value == "Nile Valley Trading Co."
    assert h["invoice_date"].value == "2026-03-15"
    assert h["currency"].value == "EGP"
    assert h["payment_terms"].value == "Net 30"
    ev = h["po_number"].evidence[0]
    assert (ev.source_type, ev.source_id, ev.page_or_sheet, ev.bbox_or_cell, ev.ingestion_run) == (
        "xlsx", "wb-1", "Invoice", "B2", "run-1")
    # not found -> null with no evidence, never guessed
    assert h["project"].value is None and h["project"].evidence == []
    assert set(h) == set(ingestion.HEADER_FIELDS)
    assert [line.fields["description"].value for line in doc.lines] == ["Office chair", "Desk"]
    first = doc.lines[0].fields
    assert (first["item_code"].value, first["quantity"].value, first["unit_price"].value,
            first["gross_amount"].value) == ("C-1", "2.00", "150.00", "300.00")
    assert doc.lines[1].fields["unit_price"].value == "1250.50"
    assert doc.lines[1].fields["gross_amount"].value is None
    assert doc.lines[1].fields["gross_amount"].evidence == []


def test_xlsx_hidden_sheet_hidden_row_merged_cells():
    def build(wb):
        _invoice_sheet(wb)
        ws = wb.active
        ws.row_dimensions[6].hidden = True                  # payment terms row hidden
        ws.merge_cells("B3:C3")
        secret = wb.create_sheet("Secret")
        secret["A1"], secret["B1"] = "Project", "HIDDEN-PROJECT"
        secret.sheet_state = "hidden"

    doc = ingest(_workbook(build), "xlsx", "wb-2")
    assert "HIDDEN_SHEET_SKIPPED:Secret" in doc.warnings
    assert "HIDDEN_ROW_SKIPPED:Invoice!6" in doc.warnings
    assert doc.header["project"].value is None
    assert doc.header["payment_terms"].value is None
    assert doc.header["supplier_name"].value == "Nile Valley Trading Co."


def test_xlsx_formulas_are_never_executed():
    def build(wb):
        ws = wb.active
        ws["A1"], ws["B1"] = "Subtotal", "=1+1"
        ws["A2"], ws["B2"] = "Currency", "EGP"

    doc = ingest(_workbook(build), "xlsx", "wb-3")
    assert doc.header["subtotal"].value is None                     # no cached value, not computed
    assert any(w.startswith("FORMULA_NOT_EVALUATED:Sheet!B1") for w in doc.warnings)


def test_xlsx_macros_and_external_links_reported():
    data = _rezip(_workbook(_invoice_sheet), {"xl/vbaProject.bin": b"\x00" * 10,
                                              "xl/externalLinks/externalLink1.xml": b"<x/>"})
    warnings = ingestion.check_xlsx(data)
    assert warnings == ["MACROS_PRESENT_IGNORED", "EXTERNAL_LINKS_IGNORED"]


@pytest.mark.parametrize("data,code", [
    (b"%PDF-1.4 not a workbook", "WRONG_FILE_TYPE"),
    (b"PK\x03\x04" + b"\x00" * 30, "CORRUPT_FILE"),
])
def test_xlsx_wrong_or_corrupt(data, code):
    with pytest.raises(IngestionError) as err:
        ingest(data, "xlsx", "bad")
    assert err.value.code == code


def test_xlsx_zip_without_workbook_and_string_input():
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(IngestionError) as err:
        ingest(out.getvalue(), "xlsx", "zip")
    assert err.value.code == "WRONG_FILE_TYPE"
    with pytest.raises(IngestionError) as err:
        ingest("text", "xlsx", "str")
    assert err.value.code == "WRONG_FILE_TYPE"


def test_xlsx_resource_limits(monkeypatch):
    bomb = _rezip(_workbook(_invoice_sheet), {"xl/media/zeros.bin": b"\x00" * 3_000_000})
    with pytest.raises(IngestionError) as err:
        ingestion.check_xlsx(bomb)
    assert err.value.code == "RESOURCE_LIMIT"
    monkeypatch.setattr(ingestion, "MAX_FILE_BYTES", 100)
    with pytest.raises(IngestionError) as err:
        ingestion.check_xlsx(_workbook(_invoice_sheet))
    assert err.value.code == "FILE_TOO_LARGE"


def test_xlsx_sheet_and_row_limits(monkeypatch):
    def many(wb):
        _invoice_sheet(wb)
        for i in range(3):
            wb.create_sheet(f"S{i}")

    monkeypatch.setattr(ingestion, "MAX_SHEETS", 2)
    with pytest.raises(IngestionError) as err:
        ingest(_workbook(many), "xlsx", "many")
    assert err.value.code == "RESOURCE_LIMIT"
    monkeypatch.setattr(ingestion, "MAX_SHEETS", 20)
    monkeypatch.setattr(ingestion, "MAX_ROWS", 5)
    doc = ingest(_workbook(_invoice_sheet), "xlsx", "rows")
    assert "SHEET_TRUNCATED:Invoice" in doc.warnings


def test_unsupported_source_type():
    with pytest.raises(IngestionError) as err:
        ingest(b"", "docx", "x")
    assert err.value.code == "UNSUPPORTED_SOURCE_TYPE"


def test_email_labelled_values_bilingual():
    raw = ("Subject: Invoice INV-77\n\nDear team,\nInvoice No: INV-77\nرقم أمر الشراء: PO-2026-300\n"
           "Payment Terms:\nNet 45\nSubtotal: 1,200.00\n").encode("utf-8")
    doc = ingest(raw, "email", "mail-1")
    assert doc.header["invoice_number"].value == "INV-77"
    assert doc.header["po_number"].value == "PO-2026-300"
    assert doc.header["payment_terms"].value == "Net 45"
    assert doc.header["subtotal"].value == "1200.00"
    assert doc.header["invoice_number"].evidence[0].part in ("subject", "body")
    assert doc.header["po_number"].evidence[0].bbox_or_cell.startswith("line ")


def test_labeled_values_first_occurrence_wins():
    found = ingestion.labeled_values([("Currency: USD", {}), ("Currency: EGP", {}), ("Supplier:", {}), ("", {})])
    assert found["currency"][0] == "USD" and "supplier_name" not in found


@pytest.mark.skipif(not DOC.is_file(), reason="evaluation document missing")
def test_pdf_document_uses_pipeline_with_page_evidence():
    doc = ingest(DOC, "pdf", "pdf-1", "INVOICE")
    assert doc.extraction is not None and doc.extraction["outcome"] in ("SUCCESS", "PARTIAL")
    number = doc.header["invoice_number"]
    assert number.value == "INV-EVAL-001"
    assert number.evidence and number.evidence[0].source_type == "pdf" and len(number.evidence[0].bbox_or_cell) == 4
    assert len(doc.lines) == 3 and doc.lines[0].fields["description"].value
    from_bytes = ingest(DOC.read_bytes(), "pdf", "pdf-2", "INVOICE")
    assert from_bytes.header["invoice_number"].value == "INV-EVAL-001"
