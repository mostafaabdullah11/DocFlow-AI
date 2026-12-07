"""AI-01 M2-9 (conflicting values) and M2-10 (evidence-based confidence)."""

from types import SimpleNamespace

import pytest

from hybrid_helpers import StubModel, field, matching_document

from ai.confidence import (
    ITEM_DESCRIPTION_WRAPPED,
    ITEM_NUMBERS_CONSISTENT,
    ITEM_NUMBERS_INFERRED,
    RULES_NO_LABEL,
    RULES_STRONG_LABEL,
    RULES_WEAK_LABEL,
)
from ai.hybrid_extractor import process_text
from ai.pipeline import process_document
from ai.rules_extractor import (
    AGREE,
    LABEL,
    UNRESOLVED,
    extract_rule_candidates,
    extract_rule_fields,
)
from ai.schemas import DocumentType, FieldSource, Outcome

HEAD = "Invoice No: INV-1\nSupplier: ABC Supplies\nInvoice Date: 01/02/2026\nCurrency: USD\n"
TABLE = "Description Qty Unit Price Total\nCable 2 5.00 10.00\n"


def fields(text, document_type=DocumentType.INVOICE):
    return extract_rule_fields(text, document_type)


@pytest.fixture
def run(monkeypatch):
    def go(text, mode="rules_only", llm=None, used_ocr=False):
        monkeypatch.setattr(
            "ai.pipeline.extract_document_text",
            lambda path: SimpleNamespace(text=text, used_ocr=used_ocr),
        )
        return process_document("doc.pdf", "INVOICE", mode=mode, llm=llm)

    return go


# ----------------------------------------------------------------------
# M2-9: candidate detection, agreement, conflicts
# ----------------------------------------------------------------------

def test_repeated_equal_labels_with_equal_values_agree_silently():
    text = HEAD + "Total: 11.40\nTotal: 11.40\nInvoice No: INV-1\n"
    decided = fields(text)

    assert decided["total_amount"].resolution == AGREE
    assert decided["number"].resolution == AGREE
    result = process_text(text, "INVOICE", mode="rules_only")
    assert not [w for w in result.warnings if "CONFLICT" in w]


def test_conflicting_totals_are_never_silently_resolved():
    text = HEAD + "Total: 11.40\nTotal: 99.00\n"

    decided = fields(text)["total_amount"]
    result = process_text(text, "INVOICE", mode="rules_only")

    assert decided.resolution == UNRESOLVED
    assert decided.options == ("11.40", "99.00")
    assert "FIELD_CONFLICT:header.total_amount" in result.warnings
    assert result.field_confidence["header.total_amount"] == 0.40
    assert result.extraction.field_sources["header.total_amount"] == FieldSource.CONFLICT_RULES_KEPT
    assert "UNRESOLVED_CONFLICT" in result.extraction.review_reasons


@pytest.mark.parametrize(
    ("field_name", "lines"),
    [
        ("date", "Invoice Date: 05/03/2026\n"),
        ("number", "Invoice No: INV-2\n"),
        ("supplier_name", "Supplier: XYZ Trading\n"),
        ("currency", "Currency: EUR\n"),
    ],
)
def test_conflicting_header_values_require_review(run, field_name, lines):
    result = run(HEAD + lines + TABLE + "Subtotal: 10.00\nTotal: 10.00\n")

    assert f"FIELD_CONFLICT:header.{field_name}" in result.warnings
    assert result.outcome == Outcome.PARTIAL
    assert result.extraction.review_required


def test_a_more_specific_label_settles_the_conflict_visibly():
    text = HEAD + "Total: 11.40\nGrand Total: 99.00\nDate: 07/07/2026\n"
    decided = fields(text)

    assert decided["total_amount"].resolution == LABEL
    assert decided["total_amount"].value == "99.00"
    assert decided["date"].value == "2026-02-01"          # 'Invoice Date' beats 'Date'

    result = process_text(text, "INVOICE", mode="rules_only")
    assert "FIELD_CONFLICT_RESOLVED:header.total_amount:RULES:LABEL_SPECIFICITY" in result.warnings
    assert result.field_confidence["header.total_amount"] == 0.60
    assert result.extraction.field_sources["header.total_amount"] == FieldSource.CONFLICT_RESOLVED_RULES


