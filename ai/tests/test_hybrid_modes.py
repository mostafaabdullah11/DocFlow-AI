
"""Hybrid extraction modes: which sources run, and what the result says about it.

The central requirement: in HYBRID mode BOTH the rules extractor and Gemini
always run, even when the rules already found every field.
"""

import pytest

from hybrid_helpers import (
    INVOICE_TEXT,
    HeaderOnlyStub,
    StubModel,
    document,
    field,
    matching_document,
)

from ai import hybrid_extractor
from ai.hybrid_extractor import process_text, resolve_mode
from ai.schemas import (
    ExecutionStatus,
    ExtractionMode,
    FieldSource,
    Outcome,
)


# ----------------------------------------------------------------------
# Mode resolution
# ----------------------------------------------------------------------

def test_default_mode_is_hybrid_when_gemini_is_enabled(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")

    assert resolve_mode() == ExtractionMode.HYBRID


def test_unset_flag_defaults_to_rules_only(monkeypatch):
    """AI-01 M2-1: without an explicit opt-in nothing is sent to Gemini."""

    monkeypatch.delenv("DOCFLOW_ENABLE_LLM", raising=False)
    monkeypatch.setenv("DOCFLOW_EXTRACTION_MODE", "hybrid")   # not an opt-in by itself

    assert resolve_mode() == ExtractionMode.RULES_ONLY


def test_disabled_flag_forces_rules_only(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")
    monkeypatch.setenv("DOCFLOW_EXTRACTION_MODE", "hybrid")

    assert resolve_mode() == ExtractionMode.RULES_ONLY


@pytest.mark.parametrize("name", ["rules_only", "RULES_ONLY", "gemini_only", "hybrid", "gemini-only"])
def test_mode_can_be_configured_by_environment(monkeypatch, name):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setenv("DOCFLOW_EXTRACTION_MODE", name)

    assert resolve_mode() == ExtractionMode(name.upper().replace("-", "_"))


def test_explicit_mode_beats_the_environment(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")

    assert resolve_mode("hybrid") == ExtractionMode.HYBRID
    assert resolve_mode(ExtractionMode.GEMINI_ONLY) == ExtractionMode.GEMINI_ONLY


def test_an_injected_model_implies_hybrid():
    assert resolve_mode(llm=StubModel()) == ExtractionMode.HYBRID


def test_unknown_mode_is_rejected():
    with pytest.raises(ValueError):
        resolve_mode("both")


# ----------------------------------------------------------------------
# RULES_ONLY: Gemini is never contacted
# ----------------------------------------------------------------------

def test_rules_only_makes_no_gemini_call():
    llm = StubModel(matching_document())

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="rules_only")

    assert llm.calls == 0
    assert result.header.number == "INV-1"
    assert result.extraction.execution == ExecutionStatus.RULES_ONLY
    assert result.extraction.rules.executed is True
    assert result.extraction.gemini.executed is False


def test_rules_only_never_builds_a_default_model(monkeypatch):
    def boom():
        raise AssertionError("default model must not be created in RULES_ONLY")

    monkeypatch.setattr(hybrid_extractor, "default_header_model", boom)

    result = process_text(INVOICE_TEXT, "INVOICE", mode="rules_only")

    assert result.header.number == "INV-1"


def test_disabled_flag_means_no_gemini_call(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")
    monkeypatch.setattr(
        hybrid_extractor, "default_header_model",
        lambda: (_ for _ in ()).throw(AssertionError("must not be called")),
    )

    result = process_text(INVOICE_TEXT, "INVOICE")

    assert result.extraction.mode == ExtractionMode.RULES_ONLY


# ----------------------------------------------------------------------
# HYBRID: both sources always run
# ----------------------------------------------------------------------

def test_hybrid_calls_gemini_even_when_rules_found_everything():
    llm = StubModel(matching_document())

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="hybrid")

    assert result.extraction.rules.header_fields == 7   # rules found all 7
    assert llm.calls == 1                               # ...and Gemini still ran
    assert result.extraction.rules.executed is True
    assert result.extraction.gemini.executed is True
    assert result.extraction.execution == ExecutionStatus.HYBRID_COMPLETED


def test_hybrid_runs_rules_even_when_gemini_found_everything():
    llm = StubModel(matching_document())

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="hybrid")

    assert result.extraction.rules.ok is True
    assert result.extraction.rules.header_fields > 0


def test_hybrid_sends_exactly_one_request_per_document():
    llm = StubModel(matching_document())

    process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="hybrid")

    assert llm.calls == 1
    assert llm.texts == [INVOICE_TEXT]


def test_default_model_is_used_in_hybrid(monkeypatch):
    llm = StubModel(matching_document())
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setattr(hybrid_extractor, "default_header_model", lambda: llm)

    result = process_text(INVOICE_TEXT, "INVOICE")

    assert llm.calls == 1
    assert result.extraction.execution == ExecutionStatus.HYBRID_COMPLETED


def test_header_only_models_still_work():
    """The original extract_header-only contract is still honoured."""

    llm = HeaderOnlyStub(matching_document())

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm)

    assert llm.calls == 1
    assert result.extraction.gemini.ok is True


def test_gemini_call_metadata_is_recorded():
    llm = StubModel(matching_document())

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm)
    gemini = result.extraction.gemini

    assert gemini.model == "stub-model"
    assert gemini.attempts == 1
    assert gemini.latency_ms == 12
    assert (gemini.input_tokens, gemini.output_tokens, gemini.thought_tokens) == (100, 50, 0)
    assert gemini.header_fields == 7
    assert gemini.items == 2
    assert gemini.cached is False


