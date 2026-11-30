"""Invoice extraction entry points (AI-01 module layout).

Invoices and purchase orders share one engine: the header rules
(ai.rules_extractor), the line-item rules (ai.line_items_extractor), the
optional Gemini adapter (ai.llm_extractor), the merge (ai.hybrid_merge) and
the pipeline (ai.pipeline). What differs per document type lives in that
engine as data: the number labels ('Invoice No' vs 'PO Number'), the date
labels and the distractor labels. This module is a thin, typed facade so a
caller can work with "the invoice extractor" without passing the type.

No logic is duplicated here; see docs/ai/architecture.md.
"""
from __future__ import annotations

from pathlib import Path

from ai.hybrid_extractor import process_text
from ai.pipeline import process_document
from ai.schemas import DocumentType, ExtractionMode, ExtractionResult

DOCUMENT_TYPE = DocumentType.INVOICE

# Header fields an invoice is expected to show (subtotal, tax and discount are
# optional: absent on many invoices, never assumed to be zero).
CORE_FIELDS = ("number", "supplier_name", "date", "currency", "total_amount")
OPTIONAL_FIELDS = ("subtotal", "tax_amount", "discount_amount")


def extract_invoice(
    file_path: str | Path,
    *,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Full invoice extraction from a PDF/JPG/JPEG/PNG file (header + rows)."""

    return process_document(file_path, DOCUMENT_TYPE, mode=mode, llm=llm)


def extract_invoice_header(
    text: str,
    *,
    mode: ExtractionMode | str | None = None,
    llm=None,
) -> ExtractionResult:
    """Header fields only, from already recognized text (no rows, no OCR)."""

    return process_text(text, DOCUMENT_TYPE, llm=llm, mode=mode)