def test_arithmetic_settles_a_conflict_between_two_equally_labelled_totals(run):
    text = HEAD + TABLE + "Subtotal: 10.00\nTax: 1.40\nTotal: 99.00\nTotal: 11.40\n"

    result = run(text)

    assert result.header.total_amount == "11.40"
    assert "FIELD_CONFLICT_RESOLVED:header.total_amount:RULES:ARITHMETIC" in result.warnings
    assert not any(w.startswith("FIELD_CONFLICT:") for w in result.warnings)
    assert result.outcome == Outcome.SUCCESS


def test_gemini_choosing_one_of_the_rules_candidates_settles_it():
    text = HEAD + "Total: 11.40\nTotal: 99.00\n"
    llm = StubModel(matching_document(
        number=field("INV-1", "Invoice No: INV-1"),
        supplier_name=field("ABC Supplies", "Supplier: ABC Supplies"),
        date=field("2026-02-01", "Invoice Date: 01/02/2026"),
        currency=field("USD", "Currency: USD"),
        subtotal=field(), tax_amount=field(),
        total_amount=field("99.00", "Total: 99.00"),
        items=[],
    ))

    result = process_text(text, "INVOICE", llm=llm, mode="hybrid")

    assert result.header.total_amount == "99.00"
    assert "FIELD_CONFLICT_RESOLVED:header.total_amount:GEMINI:CANDIDATE_MATCH" in result.warnings
    assert result.field_confidence["header.total_amount"] == 0.60


def test_continued_marker_on_a_repeated_supplier_is_not_a_conflict():
    decided = fields(HEAD + "Supplier: ABC Supplies (continued)\n")["supplier_name"]

    assert decided.resolution == AGREE and decided.value == "ABC Supplies"


def test_unlabelled_currency_codes_that_disagree_are_a_conflict():
    decided = fields("Invoice No: INV-1\nTotal: 100 USD\nBank charges in EUR\n")["currency"]

    assert decided.resolution == UNRESOLVED and decided.options == ("USD", "EUR")


def test_lowercase_words_are_never_read_as_currency_codes():
    assert "currency" not in fields("Invoice No: INV-1\nPlease try to pay on time\n")


def test_legacy_candidate_api_still_returns_value_and_evidence():
    value, evidence = extract_rule_candidates(HEAD, DocumentType.INVOICE)["number"]

    assert (value, evidence) == ("INV-1", "Invoice No: INV-1")


# ----------------------------------------------------------------------
# M2-10: evidence-based confidence
# ----------------------------------------------------------------------

def test_label_specificity_drives_rules_scores():
    decided = fields("Invoice Number: INV-1\nFrom: ABC\nDate: 01/02/2026\nTotal: 10.00 USD\n")

    assert decided["number"].strength == "STRONG"
    assert decided["supplier_name"].strength == "WEAK"
    assert decided["currency"].strength == "FALLBACK"

    result = process_text("Invoice Number: INV-1\nFrom: ABC\nDate: 01/02/2026\nTotal: 10.00 USD\n",
                          "INVOICE", mode="rules_only")
    scores = result.field_confidence

    assert scores["header.number"] == RULES_STRONG_LABEL
    assert scores["header.supplier_name"] == RULES_WEAK_LABEL
    assert scores["header.date"] == RULES_WEAK_LABEL
    assert scores["header.currency"] == RULES_NO_LABEL


def test_rules_only_scores_are_not_flat():
    result = process_text(HEAD + "Total: 10.00\n", "INVOICE", mode="rules_only")

    assert len(set(result.field_confidence.values())) > 1


