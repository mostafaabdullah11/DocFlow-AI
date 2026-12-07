
"""End-to-end hybrid pipeline: both sources, merged items, validation, review.

Only the file-reading stage is replaced by predefined text; the real rules,
merge, arithmetic and confidence code run with a stubbed Gemini.
"""

from types import SimpleNamespace

import pytest

from hybrid_helpers import (
    INVOICE_TEXT,
    StubModel,
    document,
    field,
    item,
    matching_document,
)

from ai.pipeline import process_document
from ai.schemas import ExecutionStatus, ExtractionMode, FieldSource, Outcome


@pytest.fixture
def run(monkeypatch):
    """run(text, llm=None, mode=None, ocr_words=None) -> ExtractionResult"""

    def go(text=INVOICE_TEXT, llm=None, mode=None, doc_type="INVOICE", ocr_words=None):
        monkeypatch.setattr(
            "ai.pipeline.extract_document_text",
            lambda path: SimpleNamespace(
                text=text,
                used_ocr=ocr_words is not None,
                ocr_word_confidence=ocr_words or {},
            ),
        )

        return process_document("doc.pdf", doc_type, mode=mode, llm=llm)

    return go


# ----------------------------------------------------------------------
# Both sources execute and contribute
# ----------------------------------------------------------------------

def test_hybrid_pipeline_runs_both_sources_and_agrees(run):
    llm = StubModel(matching_document())

    result = run(llm=llm, mode="hybrid")

    assert llm.calls == 1
    assert result.outcome == Outcome.SUCCESS
    assert result.extraction.execution == ExecutionStatus.HYBRID_COMPLETED
    assert result.extraction.rules.executed and result.extraction.gemini.executed
    assert result.extraction.rules.items == 2           # rules found both rows
    assert result.extraction.gemini.items == 2          # Gemini returned both rows
    assert all(
        source == FieldSource.BOTH_AGREE
        for key, source in result.extraction.field_sources.items()
        if key != "header.discount_amount"
    )
    assert result.extraction.review_required is False
    assert [i.description for i in result.items] == ["Laptop", "Mouse"]


def test_agreement_scores_are_high_on_an_embedded_text_layer(run):
    result = run(llm=StubModel(matching_document()))

    assert result.field_confidence["header.number"] == 0.90
    assert result.field_confidence["items.0.line_total"] == 0.90


def test_rules_only_pipeline_never_calls_gemini(run):
    llm = StubModel(matching_document())

    result = run(llm=llm, mode="rules_only")

    assert llm.calls == 0
    assert result.extraction.execution == ExecutionStatus.RULES_ONLY
    assert result.outcome == Outcome.SUCCESS
    # Evidence-based rules scores (AI-01 M2-10): 'Invoice No' is a specific
    # label; the row's quantity x price = total.
    assert result.field_confidence["header.number"] == 0.85
    assert result.field_confidence["items.0.line_total"] == 0.85
    # 'Total:' is a generic label (0.70), but subtotal + tax = total confirms it.
    assert result.field_confidence["header.total_amount"] == 0.85


def test_gemini_only_pipeline_builds_everything_from_gemini(run):
    llm = StubModel(matching_document())

    result = run(llm=llm, mode="gemini_only")

    assert result.extraction.execution == ExecutionStatus.GEMINI_ONLY
    assert result.extraction.rules.executed is False
    assert result.header.number == "INV-1"
    assert [i.description for i in result.items] == ["Laptop", "Mouse"]
    assert all(
        source == FieldSource.GEMINI_ONLY
        for source in result.extraction.field_sources.values()
        if source != FieldSource.MISSING
    )


def test_gemini_only_does_not_borrow_rule_rows(run):
    llm = StubModel(document(number=field("INV-1", "Invoice No: INV-1")))

    result = run(llm=llm, mode="gemini_only")

    assert result.items == []
    assert "LINE_ITEMS_NOT_FOUND" in result.warnings


def test_one_api_request_per_document_with_header_and_items(run):
    llm = StubModel(matching_document())

    run(llm=llm, mode="hybrid")

    assert llm.calls == 1


