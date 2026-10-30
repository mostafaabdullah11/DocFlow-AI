import pytest

from ai.hybrid_extractor import process_text
from ai.llm_extractor import LLMField, LLMHeader

@pytest.fixture(autouse=True)
def disable_live_model_for_unit_tests(monkeypatch):
    # Network/API inference is tested through mocks, never called in CI.
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")


TEXT = """Supplier: ABC Supplies
Invoice No: INV-2026-105
Date: 20/10/2026
Currency: EGP
Subtotal: 3000
Tax: 420
Total: 3420
"""


def field(value=None, evidence=None):
    return LLMField(value=value, evidence=evidence)


def proposal(**kwargs):
    return LLMHeader(**{name: kwargs.get(name, field()) for name in LLMHeader.model_fields})


class StubModel:
    def __init__(self, result):
        self.result = result
        self.calls = 0

    def extract_header(self, text, document_type):
        self.calls += 1
        return self.result


def test_rules_only_still_extracts_basics():
    doc = process_text(TEXT, "INVOICE")
    assert doc.header.number == "INV-2026-105"
    assert doc.header.total_amount == "3420.00"
    assert doc.header.date == "2026-10-20"
    assert doc.outcome.value == "PARTIAL"


def test_llm_and_rules_agree():
    llm = StubModel(proposal(total_amount=field("3420.00", "Total: 3420")))
    doc = process_text(TEXT, "INVOICE", llm=llm)
    assert llm.calls == 1
    assert doc.field_confidence["header.total_amount"] == 0.90


def test_llm_can_fill_missing_label_when_grounded():
    raw = "Invoice No: INV-1\nSupplier: Acme\nSettlement due: 4321 EGP"
    llm = StubModel(proposal(total_amount=field("4321", "Settlement due: 4321 EGP")))
    doc = process_text(raw, "INVOICE", llm=llm)
    assert doc.header.total_amount == "4321.00"
    assert doc.field_confidence["header.total_amount"] == 0.65


def test_llm_ungrounded_value_rejected():
    llm = StubModel(proposal(total_amount=field("99999", "Total: 99999")))
    doc = process_text(TEXT, "INVOICE", llm=llm)
    assert doc.header.total_amount == "3420.00"
    assert "LLM_UNGROUNDED:header.total_amount" in doc.warnings


def test_conflict_preserves_rules_and_warns():
    raw = "Total: 3420\nOther amount: 5555"
    llm = StubModel(proposal(total_amount=field("5555", "Other amount: 5555")))
    doc = process_text(raw, "INVOICE", llm=llm)
    assert doc.header.total_amount == "3420.00"
    assert "FIELD_CONFLICT:header.total_amount" in doc.warnings
    assert doc.field_confidence["header.total_amount"] == 0.40


def test_llm_error_falls_back_to_rules():
    class Broken:
        def extract_header(self, text, document_type):
            raise TimeoutError("secret")
    doc = process_text(TEXT, "INVOICE", llm=Broken())
    assert doc.header.number == "INV-2026-105"
    assert "LLM_FALLBACK:TimeoutError" in doc.warnings


def test_empty_input_fails_safely():
    doc = process_text("", "PO")
    assert doc.outcome.value == "FAILED"
    assert doc.header.number is None


def test_default_model_is_called_when_enabled(monkeypatch):
    import ai.hybrid_extractor as hybrid
    llm = StubModel(proposal(total_amount=field("3420.00", "Total: 3420")))
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setattr(hybrid, "default_header_model", lambda: llm)
    result = hybrid.process_text(TEXT, "INVOICE")
    assert llm.calls == 1
    assert result.field_confidence["header.total_amount"] == 0.90


def test_enabled_model_unavailable_returns_fallback(monkeypatch):
    import ai.hybrid_extractor as hybrid

    class Offline:
        def extract_header(self, text, document_type):
            raise ConnectionError("model unavailable")

    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setattr(hybrid, "default_header_model", lambda: Offline())
    result = hybrid.process_text(TEXT, "INVOICE")
    assert result.header.total_amount == "3420.00"
    assert "LLM_FALLBACK:ConnectionError" in result.warnings
