"""AI-01 M2-3: line-item layouts the first parser dropped or misread.

Rows are kept in document order, values are never invented, and every row
that is incomplete, inferred or joined from several lines is flagged.
"""

from types import SimpleNamespace

import pytest

from ai.line_items_extractor import (
    extract_line_items,
    extract_line_items_detailed,
    parse_heading,
)
from ai.pipeline import process_document
from ai.schemas import Outcome


def rows(text):
    return [(i.description, i.quantity, i.unit_price, i.line_total)
            for i in extract_line_items(text)]


# ----------------------------------------------------------------------
# Column order from the heading
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("heading", "row"),
    [
        ("Qty Description Unit Price Total", "2 Keyboard 50.00 100.00"),
        ("Description Unit Price Qty Total", "Keyboard 50.00 2 100.00"),
        ("Description Qty Unit Price Total", "Keyboard 2 50.00 100.00"),
        ("Description Price Qty Amount", "Keyboard 50.00 2 100.00"),
        ("# Description Qty Price Total", "1 Keyboard 2 50.00 100.00"),
        ("Item Code Description Qty Unit Price Line Total", "KB-100 Keyboard 2 50.00 100.00"),
    ],
)
def test_column_order_is_taken_from_the_heading(heading, row):
    assert rows(f"{heading}\n{row}\nSubtotal: 100.00\n") == [("Keyboard", "2", "50.00", "100.00")]


def test_heading_detection_and_order():
    assert parse_heading("Qty Description Unit Price Total") == (
        "quantity", "description", "unit_price", "line_total")
    assert parse_heading("Thank you for your business") is None
    assert parse_heading("Please state quantity and price in total, thank you") is None
    assert parse_heading("Description 2 50.00 100.00") is None


@pytest.mark.parametrize(
    ("heading", "kinds"),
    [
        ("Item Description oty unit Price Line Total",
         ("description", "quantity", "unit_price", "line_total")),
        ('Description unit Price ay" Total',
         ("description", "unit_price", "quantity", "line_total")),
    ],
)
def test_an_ocr_damaged_column_name_is_recovered_in_place(heading, kinds):
    assert parse_heading(heading) == kinds


# ----------------------------------------------------------------------
# Missing values: kept, never invented, flagged
# ----------------------------------------------------------------------

def test_missing_quantity_is_none_not_guessed():
    items = extract_line_items(
        "Description Qty Unit Price Total\nService fee 50.00 50.00\nWidget 1 5.00 5.00\n"
    )

    assert [(i.description, i.quantity, i.unit_price, i.line_total) for i in items] == [
        ("Service fee", None, "50.00", "50.00"), ("Widget", "1", "5.00", "5.00")]
    assert items[0].missing == ("quantity",)
    assert items[0].calculation_matches is False


def test_missing_unit_price_is_none_not_computed():
    assert rows("Description Qty Unit Price Total\nWidget 2 10.00\n") == [
        ("Widget", "2", None, "10.00")]


def test_explicit_empty_cells_are_honoured():
    assert rows("Description Qty Unit Price Total\nConsulting - - 500.00\n") == [
        ("Consulting", None, None, "500.00")]


def test_text_with_a_stray_number_is_not_a_row():
    items = extract_line_items(
        "Description Qty Unit Price Total\nBolt Kit 2 3.00 6.00\nsize M8 x 40\n"
    )

    assert len(items) == 1
    assert items[0].description == "Bolt Kit size M8 x 40"     # a wrapped line, flagged
    assert items[0].wrapped is True


def test_rows_with_non_positive_quantity_are_reported_not_silently_dropped():
    result = extract_line_items_detailed(
        "Description Qty Unit Price Total\nSample 0 5.00 0.00\nCable 2 5.00 10.00\n"
    )

    assert [i.description for i in result.items] == ["Cable"]
    assert result.warnings == ["LINE_ITEM_SKIPPED:NON_POSITIVE_QUANTITY"]


# ----------------------------------------------------------------------
# Wrapped descriptions
# ----------------------------------------------------------------------