# ----------------------------------------------------------------------
# Single-source evidence
# ----------------------------------------------------------------------

def test_a_row_only_gemini_can_read_is_added(run):
    text = (
        "Invoice No: INV-1\nSupplier: ABC\nInvoice Date: 20/10/2026\nCurrency: EGP\n"
        "Description Qty Unit Price Total\n"
        "Laptop 2 1500.00 3000.00\n"
        "Wireless Mouse, qty 3 @ 100.00 = 300.00\n"
        "Subtotal: 3300.00\nTax: 330.00\nTotal: 3630.00\n"
    )
    llm = StubModel(matching_document(items=[
        item("Laptop", "2", "1500.00", "3000.00"),
        item("Wireless Mouse", "3", "100.00", "300.00",
             evidence="Wireless Mouse, qty 3 @ 100.00 = 300.00"),
    ]))

    result = run(text, llm=llm)

    assert [i.description for i in result.items] == ["Laptop", "Wireless Mouse"]
    # The rules keep the row as incomplete (line total only); Gemini's complete,
    # arithmetically consistent row wins the comparison.
    assert result.extraction.field_sources["items.1"] == FieldSource.CONFLICT_RESOLVED_GEMINI
    assert "FIELD_CONFLICT_RESOLVED:items.1:GEMINI:ARITHMETIC" in result.warnings
    assert result.outcome == Outcome.SUCCESS     # and it makes the subtotal add up


def test_the_same_row_in_rules_only_mode_is_kept_incomplete_and_flagged(run):
    text = (
        "Invoice No: INV-1\nSupplier: ABC\nInvoice Date: 20/10/2026\nCurrency: EGP\n"
        "Description Qty Unit Price Total\n"
        "Laptop 2 1500.00 3000.00\n"
        "Wireless Mouse, qty 3 @ 100.00 = 300.00\n"
        "Subtotal: 3300.00\nTax: 330.00\nTotal: 3630.00\n"
    )

    result = run(text, mode="rules_only")

    assert len(result.items) == 2
    assert result.items[1].line_total == "300.00"
    assert result.items[1].quantity is None and result.items[1].unit_price is None
    assert "LINE_ITEM_INCOMPLETE:2" in result.warnings
    assert "MISSING:items.1.quantity" in result.warnings
    assert "items.1.quantity" not in result.field_confidence   # no score for a missing value
    assert result.outcome == Outcome.PARTIAL
    assert "INCOMPLETE_LINE_ITEM" in result.extraction.review_reasons


def test_header_field_only_gemini_found_is_used_with_evidence(run):
    text = INVOICE_TEXT.replace("Total: 3630.00", "Settlement due: 3630.00")
    llm = StubModel(matching_document(
        total_amount=field("3630.00", "Settlement due: 3630.00"),
    ))

    result = run(text, llm=llm)

    assert result.header.total_amount == "3630.00"
    assert result.extraction.field_sources["header.total_amount"] == FieldSource.GEMINI_ONLY
    # A grounded Gemini-only value scores 0.65; subtotal 3300 + tax 330 = 3630
    # confirms it, which raises it to 0.85 (ai.confidence.confirm_amounts).
    assert result.field_confidence["header.total_amount"] == 0.85


def test_an_unconfirmed_gemini_only_value_keeps_its_single_source_score(run):
    text = INVOICE_TEXT.replace("Invoice No: INV-1", "Ref. INV-1")
    llm = StubModel(matching_document(number=field("INV-1", "Ref. INV-1")))

    result = run(text, llm=llm)

    assert result.extraction.field_sources["header.number"] == FieldSource.GEMINI_ONLY
    assert result.field_confidence["header.number"] == 0.65


def test_value_only_rules_found_is_kept_and_marked_unconfirmed(run):
    llm = StubModel(matching_document(currency=field()))

    result = run(llm=llm)

    assert result.header.currency == "EGP"
    assert result.extraction.field_sources["header.currency"] == FieldSource.RULES_ONLY
    assert result.field_confidence["header.currency"] == 0.70