def test_missing_fields_get_no_score(run):
    result = run("Invoice No: INV-1\n" + TABLE + "Total: 10.00\n")

    assert result.header.supplier_name is None
    assert "header.supplier_name" not in result.field_confidence
    assert "MISSING:header.supplier_name" in result.warnings


def test_arithmetic_confirmation_raises_a_generic_label_but_not_above_agreement(run):
    result = run(HEAD + TABLE + "Subtotal: 10.00\nTax: 1.40\nTotal: 11.40\n")

    assert result.field_confidence["header.total_amount"] == 0.85     # weak 0.70 -> confirmed
    assert result.field_confidence["header.subtotal"] == 0.90         # strong 0.85 -> confirmed
    assert max(result.field_confidence.values()) <= 0.90


def test_unconfirmed_amounts_keep_their_label_score(run):
    result = run(HEAD + "Total: 11.40\n")    # no rows, no subtotal: nothing to check against

    assert result.field_confidence["header.total_amount"] == RULES_WEAK_LABEL


def test_contradicting_amounts_are_capped_low(run):
    result = run(HEAD + TABLE + "Subtotal: 10.00\nTax: 1.40\nTotal: 50.00\n")

    assert "HEADER_TOTAL_MISMATCH" in result.warnings
    assert result.field_confidence["header.total_amount"] == 0.40


def test_ocr_text_caps_unconfirmed_values_at_0_80(run):
    result = run(HEAD + "Total: 11.40\n", used_ocr=True)

    assert result.field_confidence["header.number"] == 0.80
    assert all(score <= 0.80 for key, score in result.field_confidence.items()
               if key.startswith("header."))


def test_row_scores_reflect_row_evidence(run):
    text = HEAD + (
        "Description Qty Unit Price Total\n"
        "Heavy Duty Bracket 2 15.00 30.00\n"
        "with mounting kit\n"
        "Service fee 50.00 50.00\n"
        "Cable 2 5.00 10.00\n"
        "Subtotal: 90.00\nTotal: 90.00\n"
    )

    result = run(text)
    scores = result.field_confidence

    assert result.items[0].description == "Heavy Duty Bracket with mounting kit"
    assert scores["items.0.description"] == ITEM_DESCRIPTION_WRAPPED
    assert scores["items.0.line_total"] == ITEM_NUMBERS_CONSISTENT
    assert scores["items.1.line_total"] == ITEM_NUMBERS_INFERRED      # incomplete row
    assert "items.1.quantity" not in scores                           # missing: no score
    assert "LINE_ITEM_WRAPPED_DESCRIPTION:1" in result.warnings


def test_scores_stay_in_range_with_two_decimals(run):
    result = run(HEAD + TABLE + "Subtotal: 10.00\nTax: 1.40\nTotal: 11.40\n", used_ocr=True)

    for score in result.field_confidence.values():
        assert 0 <= score <= 1
        assert round(score, 2) == score


def test_a_clean_searchable_invoice_is_not_flagged_by_the_backend_threshold(run):
    """Backend validation (CONFIDENCE_THRESHOLD = 0.8, read-only reference)
    warns below 0.8. Specific labels and checked amounts reach it on their own
    evidence; a generic, unconfirmed label does not."""

    result = run(HEAD + TABLE + "Subtotal: 10.00\nTax: 1.40\nGrand Total: 11.40\n")

    assert all(score >= 0.8 for score in result.field_confidence.values())
    assert result.outcome == Outcome.SUCCESS and not result.extraction.review_required


# ----------------------------------------------------------------------
# Overconfidence regressions (AI-01 follow-up, stress evaluation)
# ----------------------------------------------------------------------

OCR_PAGE = HEAD + TABLE + "Subtotal: 10.00\nTax: 1.40\nGrand Total: 11.40\n"


