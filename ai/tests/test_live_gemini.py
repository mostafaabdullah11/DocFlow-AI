
"""LIVE Gemini tests. Opt-in only: they spend real API calls.

Normal runs skip them (see conftest.py). To run them on purpose:

    $env:DOCFLOW_LIVE_TESTS = "1"
    python -m pytest -q ai\\tests\\test_live_gemini.py

They use the key and model from .env (override the model for one run with
$env:DOCFLOW_LIVE_MODEL_OVERRIDE if the configured one is unavailable), a tiny
synthetic invoice, a single attempt each, and the call budget if one is set.
"""

import os
import time

import pytest

from ai.hybrid_extractor import process_text
from ai.llm_extractor import GeminiHeaderModel, LLMDocument, usage_snapshot
from ai.pipeline import process_document
from ai.schemas import DocumentType, ExecutionStatus, FieldSource, Outcome

pytestmark = pytest.mark.live

TEXT = """INVOICE
Invoice Number: INV-GEMINI-001
Supplier: Test Supplier
Invoice Date: 25/10/2026
Currency: USD

Description Qty Unit Price Total
Keyboard 2 50.00 100.00

Subtotal: 100.00
Tax: 10.00
Grand Total: 110.00
"""


@pytest.fixture(autouse=True)
def one_attempt(monkeypatch):
    # Keep live tests cheap: no retries.
    monkeypatch.setenv("DOCFLOW_LLM_MAX_ATTEMPTS", "1")
    override = os.getenv("DOCFLOW_LIVE_MODEL_OVERRIDE")

    if override:
        monkeypatch.setenv("DOCFLOW_LLM_MODEL", override)


def live_model():
    return GeminiHeaderModel(timeout=60)


def test_live_gemini_returns_a_valid_structured_document():
    started = time.perf_counter()

    document = live_model().extract_document(TEXT, DocumentType.INVOICE)

    assert isinstance(document, LLMDocument)
    assert time.perf_counter() - started < 60
    assert document.number.value == "INV-GEMINI-001"
    assert document.total_amount.value in ("110.00", "110")
    assert len(document.items) == 1
    assert usage_snapshot()["input_tokens"] > 0


def test_live_hybrid_runs_both_sources_and_they_agree():
    llm = live_model()

    result = process_text(TEXT, "INVOICE", llm=llm)
    meta = result.extraction

    assert meta.rules.executed and meta.rules.ok
    assert meta.gemini.executed and meta.gemini.ok
    assert meta.execution == ExecutionStatus.HYBRID_COMPLETED
    assert meta.gemini.input_tokens and meta.gemini.output_tokens
    assert meta.field_sources["header.number"] == FieldSource.BOTH_AGREE
    assert result.header.total_amount == "110.00"


def test_live_pipeline_merges_header_and_items(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        "ai.pipeline.extract_document_text",
        lambda path: SimpleNamespace(text=TEXT, used_ocr=False),
    )

    result = process_document("invoice.pdf", "INVOICE", mode="hybrid", llm=live_model())

    assert result.outcome == Outcome.SUCCESS
    assert [i.description for i in result.items] == ["Keyboard"]
    assert result.extraction.gemini.items == 1