def test_missing_in_both_sources_stays_missing(run):
    text = INVOICE_TEXT.replace("Currency: EGP\n", "")
    llm = StubModel(matching_document(currency=field()))

    result = run(text, llm=llm)

    assert result.header.currency is None
    assert "MISSING:header.currency" in result.warnings
    assert result.outcome == Outcome.PARTIAL
    assert "MISSING_CORE_FIELD" in result.extraction.review_reasons


def test_gemini_value_with_a_distractor_label_is_not_used(run):
    text = INVOICE_TEXT.replace("Invoice Date: 20/10/2026", "Due Date: 03/11/2026")
    llm = StubModel(matching_document(date=field("2026-11-03", "Due Date: 03/11/2026")))

    result = run(text, llm=llm)

    assert result.header.date is None
    assert "LLM_WRONG_LABEL:header.date" in result.warnings


# ----------------------------------------------------------------------
# Conflicts
# ----------------------------------------------------------------------

def test_unresolved_header_conflict_requires_review_and_blocks_success(run):
    text = INVOICE_TEXT + "Reference: INV-7\n"
    llm = StubModel(matching_document(number=field("INV-7", "Reference: INV-7")))

    result = run(text, llm=llm)

    assert result.header.number == "INV-1"                 # rules value kept, not Gemini's
    assert "FIELD_CONFLICT:header.number" in result.warnings
    assert result.field_confidence["header.number"] == 0.40
    assert result.extraction.field_sources["header.number"] == FieldSource.CONFLICT_RULES_KEPT
    assert result.outcome == Outcome.PARTIAL
    assert result.extraction.review_required is True
    assert "UNRESOLVED_CONFLICT" in result.extraction.review_reasons


def test_total_conflict_is_settled_by_the_arithmetic(run):
    # 'Settlement due' is not a rules label, so the rules see only 3600.00.
    text = INVOICE_TEXT.replace("Total: 3630.00", "Total: 3600.00\nSettlement due: 3630.00")
    llm = StubModel(matching_document(
        total_amount=field("3630.00", "Settlement due: 3630.00"),
    ))

    result = run(text, llm=llm)

    # subtotal 3300 + tax 330 = 3630: the Gemini value is the consistent one
    assert result.header.total_amount == "3630.00"
    assert "FIELD_CONFLICT_RESOLVED:header.total_amount:GEMINI:ARITHMETIC" in result.warnings
    assert not any(w.startswith("FIELD_CONFLICT:") for w in result.warnings)
    assert result.extraction.field_sources["header.total_amount"] == FieldSource.CONFLICT_RESOLVED_GEMINI
    assert result.field_confidence["header.total_amount"] == 0.60
    assert result.outcome == Outcome.SUCCESS


def test_total_conflict_resolves_for_rules_when_gemini_is_inconsistent(run):
    text = INVOICE_TEXT + "Other amount: 5555.00\n"
    llm = StubModel(matching_document(total_amount=field("5555.00", "Other amount: 5555.00")))

    result = run(text, llm=llm)

    assert result.header.total_amount == "3630.00"
    assert "FIELD_CONFLICT_RESOLVED:header.total_amount:RULES:ARITHMETIC" in result.warnings


def test_row_conflict_between_sources_is_visible(run):
    text = (
        "Invoice No: INV-1\nSupplier: ABC\nInvoice Date: 20/10/2026\nCurrency: EGP\n"
        "Description Qty Unit Price Total\nCable 2 3 5.00 11.00\n"
        "Subtotal: 11.00\nTotal: 11.00\n"
    )
    # The rules read quantity 3 (description 'Cable 2'); Gemini reads quantity 2.
    # Neither row multiplies out to 11.00, so arithmetic cannot decide.
    llm = StubModel(matching_document(
        items=[item("Cable", "2", "5.00", "11.00", evidence="Cable 2 3 5.00 11.00")],
        supplier_name=field(),
        subtotal=field("11.00", "Subtotal: 11.00"),
        total_amount=field("11.00", "Total: 11.00"),
        tax_amount=field(),
    ))

    result = run(text, llm=llm)

    assert "FIELD_CONFLICT:items.0.quantity" in result.warnings
    assert result.header.supplier_name == "ABC"
    assert result.outcome == Outcome.PARTIAL
    assert "UNRESOLVED_CONFLICT" in result.extraction.review_reasons


