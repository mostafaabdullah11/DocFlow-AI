
"""Tests for the DocFlow AI document processing pipeline."""

from types import SimpleNamespace

import pymupdf
import pytest

from ai.pipeline import process_document
from ai.schemas import DocumentType


def test_pdf_text_reaches_hybrid_extractor(tmp_path, monkeypatch):
    """A real text PDF should reach the hybrid extractor."""

    pdf_path = tmp_path / "invoice.pdf"

    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text(
            (72, 72),
            "Invoice No: INV-105\n"
            "Supplier: ABC Supplies\n"
            "Total: 3420 EGP",
        )
        document.save(pdf_path)

    captured = {}
    expected_result = object()

    def fake_process_text(text, document_type):
        captured["text"] = text
        captured["document_type"] = document_type
        return expected_result

    monkeypatch.setattr(
        "ai.pipeline.process_text",
        fake_process_text,
    )

    result = process_document(
        pdf_path,
        DocumentType.INVOICE,
    )

    assert result is expected_result
    assert "INV-105" in captured["text"]
    assert "3420 EGP" in captured["text"]
    assert captured["document_type"] == DocumentType.INVOICE


def test_document_type_string_is_normalized(monkeypatch):
    """Document type strings should become DocumentType values."""

    monkeypatch.setattr(
        "ai.pipeline.extract_document_text",
        lambda path: SimpleNamespace(text="PO Number: PO-105"),
    )

    captured = {}

    def fake_process_text(text, document_type):
        captured["document_type"] = document_type
        return object()

    monkeypatch.setattr(
        "ai.pipeline.process_text",
        fake_process_text,
    )

    process_document("example.pdf", "po")

    assert captured["document_type"] == DocumentType.PO


def test_missing_document_error_is_propagated(monkeypatch):
    """The pipeline should not hide file reading errors."""

    def fake_extract(path):
        raise FileNotFoundError("Document not found")

    monkeypatch.setattr(
        "ai.pipeline.extract_document_text",
        fake_extract,
    )

    with pytest.raises(FileNotFoundError, match="Document not found"):
        process_document(
            "missing.pdf",
            DocumentType.INVOICE,
        )


def test_hybrid_error_is_propagated(monkeypatch):
    """Unexpected hybrid errors should not be silently ignored."""

    monkeypatch.setattr(
        "ai.pipeline.extract_document_text",
        lambda path: SimpleNamespace(text="Invoice No: INV-105"),
    )

    def fake_process_text(text, document_type):
        raise RuntimeError("Hybrid extraction failed")

    monkeypatch.setattr(
        "ai.pipeline.process_text",
        fake_process_text,
    )

    with pytest.raises(RuntimeError, match="Hybrid extraction failed"):
        process_document(
            "example.pdf",
            DocumentType.INVOICE,
        )
