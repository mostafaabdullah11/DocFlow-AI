
"""Heuristic confidence and review policy (ai.confidence).

Every score is a ranking signal, not a calibrated probability; these tests pin
the ordering and the caps, not any claim about real-world error rates.
"""

import pytest

from ai import confidence
from ai.confidence import (
    CAP_CONTRADICTION,
    LOW_CONFIDENCE,
    OCR_AGREEMENT_CAP,
    OCR_WORD_CONFIDENCE_THRESHOLD,
    apply_amount_caps,
    cap_ocr_agreement,
    review_reasons,
)
from ai.hybrid_merge import (
    CONF_AGREE,
    CONF_CONFLICT,
    CONF_GEMINI_ONLY,
    CONF_RESOLVED,
    CONF_RULES_ALONE,
    CONF_RULES_UNCONFIRMED,
)
from ai.ocr_engine import build_confidence_index, field_ocr_confidence, sequence_ocr_confidence
from ai.schemas import ExecutionStatus, Outcome


# ----------------------------------------------------------------------
# Ordering of the heuristic scores
# ----------------------------------------------------------------------

def test_scores_are_ordered_by_strength_of_evidence():
    assert (
        CONF_AGREE > CONF_RULES_ALONE > CONF_RULES_UNCONFIRMED
        > CONF_GEMINI_ONLY > CONF_RESOLVED > CONF_CONFLICT
    )


def test_every_score_is_a_valid_field_confidence():
    for score in (CONF_AGREE, CONF_RULES_ALONE, CONF_RULES_UNCONFIRMED,
                  CONF_GEMINI_ONLY, CONF_RESOLVED, CONF_CONFLICT, OCR_AGREEMENT_CAP):
        assert 0 <= score <= 1


def test_the_module_states_that_scores_are_not_probabilities():
    assert "not a" in confidence.__doc__.lower() and "probabilit" in confidence.__doc__.lower()
    assert "calibrated" in confidence.__doc__.lower()


# ----------------------------------------------------------------------
# Caps
# ----------------------------------------------------------------------

def test_ocr_agreement_is_capped_below_text_layer_agreement():
    scores = {"header.number": CONF_AGREE, "header.date": 0.60}

    cap_ocr_agreement(scores, ["header.number", "header.date"])

    assert scores["header.number"] == OCR_AGREEMENT_CAP < CONF_AGREE
    assert scores["header.date"] == 0.60            # a cap never raises a score


def test_header_total_mismatch_caps_every_amount_field():
    scores = {
        "header.subtotal": 0.90, "header.tax_amount": 0.90,
        "header.discount_amount": 0.90, "header.total_amount": 0.90,
        "header.number": 0.90,
    }

    apply_amount_caps(scores, ["HEADER_TOTAL_MISMATCH"])

    for name in ("subtotal", "tax_amount", "discount_amount", "total_amount"):
        assert scores[f"header.{name}"] == CAP_CONTRADICTION
    assert scores["header.number"] == 0.90


def test_items_subtotal_mismatch_caps_the_subtotal_and_row_totals():
    scores = {
        "header.subtotal": 0.90, "header.total_amount": 0.90,
        "items.0.line_total": 0.90, "items.1.line_total": 0.90,
        "items.0.description": 0.90,
    }

    apply_amount_caps(scores, ["ITEMS_SUBTOTAL_MISMATCH"])

    assert scores["header.subtotal"] == CAP_CONTRADICTION
    assert scores["items.0.line_total"] == CAP_CONTRADICTION
    assert scores["items.1.line_total"] == CAP_CONTRADICTION
    assert scores["header.total_amount"] == 0.90
    assert scores["items.0.description"] == 0.90


def test_no_mismatch_means_no_cap():
    scores = {"header.subtotal": 0.90}

    apply_amount_caps(scores, [])

    assert scores == {"header.subtotal": 0.90}


# ----------------------------------------------------------------------
# Review reasons
# ----------------------------------------------------------------------

def reasons(warnings=(), scores=None, outcome=Outcome.SUCCESS, execution=ExecutionStatus.HYBRID_COMPLETED):
    return review_reasons(
        outcome=outcome, warnings=list(warnings), scores=scores or {}, execution=execution,
    )


def test_a_clean_hybrid_result_needs_no_review():
    assert reasons(scores={"header.number": CONF_AGREE}) == []


def test_a_clean_rules_only_result_needs_no_review():
    assert reasons(execution=ExecutionStatus.RULES_ONLY, scores={"header.number": 0.75}) == []


def test_degraded_hybrid_needs_review():
    assert reasons(execution=ExecutionStatus.HYBRID_DEGRADED) == ["GEMINI_UNAVAILABLE"]


