
"""Pipeline-level validation: arithmetic cross-checks and honest outcomes.

Runs the real header rules and line-item extraction with the LLM disabled.
Only the PDF/OCR reading stage is replaced by predefined text.
"""

from types import SimpleNamespace

import pytest

from ai.pipeline import process_document
from ai.schemas import Outcome


@pytest.fixture
def run_document(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")

    def run(text, document_type="INVOICE"):
        monkeypatch.setattr(
            "ai.pipeline.extract_document_text",
            lambda path: SimpleNamespace(text=text),
        )

        return process_document("test.pdf", document_type)

    return run


HEADER = """Invoice No: INV-1
Supplier: ABC Supplies
Invoice Date: 20/10/2026
Currency: EUR
"""


def document(body):
    return HEADER + "Description Qty Unit Price Line Total\n" + body


# ----------------------------------------------------------------------
# Consistent documents stay SUCCESS and gain no warnings
# ----------------------------------------------------------------------

def test_discount_invoice_with_consistent_arithmetic_succeeds(run_document):
    result = run_document(document(
        "Desk Lamp 2 45.00 90.00\n"
        "Notebook Pack 4 12.50 50.00\n"
        "USB Cable 5 8.00 40.00\n"
        "Subtotal: 180.00\nDiscount: 20.00\nVAT: 16.00\nAmount Due: 176.00\n"
    ))

    assert result.outcome == Outcome.SUCCESS
    assert result.warnings == []
    assert result.header.subtotal == "180.00"
    assert result.header.discount_amount == "20.00"
    assert result.header.tax_amount == "16.00"
    assert result.header.total_amount == "176.00"


def test_european_invoice_succeeds_with_correct_values(run_document):
    result = run_document(document(
        "Filter Assembly 3 250,00 750,00\n"
        "Coupling Set 2 242,25 484,50\n"
        "Subtotal: 1.234,50\nVAT: 246,90\nGrand Total: 1.481,40\n"
    ))

    assert result.outcome == Outcome.SUCCESS
    assert [(i.unit_price, i.line_total) for i in result.items] == [
        ("250.00", "750.00"), ("242.25", "484.50"),
    ]
    assert result.header.subtotal == "1234.50"
    assert result.header.total_amount == "1481.40"


def test_tax_inclusive_total_is_not_flagged(run_document):
    """Total equal to subtotal - discount is a valid tax-inclusive total."""

    result = run_document(document(
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nVAT: 20.00\nTotal: 100.00\n"
    ))

    assert "HEADER_TOTAL_MISMATCH" not in result.warnings
    assert result.outcome == Outcome.SUCCESS


# ----------------------------------------------------------------------
# Cross-checks
# ----------------------------------------------------------------------

def test_rows_that_do_not_sum_to_the_subtotal_prevent_success(run_document):
    """Regression: a dropped or mis-scaled row used to still give SUCCESS."""

    result = run_document(document(
        "Filter Assembly 3 250,00 750,00\n"
        "Subtotal: 1.234,50\nVAT: 246,90\nGrand Total: 1.481,40\n"
    ))

    assert "ITEMS_SUBTOTAL_MISMATCH" in result.warnings
    assert result.outcome == Outcome.PARTIAL
    assert len(result.items) == 1


def test_header_total_not_matching_arithmetic_prevents_success(run_document):
    result = run_document(document(
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nVAT: 10.00\nTotal: 150.00\n"
    ))

    assert "HEADER_TOTAL_MISMATCH" in result.warnings
    assert result.outcome == Outcome.PARTIAL


def test_discount_is_part_of_the_total_arithmetic(run_document):
    consistent = run_document(document(
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nDiscount: 10.00\nTax: 9.00\nTotal: 99.00\n"
    ))
    ignoring_discount = run_document(document(
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nDiscount: 10.00\nTax: 9.00\nTotal: 109.00\n"
    ))

    assert "HEADER_TOTAL_MISMATCH" not in consistent.warnings
    assert "HEADER_TOTAL_MISMATCH" in ignoring_discount.warnings


def test_subtotal_mistaken_for_total_is_flagged(run_document):
    result = run_document(document(
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nTax: 10.00\nTotal: 55.00\n"
    ))

    assert "HEADER_TOTAL_MISMATCH" in result.warnings


def test_one_cent_rounding_is_tolerated(run_document):
    result = run_document(document(
        "Cable 3 3.33 9.99\nSubtotal: 10.00\nTax: 1.00\nTotal: 11.00\n"
    ))

    assert "ITEMS_SUBTOTAL_MISMATCH" not in result.warnings


def test_without_subtotal_rows_are_checked_against_the_total(run_document):
    result = run_document(document("Cable 2 50.00 100.00\nTotal: 100.00\n"))

    assert result.warnings == []
    assert result.outcome == Outcome.SUCCESS


def test_without_subtotal_tax_and_discount_are_part_of_the_check(run_document):
    consistent = run_document(document(
        "Cable 2 50.00 100.00\nDiscount: 10.00\nTax: 9.00\nTotal: 99.00\n"
    ))

    assert consistent.warnings == []
    assert consistent.outcome == Outcome.SUCCESS


def test_dropped_row_without_subtotal_prevents_success(run_document):
    """Regression: with the subtotal unreadable a lost row still gave SUCCESS."""

    result = run_document(document(
        "Carton Box 10 15.00 150.00\nTax: 35.00\nTotal: 285.00\n"
    ))

    assert "ITEMS_TOTAL_MISMATCH" in result.warnings
    assert "ITEMS_SUBTOTAL_MISMATCH" not in result.warnings
    assert result.outcome == Outcome.PARTIAL


def test_subtotal_check_takes_precedence_over_total_check(run_document):
    result = run_document(document(
        "Cable 2 50.00 100.00\nSubtotal: 250.00\nTax: 25.00\nTotal: 275.00\n"
    ))

    assert "ITEMS_SUBTOTAL_MISMATCH" in result.warnings
    assert "ITEMS_TOTAL_MISMATCH" not in result.warnings


def test_nothing_is_guessed_when_there_is_no_total_or_subtotal(run_document):
    result = run_document(document("Cable 2 50.00 100.00\n"))

    assert not [w for w in result.warnings if w.endswith("_MISMATCH")]


def test_line_calculation_mismatch_still_prevents_success(run_document):
    result = run_document(document(
        "Laptop 2 1500.00 2800.00\nSubtotal: 2800.00\nTotal: 2800.00\n"
    ))

    assert "LINE_ITEM_CALCULATION_MISMATCH:1" in result.warnings
    assert result.outcome == Outcome.PARTIAL


# ----------------------------------------------------------------------
# Missing information is never reported as SUCCESS
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("removed_line", "field"),
    [
        ("Invoice No: INV-1\n", "number"),
        ("Supplier: ABC Supplies\n", "supplier_name"),
        ("Invoice Date: 20/10/2026\n", "date"),
        ("Currency: EUR\n", "currency"),
    ],
)
def test_missing_core_header_field_is_partial(run_document, removed_line, field):
    text = HEADER.replace(removed_line, "") + (
        "Description Qty Unit Price Line Total\n"
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nTotal: 100.00\n"
    )

    result = run_document(text)

    assert result.outcome == Outcome.PARTIAL
    assert getattr(result.header, field) is None
    assert f"MISSING:header.{field}" in result.warnings


