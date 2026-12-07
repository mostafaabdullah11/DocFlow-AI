"""Purchase-order extraction entry points (AI-01 module layout).

A thin, typed facade over the engine shared with invoices; see
ai.invoice_extractor and docs/ai/architecture.md. PO-specific behaviour (the
'PO Number' / 'Order Date' labels, 'Delivery Date' rejected as the order
date, 'Invoice No' rejected as the PO number) is data inside that engine.
"""
from __future__ import annotations

from pathlib import Path

from ai.hybrid_extractor import process_text
from ai.pipeline import process_document
from ai.schemas import DocumentType, ExtractionMode, ExtractionResult

DOCUMENT_TYPE = DocumentType.PO

# Header fields a purchase order is expected to show. The unified header also
# carries subtotal/tax/discount: they are filled when the PO prints them and
# stay null otherwise.
CORE_FIELDS = ("number", "supplier_name", "date", "currency", "total_amount")
OPTIONAL_FIELDS = ("subtotal", "tax_amount", "discount_amount")


def extract_purchase_order(
    file_path: str | Path,
    *,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Full purchase-order extraction from a PDF/JPG/JPEG/PNG file (header + rows)."""

    return process_document(file_path, DOCUMENT_TYPE, mode=mode, llm=llm)


def extract_purchase_order_header(
    text: str,
    *,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Header fields only, from already recognized text (no rows, no OCR)."""

    return process_text(text, DOCUMENT_TYPE, llm=llm, mode=mode)