# ----------------------------------------------------------------------
# Gemini failure
# ----------------------------------------------------------------------

def test_gemini_failure_still_returns_the_rules_result_but_degraded(run):
    llm = StubModel(error=TimeoutError("slow"))

    result = run(llm=llm)

    assert result.outcome == Outcome.SUCCESS            # the extraction itself is complete
    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED
    assert result.extraction.gemini.ok is False
    assert result.extraction.review_required is True
    assert result.extraction.review_reasons == ["GEMINI_UNAVAILABLE"]
    assert [i.description for i in result.items] == ["Laptop", "Mouse"]
    assert "LLM_FALLBACK:TimeoutError" in result.warnings


def test_a_degraded_result_scores_like_rules_only(run):
    degraded = run(llm=StubModel(error=TimeoutError()))
    rules_only = run(mode="rules_only")

    assert degraded.field_confidence == rules_only.field_confidence
    assert degraded.field_confidence["header.number"] == 0.85


# ----------------------------------------------------------------------
# Financial validation still applies
# ----------------------------------------------------------------------

def test_amount_mismatch_blocks_success_even_when_both_sources_agree(run):
    text = INVOICE_TEXT.replace("Subtotal: 3300.00", "Subtotal: 9999.00")
    llm = StubModel(matching_document(subtotal=field("9999.00", "Subtotal: 9999.00")))

    result = run(text, llm=llm)

    assert "ITEMS_SUBTOTAL_MISMATCH" in result.warnings
    assert result.outcome == Outcome.PARTIAL
    assert result.field_confidence["header.subtotal"] <= 0.40       # agreement is capped
    assert "AMOUNT_MISMATCH" in result.extraction.review_reasons


def test_line_total_mismatch_caps_the_row_and_requires_review(run):
    text = INVOICE_TEXT.replace("Laptop 2 1500.00 3000.00", "Laptop 2 1500.00 2800.00")
    llm = StubModel(matching_document(items=[
        item("Laptop", "2", "1500.00", "2800.00"),
        item("Mouse", "3", "100.00", "300.00"),
    ]))

    result = run(text, llm=llm)

    assert "LINE_ITEM_CALCULATION_MISMATCH:1" in result.warnings
    assert result.field_confidence["items.0.line_total"] == 0.40
    assert result.extraction.review_required is True


# ----------------------------------------------------------------------
# OCR: agreement is not independent proof
# ----------------------------------------------------------------------

def test_agreement_on_ocr_text_is_capped_without_word_confidence(run):
    result = run(llm=StubModel(matching_document()), ocr_words={})

    assert result.field_confidence["header.number"] == 0.80       # not 0.90
    assert result.field_confidence["items.0.description"] == 0.80
    assert result.outcome == Outcome.SUCCESS


def test_low_ocr_word_confidence_flags_the_field_for_review(run):
    words = {"INV-1": 41.0, "ABC": 96.0, "Supplies": 95.0}

    result = run(llm=StubModel(matching_document()), ocr_words=words)

    assert result.field_confidence["header.number"] == 0.40
    assert "OCR_UNCERTAIN:header.number" in result.warnings
    assert "OCR_UNCERTAIN" in result.extraction.review_reasons
    assert result.extraction.review_required is True


def test_ocr_uncertainty_requires_review_but_does_not_change_the_outcome(run):
    """Completeness (outcome) and 'should a human look' (review) are separate."""

    result = run(llm=StubModel(matching_document()), ocr_words={"INV-1": 30.0})

    assert result.outcome == Outcome.SUCCESS
    assert result.extraction.review_required is True