def test_description_wrapped_below_its_row():
    items = extract_line_items(
        "Description Qty Unit Price Total\n"
        "Industrial Steel Bracket 2 15.00 30.00\n(galvanised, 40mm)\n"
        "Widget 1 5.00 5.00\nSubtotal: 35.00\n"
    )

    assert items[0].description == "Industrial Steel Bracket (galvanised, 40mm)"
    assert items[0].wrapped and not items[1].wrapped
    assert items[0].evidence.splitlines() == [
        "Industrial Steel Bracket 2 15.00 30.00", "(galvanised, 40mm)"]


def test_description_wrapped_above_its_numbers():
    assert rows(
        "Description Qty Unit Price Total\n"
        "Ergonomic Office\nChair 2 120.00 240.00\n"
        "Monitor\nStand 3 25.00 75.00\nSubtotal: 315.00\n"
    ) == [("Ergonomic Office Chair", "2", "120.00", "240.00"),
          ("Monitor Stand", "3", "25.00", "75.00")]


def test_lowercase_continuation_beats_a_lowercase_ocr_row_start():
    assert rows(
        "Description Qty Unit Price Total\n"
        "Heavy Duty Shelf Bracket 4 18.50 74.00\nwith Mounting Screws\n"
        "cordless Drill 2 64.00 128.00\nPack\n"
        "Subtotal: 202.00\n"
    ) == [("Heavy Duty Shelf Bracket with Mounting Screws", "4", "18.50", "74.00"),
          ("cordless Drill Pack", "2", "64.00", "128.00")]


def test_page_furniture_is_never_part_of_a_description():
    text = (
        "Description Qty Unit Price Total\n"
        "Keyboard 2 35.00 70.00\n"
        "Page 1 of 2\n"
        "INVOICE (continued)\n"
        "Invoice No: INV-8 (continued)\n"
        "PURCHASE ORDER\n"
        "Description Qty Unit Price Total\n"
        "Webcam 2 40.00 80.00\n"
        "Subtotal: 150.00\n"
    )

    items = extract_line_items(text)

    assert [i.description for i in items] == ["Keyboard", "Webcam"]
    assert not any(i.wrapped for i in items)


def test_a_table_continuing_without_a_repeated_heading_is_still_read():
    text = ("Description Qty Unit Price Total\nKeyboard 2 35.00 70.00\n\nPage 1 of 2\n"
            "INVOICE (continued)\nInvoice No: INV-8 (continued)\n"
            "Webcam 2 40.00 80.00\nSubtotal: 150.00\n")

    assert [i.description for i in extract_line_items(text)] == ["Keyboard", "Webcam"]


def test_no_duplicates_and_document_order_across_pages():
    text = ("Description Qty Unit Price Total\nA 1 1.00 1.00\nB 1 2.00 2.00\n\nPage 1 of 2\n"
            "Description Qty Unit Price Total\nC 1 3.00 3.00\nB 1 2.00 2.00\nSubtotal: 8.00\n")

    assert [i.description for i in extract_line_items(text)] == ["A", "B", "C", "B"]


# ----------------------------------------------------------------------
# OCR artefacts inside rows
# ----------------------------------------------------------------------

def test_misread_digit_cell_is_flagged_unreadable():
    item = extract_line_items(
        "Description Qty Unit Price Line Total\nCarton Box io 15.00 150.00\n")[0]

    assert (item.description, item.quantity, item.unreadable) == ("Carton Box", None, ("quantity",))


def test_a_lone_lowercase_letter_in_a_numeric_slot_is_an_unreadable_cell():
    """Degraded JPG: Tesseract read the quantity '2' as 'a' (word confidence 96).
    The letter is the unreadable cell, not part of the description, and the
    quantity is left empty for review rather than guessed from the amounts."""

    items = extract_line_items(
        "Item Description Qty Unit Price Line Total\n"
        '" cordless Drill Battery a . 64.00 128.00\n'
        "Pack\n"
        "Bolt Set B 2 4.00 8.00\n")

    assert (items[0].description, items[0].quantity) == ("cordless Drill Battery Pack", None)
    assert items[0].unreadable == ("quantity",) and items[0].missing == ("quantity",)
    assert (items[1].description, items[1].quantity) == ("Bolt Set B", "2")   # upper case: text


def test_a_misread_cell_with_glued_punctuation_is_still_unreadable():
    item = extract_line_items(
        "Description Qty Unit Price Line Total\nA4 Copy Paper i) 4.50 22.50\n")[0]

    assert (item.description, item.quantity, item.unreadable) == (
        "A4 Copy Paper", None, ("quantity",))