@pytest.fixture
def run_ocr(monkeypatch):
    """Pipeline on OCR text with Tesseract word confidences in reading order."""

    from ai.ocr_engine import build_confidence_index

    def go(text, low=None):
        low = low or {}
        words = tuple((word, low.get(word, 96.0)) for word in text.split())
        monkeypatch.setattr(
            "ai.pipeline.extract_document_text",
            lambda path: SimpleNamespace(
                text=text, used_ocr=True, text_source="OCR", ocr_text=text,
                ocr_words=words, ocr_word_confidence=build_confidence_index(list(words)),
            ),
        )
        return process_document("doc.jpg", "INVOICE")

    return go


def test_confidently_read_ocr_text_keeps_its_score(run_ocr):
    result = run_ocr(OCR_PAGE)

    assert result.field_confidence["header.supplier_name"] == 0.80
    assert result.field_confidence["items.0.description"] == 0.80
    assert not result.extraction.review_required


def test_free_text_read_with_middling_ocr_confidence_drops_below_the_backend_threshold(run_ocr):
    """'PO-LO-007' for 'PO-LQ-007' (word confidence 77) and 'Deka' for 'Delta' (80)
    scored 0.80 on the stress set: exactly the Backend threshold, so unflagged."""

    result = run_ocr(OCR_PAGE, low={"INV-1": 77.0, "ABC": 80.0, "Cable": 84.0})

    for key in ("header.number", "header.supplier_name", "items.0.description"):
        assert result.field_confidence[key] == 0.70 < 0.8
        assert f"OCR_WEAK:{key}" in result.warnings
    assert "OCR_UNCERTAIN" in result.extraction.review_reasons


def test_middling_confidence_does_not_override_arithmetic_for_amounts(run_ocr):
    result = run_ocr(OCR_PAGE, low={"11.40": 78.0})

    assert result.field_confidence["header.total_amount"] >= 0.80   # confirmed by the amounts
    assert "OCR_WEAK:header.total_amount" not in result.warnings


def test_a_misread_judged_where_it_was_read_not_by_a_good_copy_elsewhere(run_ocr):
    """The supplier's words also appear confidently in a footer; the copy the
    value was read from is weak. Only the place it was read counts."""

    text = OCR_PAGE.replace("Supplier: ABC Supplies", "Supplier: ABC Supp1ies") + "ABC Supplies\n"
    result = run_ocr(text, low={"Supp1ies": 74.0})

    assert result.header.supplier_name == "ABC Supp1ies"
    assert result.field_confidence["header.supplier_name"] == 0.70


def test_an_unread_line_inside_the_table_flags_its_neighbours(run):
    """'Food Grade Container' + an unreadable wrapped '500m)': the description
    looked complete and scored 0.80 although its second line was lost."""

    text = HEAD + (
        "Description Qty Unit Price Total\n"
        "Food Grade Container 2 5.00 10.00\n"
        "500m) 0\n"
        "Kraft Paper Bag 4 2.50 10.00\n"
        "Steel Tray 1 5.00 5.00\n"
        "Subtotal: 25.00\nTotal: 25.00\n"
    )

    result = run(text)
    scores = result.field_confidence

    assert [item.description for item in result.items] == [
        "Food Grade Container", "Kraft Paper Bag", "Steel Tray"]
    assert scores["items.0.description"] == scores["items.1.description"] == 0.70
    assert scores["items.2.description"] == 0.80
    assert "LINE_ITEM_UNREAD_NEIGHBOUR:1" in result.warnings
    assert "INCOMPLETE_LINE_ITEM" in result.extraction.review_reasons


def test_scan_noise_lines_inside_a_table_flag_nothing(run):
    text = HEAD + TABLE + ": ; . _\n" + "Subtotal: 10.00\nTotal: 10.00\n"

    result = run(text)

    assert not any(w.startswith("LINE_ITEM_UNREAD_NEIGHBOUR") for w in result.warnings)