def test_confident_ocr_words_raise_no_flag(run):
    words = {"INV-1": 96.0, "ABC": 95.0, "Supplies": 97.0, "EGP": 99.0}

    result = run(llm=StubModel(matching_document()), ocr_words=words)

    assert not any(w.startswith("OCR_UNCERTAIN") for w in result.warnings)
    assert result.extraction.review_required is False


def test_unknown_ocr_words_are_not_guessed_about(run):
    result = run(llm=StubModel(matching_document()), ocr_words={"unrelated": 10.0})

    assert not any(w.startswith("OCR_UNCERTAIN") for w in result.warnings)


def test_embedded_text_documents_get_no_ocr_adjustments(run):
    result = run(llm=StubModel(matching_document()), ocr_words=None)

    assert result.field_confidence["header.number"] == 0.90


def test_ocr_confidence_settles_a_conflict_for_the_confidently_read_value(run):
    """Regression (live run): the rules kept a stray OCR digit, 'Acme Ltd 0'."""

    text = INVOICE_TEXT.replace("Supplier: ABC Supplies", "Supplier: ABC Supplies 0")
    llm = StubModel(matching_document(
        supplier_name=field("ABC Supplies", "Supplier: ABC Supplies"),
    ))
    words = {"ABC": 95.0, "Supplies": 93.0, "0": 22.0, "INV-1": 96.0}

    result = run(text, llm=llm, ocr_words=words)

    assert result.header.supplier_name == "ABC Supplies"
    assert "FIELD_CONFLICT_RESOLVED:header.supplier_name:GEMINI:OCR_CONFIDENCE" in result.warnings
    assert result.extraction.field_sources["header.supplier_name"] == FieldSource.CONFLICT_RESOLVED_GEMINI
    assert result.outcome == Outcome.SUCCESS


def test_ocr_confidence_does_not_settle_when_both_values_look_equally_sure(run):
    text = INVOICE_TEXT + "Reference: INV-7\n"
    llm = StubModel(matching_document(number=field("INV-7", "Reference: INV-7")))
    words = {"INV-1": 95.0, "INV-7": 94.0}

    result = run(text, llm=llm, ocr_words=words)

    assert "FIELD_CONFLICT:header.number" in result.warnings
    assert result.header.number == "INV-1"


def test_ocr_confidence_never_settles_a_conflict_without_word_data(run):
    text = INVOICE_TEXT + "Reference: INV-7\n"
    llm = StubModel(matching_document(number=field("INV-7", "Reference: INV-7")))

    result = run(text, llm=llm, ocr_words={})

    assert "FIELD_CONFLICT:header.number" in result.warnings


# ----------------------------------------------------------------------
# Backward compatibility
# ----------------------------------------------------------------------

def test_result_without_gemini_has_the_original_fields_unchanged(run):
    result = run(mode="rules_only")

    dumped = result.model_dump()

    for name in ("document_type", "header", "items", "field_confidence",
                 "ocr_text", "outcome", "warnings"):
        assert name in dumped
    assert dumped["header"]["number"] == "INV-1"
    assert dumped["items"][0]["line_no"] == 1


def test_internal_merge_data_is_not_part_of_the_public_json(run):
    result = run(llm=StubModel(matching_document()))

    dumped = result.model_dump()

    assert "llm_items" not in dumped
    assert "pending_conflicts" not in dumped
    assert set(dumped) == {
        "document_type", "header", "items", "field_confidence", "ocr_text",
        "outcome", "warnings", "extraction",
    }


def test_older_callers_can_still_use_two_arguments(monkeypatch):
    """process_document(path, type) works exactly as before the hybrid work."""

    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")
    monkeypatch.setattr(
        "ai.pipeline.extract_document_text",
        lambda path: SimpleNamespace(text=INVOICE_TEXT),
    )

    result = process_document("doc.pdf", "INVOICE")

    assert result.outcome == Outcome.SUCCESS
    assert result.extraction.mode == ExtractionMode.RULES_ONLY


def test_result_round_trips_through_json_validation(run):
    from ai.schemas import ExtractionResult

    result = run(llm=StubModel(matching_document()))

    assert ExtractionResult.model_validate_json(result.model_dump_json()) == result