def test_bracketed_text_in_a_description_is_not_taken_for_a_cell():
    assert rows("Description Qty Unit Price Line Total\nPoster (A2) 3 3.00 9.00\n") == [
        ("Poster (A2)", "3", "3.00", "9.00")]


def test_a_speck_read_as_a_digit_after_the_last_cell_is_dropped_when_arithmetic_says_so():
    """Tilted scan: 'Carton Box 10 15.00 150.00 7.' shifted every cell one
    column left (quantity 15.00, line total 7.00)."""

    assert rows("Description Qty Unit Price Line Total\n"
                "Carton Box 10 15.00 150.00 7.\n"
                "Packing Tape 4 25.00 100.00\n") == [
        ("Carton Box", "10", "15.00", "150.00"), ("Packing Tape", "4", "25.00", "100.00")]


def test_a_trailing_number_is_kept_when_dropping_it_does_not_make_the_row_add_up():
    # 'Total' column holds 7 here; without it the row would not add up either.
    items = extract_line_items("Description Qty Unit Price Line Total\nWidget 2 5.00 13.00 7\n")

    assert items[0].calculation_matches is False      # flagged, not silently 'repaired'


def test_space_after_the_decimal_mark_is_rejoined():
    assert rows("Description Unit Price Qty Total\npH Meter : 215,00 4 860, 00\n") == [
        ("pH Meter", "4", "215.00", "860.00")]


def test_speck_after_the_last_cell_is_ignored():
    assert rows("Description Qty Unit Price Line Total\nCarton Box 10 15.00 150.00 a\n"
                "Packing Tape 4 25.00 100.00\n") == [
        ("Carton Box", "10", "15.00", "150.00"), ("Packing Tape", "4", "25.00", "100.00")]


def test_summary_lines_end_the_table_even_with_numbers():
    assert rows("Description Qty Amount\nConsulting 10 500.00\nTotal 10 500.00\n"
                "Invoice Total: 500.00\n") == [("Consulting", "10", None, "500.00")]


# ----------------------------------------------------------------------
# Through the pipeline: warnings, outcome, review
# ----------------------------------------------------------------------

@pytest.fixture
def run(monkeypatch):
    def go(text):
        monkeypatch.setattr("ai.pipeline.extract_document_text",
                            lambda path: SimpleNamespace(text=text, used_ocr=False))
        return process_document("doc.pdf", "INVOICE")
    return go


HEADER = "Invoice No: INV-1\nSupplier: ABC\nInvoice Date: 01/02/2026\nCurrency: USD\n"


def test_incomplete_row_is_partial_and_reviewed(run):
    result = run(HEADER + "Description Qty Unit Price Total\nWidget 2 10.00\n"
                 "Subtotal: 10.00\nTotal: 10.00\n")

    assert result.items[0].unit_price is None
    assert "LINE_ITEM_INCOMPLETE:1" in result.warnings
    assert "MISSING:items.0.unit_price" in result.warnings
    assert result.outcome == Outcome.PARTIAL
    assert "INCOMPLETE_LINE_ITEM" in result.extraction.review_reasons


def test_unreadable_cell_is_reported(run):
    result = run(HEADER + "Description Qty Unit Price Line Total\nCarton Box io 15.00 150.00\n"
                 "Subtotal: 150.00\nTotal: 150.00\n")

    assert "LINE_ITEM_UNREADABLE_CELL:1:quantity" in result.warnings


def test_wrapped_description_is_warned_but_does_not_block_success(run):
    result = run(HEADER + "Description Qty Unit Price Total\nSteel Bracket 2 15.00 30.00\n"
                 "with mounting kit\nSubtotal: 30.00\nTotal: 30.00\n")

    assert result.items[0].description == "Steel Bracket with mounting kit"
    assert "LINE_ITEM_WRAPPED_DESCRIPTION:1" in result.warnings
    assert result.outcome == Outcome.SUCCESS


def test_arithmetic_validation_is_preserved(run):
    result = run(HEADER + "Description Qty Unit Price Total\nCable 2 5.00 11.00\n"
                 "Subtotal: 11.00\nTotal: 11.00\n")

    assert "LINE_ITEM_CALCULATION_MISMATCH:1" in result.warnings
    assert result.field_confidence["items.0.line_total"] == 0.40
    assert result.outcome == Outcome.PARTIAL