def test_missing_total_is_partial(run_document):
    result = run_document(document("Cable 2 50.00 100.00\n"))

    assert result.outcome == Outcome.PARTIAL
    assert "MISSING:header.total_amount" in result.warnings


def test_header_without_items_is_partial(run_document):
    result = run_document(HEADER + "Total: 100.00\n")

    assert result.outcome == Outcome.PARTIAL
    assert result.items == []
    assert "LINE_ITEMS_NOT_FOUND" in result.warnings


def test_items_without_header_are_partial_not_failed(run_document):
    result = run_document(
        "Description Qty Unit Price Line Total\nCable 2 50.00 100.00\n"
    )

    assert result.outcome == Outcome.PARTIAL
    assert len(result.items) == 1


def test_unrecognized_document_fails(run_document):
    result = run_document("Dear customer, thank you for your order.")

    assert result.outcome == Outcome.FAILED
    assert result.items == []


def test_due_date_alone_does_not_satisfy_the_date_field(run_document):
    text = (
        "Invoice No: INV-1\nSupplier: ABC Supplies\nDue Date: 03/11/2026\n"
        "Currency: EUR\nDescription Qty Unit Price Line Total\n"
        "Cable 2 50.00 100.00\nSubtotal: 100.00\nTotal: 100.00\n"
    )

    result = run_document(text)

    assert result.header.date is None
    assert result.outcome == Outcome.PARTIAL


# ----------------------------------------------------------------------
# Purchase orders
# ----------------------------------------------------------------------

def test_purchase_order_with_discount_and_delivery_date(run_document):
    text = """PURCHASE ORDER
PO Reference: PO-DISC-003
Supplier: Apex Industrial
Order Date: 22/10/2026
Delivery Date: 03/11/2026
Currency: USD
Description Qty Unit Price Line Total
Safety Helmet 12 8.00 96.00
Work Gloves 20 3.50 70.00
Subtotal: 166.00
Discount: 16.00
Tax: 15.00
Total Amount: 165.00
"""

    result = run_document(text, "PO")

    assert result.outcome == Outcome.SUCCESS
    assert result.header.number == "PO-DISC-003"
    assert result.header.date == "2026-10-22"
    assert result.header.discount_amount == "16.00"
    assert result.header.total_amount == "165.00"
    assert [i.line_no for i in result.items] == [1, 2]