# ----------------------------------------------------------------------
# GEMINI_ONLY: rule results are not used
# ----------------------------------------------------------------------

def test_gemini_only_does_not_run_or_use_rules():
    llm = StubModel(document(
        number=field("INV-1", "Invoice No: INV-1"),
    ))

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="gemini_only")

    assert result.extraction.rules.executed is False
    assert result.extraction.execution == ExecutionStatus.GEMINI_ONLY
    # Rules could read the supplier from the text; Gemini-only must not.
    assert result.header.supplier_name is None
    assert result.header.number == "INV-1"
    assert result.extraction.field_sources["header.number"] == FieldSource.GEMINI_ONLY


def test_gemini_only_still_checks_evidence_against_the_text():
    llm = StubModel(document(total_amount=field("9999.00", "Total: 9999.00")))

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="gemini_only")

    assert result.header.total_amount is None
    assert "LLM_UNGROUNDED:header.total_amount" in result.warnings


def test_gemini_only_with_a_failed_call_has_no_data():
    llm = StubModel(error=TimeoutError("slow"))

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="gemini_only")

    assert result.outcome == Outcome.FAILED
    assert result.extraction.execution == ExecutionStatus.GEMINI_ONLY
    assert result.extraction.gemini.ok is False
    assert result.header.number is None


# ----------------------------------------------------------------------
# Gemini failure: honest degraded status
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    "error",
    [TimeoutError("t"), ConnectionError("c"), RuntimeError("r"), ValueError("v")],
)
def test_gemini_failure_degrades_but_keeps_rules(error):
    llm = StubModel(error=error)

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="hybrid")

    assert result.header.number == "INV-1"          # rules still useful
    assert result.header.total_amount == "3630.00"
    assert f"LLM_FALLBACK:{type(error).__name__}" in result.warnings
    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED
    assert result.extraction.gemini.executed is True
    assert result.extraction.gemini.ok is False
    assert result.extraction.gemini.error == type(error).__name__
    assert result.extraction.rules.ok is True


def test_a_degraded_run_is_never_reported_as_completed():
    llm = StubModel(error=TimeoutError("slow"))

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm)

    assert result.extraction.execution != ExecutionStatus.HYBRID_COMPLETED
    assert result.extraction.review_required is True
    assert "GEMINI_UNAVAILABLE" in result.extraction.review_reasons


def test_failure_never_leaks_the_exception_message():
    llm = StubModel(error=RuntimeError("secret-token-abc123"))

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm)

    assert "secret-token-abc123" not in result.model_dump_json()


def test_http_status_is_kept_in_the_error_label():
    class ServerError(Exception):
        code = 503

    llm = StubModel(error=ServerError("Service Unavailable"))

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm)

    assert result.extraction.gemini.error == "ServerError:503"
    assert "LLM_FALLBACK:ServerError" in result.warnings


def test_wrong_return_type_is_a_gemini_failure():
    llm = StubModel(result={"number": "INV-1"})

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm)

    assert result.extraction.gemini.ok is False
    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED


def test_missing_configuration_degrades(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setenv("DOCFLOW_LLM_MODEL", "some-model")   # key is absent (conftest)

    result = process_text(INVOICE_TEXT, "INVOICE")

    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED
    assert "LLM_FALLBACK:RuntimeError" in result.warnings
    assert result.header.number == "INV-1"


def test_unsupported_provider_degrades(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setenv("DOCFLOW_LLM_PROVIDER", "openai")

    result = process_text(INVOICE_TEXT, "INVOICE")

    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED
    assert "LLM_FALLBACK:ValueError" in result.warnings


def test_empty_text_does_not_call_gemini():
    llm = StubModel(matching_document())

    result = process_text("   ", "INVOICE", llm=llm)

    assert llm.calls == 0
    assert result.outcome == Outcome.FAILED
    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED


# ----------------------------------------------------------------------
# Execution status is separate from the outcome
# ----------------------------------------------------------------------

def test_execution_status_and_outcome_are_independent():
    complete = process_text(INVOICE_TEXT, "INVOICE", llm=StubModel(matching_document()))
    degraded = process_text(INVOICE_TEXT, "INVOICE", llm=StubModel(error=TimeoutError()))

    # Same completeness of the header, different execution status.
    assert complete.header == degraded.header
    assert complete.outcome == degraded.outcome
    assert complete.extraction.execution != degraded.extraction.execution


def test_all_execution_statuses_exist():
    assert {s.value for s in ExecutionStatus} == {
        "RULES_ONLY", "GEMINI_ONLY", "HYBRID_COMPLETED", "HYBRID_DEGRADED",
        "NOT_EXECUTED",   # unreadable document, or Gemini-only without authorization
    }
    assert {o.value for o in Outcome} == {"SUCCESS", "PARTIAL", "FAILED"}


def test_metadata_is_json_serializable_and_secret_free(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "sk-test-should-never-appear")
    result = process_text(INVOICE_TEXT, "INVOICE", llm=StubModel(matching_document()))

    dumped = result.model_dump_json()

    assert "sk-test-should-never-appear" not in dumped
    assert '"execution":"HYBRID_COMPLETED"' in dumped