@pytest.mark.parametrize(
    ("warning", "reason"),
    [
        ("FIELD_CONFLICT:header.number", "UNRESOLVED_CONFLICT"),
        ("FIELD_CONFLICT:items.0.quantity", "UNRESOLVED_CONFLICT"),
        ("ITEMS_SUBTOTAL_MISMATCH", "AMOUNT_MISMATCH"),
        ("ITEMS_TOTAL_MISMATCH", "AMOUNT_MISMATCH"),
        ("HEADER_TOTAL_MISMATCH", "AMOUNT_MISMATCH"),
        ("LINE_ITEM_CALCULATION_MISMATCH:2", "AMOUNT_MISMATCH"),
        ("MISSING:header.date", "MISSING_CORE_FIELD"),
        ("LINE_ITEMS_NOT_FOUND", "NO_LINE_ITEMS"),
        ("DOCUMENT_TYPE_MISMATCH", "DOCUMENT_TYPE_MISMATCH"),
        ("HEADER_VALIDATION_FAILED", "HEADER_VALIDATION_FAILED"),
        ("OCR_UNCERTAIN:header.number", "OCR_UNCERTAIN"),
        ("OCR_LOW_CONFIDENCE", "OCR_UNCERTAIN"),
    ],
)
def test_each_warning_maps_to_a_review_reason(warning, reason):
    assert reason in reasons(warnings=[warning])


def test_resolved_conflicts_do_not_by_themselves_require_review():
    assert reasons(warnings=["FIELD_CONFLICT_RESOLVED:header.total_amount:GEMINI:ARITHMETIC"]) == []


def test_ungrounded_or_wrong_label_candidates_alone_do_not_require_review():
    """A rejected Gemini candidate is noise; the accepted value stands."""

    assert reasons(warnings=["LLM_UNGROUNDED:header.number", "LLM_WRONG_LABEL:header.date"]) == []


def test_low_field_confidence_requires_review():
    assert LOW_CONFIDENCE == 0.5
    assert "LOW_CONFIDENCE" in reasons(scores={"header.number": 0.49})
    assert "LOW_CONFIDENCE" not in reasons(scores={"header.number": 0.50})


def test_a_failed_extraction_requires_review():
    assert "NO_USABLE_DATA" in reasons(outcome=Outcome.FAILED)


def test_reasons_are_listed_once_each():
    result = reasons(warnings=["FIELD_CONFLICT:header.a", "FIELD_CONFLICT:header.b"])

    assert result.count("UNRESOLVED_CONFLICT") == 1


# ----------------------------------------------------------------------
# OCR word confidence helpers
# ----------------------------------------------------------------------

def test_confidence_index_keeps_the_best_occurrence():
    index = build_confidence_index([("250.00", 31.0), ("250.00", 96.0), ("Box", 90.0)])

    assert index["250.00"] == 96.0
    assert index["Box"] == 90.0


def test_confidence_index_also_finds_amounts_by_their_canonical_form():
    index = build_confidence_index([("1.234,50", 88.0), ("18/10/2026", 91.0)])

    assert index["1234.50"] == 88.0
    assert index["2026-10-18"] == 91.0


def test_field_confidence_is_the_weakest_word_of_the_value():
    index = {"Al": 95.0, "Noor": 94.0, "Electronics": 93.0, "0": 22.0}

    assert field_ocr_confidence("Al Noor Electronics", index) == 93.0
    assert field_ocr_confidence("Al Noor Electronics 0", index) == 22.0


def test_field_confidence_prefers_the_whole_value_as_one_word():
    assert field_ocr_confidence("INV-SCAN-007", {"INV-SCAN-007": 91.0, "INV": 20.0}) == 91.0


def test_field_confidence_is_unknown_for_values_not_on_the_page():
    assert field_ocr_confidence("INV-9", {"INV-1": 95.0}) is None


def test_threshold_is_a_documented_constant():
    assert 0 < OCR_WORD_CONFIDENCE_THRESHOLD < 100


# Words of a degraded JPG row as Tesseract returned them (reading order).
ROW_WORDS = [
    ('"', 0.0), ("cordless", 85.0), ("Drill", 96.0), ("Battery", 96.0), ("a", 96.0),
    (".", 0.0), ("64.00", 90.0), ("128.00", 96.0), ("Pack", 96.0),
    ("Kit", 90.0), ("(50", 96.0), ("pes)", 75.0), ("a", 12.0),
]


def test_sequence_confidence_is_the_weakest_word_where_the_value_was_read():
    # 'Pack' continues the description after the row's numbers (wrapped cell).
    assert sequence_ocr_confidence("cordless Drill Battery Pack", ROW_WORDS) == 85.0
    assert sequence_ocr_confidence("Kit (50 pes)", ROW_WORDS) == 75.0   # edge punctuation ignored


def test_sequence_confidence_uses_the_best_occurrence_of_the_whole_value():
    assert sequence_ocr_confidence("a", ROW_WORDS) == 96.0


def test_sequence_confidence_is_unknown_when_the_value_is_not_read_in_order():
    assert sequence_ocr_confidence("Drill cordless", ROW_WORDS) is None
    assert sequence_ocr_confidence("Hammer", ROW_WORDS) is None
    assert sequence_ocr_confidence("", ROW_WORDS) is None
