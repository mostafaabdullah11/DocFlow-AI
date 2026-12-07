"""Write the Backend handoff samples in docs/ai/samples/ from REAL pipeline runs.

Each sample is {"request": ..., "response": ...} where the response is exactly
what ``process_document(...).model_dump(mode="json")`` returned. Nothing is
edited by hand. Gemini is never called: the one Hybrid sample injects a
hand-written mocked Gemini response and says so in the request.

    python ai-eval/make_samples.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
os.environ["DOCFLOW_ENABLE_LLM"] = "0"

from ai.llm_extractor import CallInfo, LLMDocument, LLMField, LLMItem  # noqa: E402
from ai.pipeline import process_document  # noqa: E402

DOCUMENTS = PROJECT_ROOT / "ai-eval" / "documents"
SAMPLES = PROJECT_ROOT / "docs" / "ai" / "samples"


class MockedGemini:
    """A fixed, hand-written Gemini answer for invoice_with_items_01.pdf."""

    model = "mocked-gemini (no API call)"

    def __init__(self):
        self.last_call = None

    def extract_document(self, text, document_type):
        self.last_call = CallInfo(model=self.model, attempts=0, latency_ms=0)

        def f(value, evidence):
            return LLMField(value=value, evidence=evidence)

        def row(description, quantity, price, total):
            return LLMItem(line_no=None, description=description, quantity=quantity,
                           unit_price=price, line_total=total,
                           evidence=f"{description} {quantity} {price} {total}")

        return LLMDocument(
            document_type="INVOICE",
            number=f("INV-EVAL-001", "Invoice No: INV-EVAL-001"),
            supplier_name=f("ABC Supplies", "Supplier: ABC Supplies"),
            date=f("2026-10-20", "Date: 20/10/2026"),
            currency=f("EGP", "Currency: EGP"),
            subtotal=f("3420.00", "Subtotal: 3420.00"),
            tax_amount=f("0.00", "Tax: 0.00"),
            discount_amount=f(None, None),
            total_amount=f("3420.00", "Total: 3420.00"),
            items=[
                row("Laptop", "2", "1500.00", "3000.00"),
                row("Mouse", "3", "100.00", "300.00"),
                row("Keyboard", "1", "120.00", "120.00"),
            ],
        )


def sample(name: str, path: Path, document_type: str, note: str, **kwargs) -> Path:
    result = process_document(file_path=path, document_type=document_type, **kwargs)
    request = {
        "call": "process_document(file_path, document_type"
                + (", mode=..., llm=<mocked Gemini>" if "llm" in kwargs else "")
                + (f", mode={kwargs['mode']!r}" if "mode" in kwargs and "llm" not in kwargs else "")
                + ")",
        "file": path.name,
        "document_type": document_type,
        "note": note,
    }
    target = SAMPLES / f"{name}.json"
    target.write_text(json.dumps(
        {"request": request, "response": result.model_dump(mode="json")},
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return target


def main() -> int:
    SAMPLES.mkdir(parents=True, exist_ok=True)
    written = [
        sample("invoice_pdf_success", DOCUMENTS / "invoice_noisy_09.pdf", "INVOICE",
               "Searchable PDF, Rules only (default). Distractor labels (Due Date, "
               "Customer Reference, Total Quantity) are not extracted."),
        sample("po_pdf_success", DOCUMENTS / "po_discount_03.pdf", "PO",
               "Searchable purchase order with discount and a delivery-date distractor."),
        sample("invoice_scanned_ocr", DOCUMENTS / "invoice_scanned_02.pdf", "INVOICE",
               "Image-only PDF read by Tesseract: scores of OCR text are capped at 0.80 "
               "unless an amount relation confirms them."),
        sample("invoice_image_partial", DOCUMENTS / "invoice_jpg_lowq_13.jpg", "INVOICE",
               "Degraded JPG: OCR lost one quantity, so the row is incomplete, the outcome "
               "is PARTIAL and review is required. Nothing was invented."),
        sample("invoice_hybrid_mocked_gemini", DOCUMENTS / "invoice_with_items_01.pdf", "INVOICE",
               "HYBRID with an injected, hand-written MOCKED Gemini response (no API call): "
               "both sources ran and agreed.",
               mode="hybrid", llm=MockedGemini()),
    ]

    with tempfile.TemporaryDirectory() as folder:
        broken = Path(folder) / "upload_7f3a.png"
        broken.write_bytes(b"\x89PNG\r\n\x1a\n" + b"\x00" * 64)
        written.append(sample(
            "failed_corrupt_image", broken, "INVOICE",
            "A truncated PNG upload: a controlled FAILED result, not an exception."))

    written.extend(v2_samples())

    for path in written:
        print(f"wrote {path.relative_to(PROJECT_ROOT)}")
    return 0


def v2_samples() -> list[Path]:
    """Handoff H-02: contract v2 (flat view, section 6.7) for EN PDF, EN scan,
    AR PDF, AR scan, mixed and failed documents, from the frozen D1/D2 sets."""

    from ai.extraction_v2 import to_contract_v2

    folder = SAMPLES / "v2"
    folder.mkdir(parents=True, exist_ok=True)
    datasets = PROJECT_ROOT / "ai-eval" / "datasets"
    plan = [
        ("en_pdf", datasets / "D1" / "documents" / "d1_01_invoice_t0.pdf", "INVOICE", "English text PDF"),
        ("en_scan", datasets / "D1" / "documents" / "d1_04_invoice_t3.pdf", "INVOICE", "English scanned PDF (OCR)"),
        ("ar_pdf", datasets / "D2" / "documents" / "d2_03_ar_invoice_t2.pdf", "INVOICE", "Arabic text PDF"),
        ("ar_scan", datasets / "D2" / "documents" / "d2_02_ar_invoice_t1.jpg", "INVOICE",
         "Arabic photo: Tesseract 'ara' is not installed here, so missing_ocr_languages = ['ara']"),
        ("mixed_pdf", datasets / "D2" / "documents" / "d2_32_bi_po_t1.pdf", "PO", "Bilingual Arabic/English PDF"),
    ]

    def save(name: str, request: dict, result) -> Path:
        target = folder / f"{name}.json"
        payload = {"request": request, "response": to_contract_v2(result)}
        target.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        return target

    written = []
    for name, path, kind, note in plan:
        if path.is_file():
            written.append(save(name, {"file": path.name, "document_type": kind, "note": note},
                                process_document(path, kind)))
    with tempfile.TemporaryDirectory() as tmp:
        broken = Path(tmp) / "upload_7f3a.png"
        broken.write_bytes(b"\x89PNG\r\n\x1a\n" + bytes(64))
        written.append(save("failed", {"file": broken.name, "document_type": "INVOICE",
                                       "note": "Truncated PNG: FAILED result"},
                            process_document(broken, "INVOICE")))
    return written


if __name__ == "__main__":
    raise SystemExit(main())
