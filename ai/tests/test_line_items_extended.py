
"""Extended tests for rule-based line-item extraction.

Covers European number formats, tables that continue across pages, tables
drawn with real column coordinates, descriptions, table end detection and
tolerance for scan noise inside rows.
"""

import pymupdf
import pytest

from ai.line_items_extractor import extract_line_items
from ai.text_extraction import extract_document_text


def rows(items):
    """(description, quantity, unit_price, line_total) for each item."""

    return [
        (i.description, i.quantity, i.unit_price, i.line_total)
        for i in items
    ]


# ----------------------------------------------------------------------
# European and mixed number formats
# ----------------------------------------------------------------------

def test_european_decimal_comma_rows():
    """Regression: '250,00' used to become 25000.00 (commas were dropped)."""

    text = """
Description Qty Unit Price Line Total
Filter Assembly 3 250,00 750,00
Coupling Set 2 242,25 484,50
Subtotal: 1.234,50
"""

    items = extract_line_items(text)

    assert rows(items) == [
        ("Filter Assembly", "3", "250.00", "750.00"),
        ("Coupling Set", "2", "242.25", "484.50"),
    ]
    assert all(item.calculation_matches for item in items)


def test_european_thousands_separator_rows():
    text = """
Description Qty Unit Price Line Total
Pump 2 1.250,00 2.500,00
"""

    items = extract_line_items(text)

    assert rows(items) == [("Pump", "2", "1250.00", "2500.00")]
    assert items[0].calculation_matches


def test_us_thousands_separator_rows_are_unchanged():
    text = """
Description Qty Unit Price Line Total
Pump 2 1,250.00 2,500.00
Laptop 2 1,500 3,000
Sensor 3 1250.5 3751.50
"""

    items = extract_line_items(text)

    assert rows(items) == [
        ("Pump", "2", "1250.00", "2500.00"),
        ("Laptop", "2", "1500.00", "3000.00"),
        ("Sensor", "3", "1250.50", "3751.50"),
    ]


# ----------------------------------------------------------------------
# Descriptions and aligned columns
# ----------------------------------------------------------------------

def test_description_with_spaces_and_digits():
    text = """
Description Qty Unit Price Line Total
Wireless Access Point 3 350.00 1050.00
Pack 10 Cable 2 5.00 10.00
"""

    assert rows(extract_line_items(text)) == [
        ("Wireless Access Point", "3", "350.00", "1050.00"),
        ("Pack 10 Cable", "2", "5.00", "10.00"),
    ]


def test_inner_punctuation_in_descriptions_is_preserved():
    text = """
Description Qty Unit Price Line Total
USB-C Cable 2 5.00 10.00
Acme Co. Widget 1 5.00 5.00
"""

    assert [i.description for i in extract_line_items(text)] == [
        "USB-C Cable",
        "Acme Co. Widget",
    ]


def test_wide_column_spacing():
    text = """
Description                                  Qty          Unit Price          Amount
Optical Sensor                                  3              80.00              240.00
Power Module                                  2              45.00                90.00
Subtotal: 330.00
"""

    assert rows(extract_line_items(text)) == [
        ("Optical Sensor", "3", "80.00", "240.00"),
        ("Power Module", "2", "45.00", "90.00"),
    ]


@pytest.mark.parametrize(
    "heading",
    [
        "Description Qty Unit Price Total",
        "Description Quantity Unit Price Line Total",
        "Item Qty Price Amount",
        "Product Quantity Unit Price Total",
    ],
)
def test_table_heading_variants(heading):
    text = f"{heading}\nCable 2 5.00 10.00\nSubtotal: 10.00\n"

    assert rows(extract_line_items(text)) == [("Cable", "2", "5.00", "10.00")]


def test_real_pdf_with_separately_positioned_columns(tmp_path):
    """Each cell is its own text object placed by PDF coordinates."""

    path = tmp_path / "columns.pdf"
    right_edges = (330, 430, 540)

    with pymupdf.open() as document:
        page = document.new_page()
        page.insert_text((56, 100), "Invoice #: INV-COLS-TEST", fontsize=11)

        y = 150
        for cells in (
            ("Description", "Qty", "Unit Price", "Amount"),
            ("Optical Sensor", "3", "80.00", "240.00"),
            ("Power Module", "2", "45.00", "90.00"),
        ):
            page.insert_text((56, y), cells[0], fontsize=10.5)

            for edge, cell in zip(right_edges, cells[1:]):
                width = pymupdf.get_text_length(cell, fontsize=10.5)
                page.insert_text((edge - width, y), cell, fontsize=10.5)

            y += 18

        page.insert_text((330, y + 20), "Subtotal: 330.00", fontsize=11)
        document.save(path)

    result = extract_document_text(path)

    assert result.used_ocr is False
    assert rows(extract_line_items(result.text)) == [
        ("Optical Sensor", "3", "80.00", "240.00"),
        ("Power Module", "2", "45.00", "90.00"),
    ]


# ----------------------------------------------------------------------
# Tables that continue across pages
# ----------------------------------------------------------------------

TWO_PAGE_TEXT = """INVOICE

Invoice No: INV-MP-008
Supplier: Metro Supplies

Description Qty Unit Price Line Total
Keyboard 2 35.00 70.00
Mouse 5 12.00 60.00

Page 1 of 2

INVOICE (continued)

Invoice No: INV-MP-008 (continued)
Supplier: Metro Supplies

Description Qty Unit Price Line Total
Dock Station 1 110.00 110.00
Webcam 2 40.00 80.00

Subtotal: 320.00
Tax: 32.00
Total Amount: 352.00

Page 2 of 2
"""


def test_items_from_both_pages_keep_their_order():
    items = extract_line_items(TWO_PAGE_TEXT)

    assert [i.description for i in items] == [
        "Keyboard", "Mouse", "Dock Station", "Webcam",
    ]


def test_repeated_table_heading_creates_no_extra_or_duplicate_rows():
    items = extract_line_items(TWO_PAGE_TEXT)

    assert len(items) == 4
    assert len({i.description for i in items}) == 4
    assert all(
        "Description" not in i.description and "Qty" not in i.description
        for i in items
    )


def test_real_multipage_pdf_is_read_page_by_page(tmp_path):
    path = tmp_path / "multipage.pdf"

    with pymupdf.open() as document:
        for lines in (
            ["Invoice No: INV-1", "Description Qty Unit Price Total",
             "Keyboard 2 35.00 70.00"],
            ["Invoice No: INV-1 (continued)", "Description Qty Unit Price Total",
             "Mouse 5 12.00 60.00", "Subtotal: 130.00"],
        ):
            page = document.new_page()
            for index, line in enumerate(lines):
                page.insert_text((56, 80 + index * 20), line, fontsize=11)

        document.save(path)

    result = extract_document_text(path)

    assert len(result.pages) == 2
    assert rows(extract_line_items(result.text)) == [
        ("Keyboard", "2", "35.00", "70.00"),
        ("Mouse", "5", "12.00", "60.00"),
    ]


# ----------------------------------------------------------------------
# End of table
# ----------------------------------------------------------------------

def test_table_ends_at_total_quantity_summary():
    text = """
Description Quantity Unit Price Line Total
Steel Bracket 6 18.00 108.00
Bolt Kit 4 9.50 38.00
Total Quantity: 10
Subtotal: 146.00
"""

    assert [i.description for i in extract_line_items(text)] == [
        "Steel Bracket", "Bolt Kit",
    ]


def test_rows_before_a_heading_are_ignored():
    text = """
Mouse 3 100.00 300.00
Description Qty Unit Price Total
Laptop 2 1500.00 3000.00
"""

    assert [i.description for i in extract_line_items(text)] == ["Laptop"]


# ----------------------------------------------------------------------
# Scan noise inside rows
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    "noisy_row",
    [
        "Power Adapter : 6 20.00 120.00",
        "Power Adapter, 6 20.00 120.00",
        '"Power Adapter 6 20.00 120.00',
        "Power Adapter - 6 20.00 120.00",
        "Power Adapter 6 20.00_ 120.00",
        "Power Adapter 6° 20.00 120.00",
        "Power Adapter 6 20.00, 120.00",
        "Power Adapter 6 «20.00 120.00",
        "Power Adapter 6 20.00 120.00 .",
        "Power Adapter 6 20.00 120.00...",
    ],
)
def test_scan_noise_in_a_row_is_ignored(noisy_row):
    text = f"Description Qty Unit Price Line Total\n{noisy_row}\nSubtotal: 120.00\n"

    assert rows(extract_line_items(text)) == [
        ("Power Adapter", "6", "20.00", "120.00"),
    ]


def test_noisy_row_keeps_original_text_as_evidence():
    noisy = "Power Adapter : 6 20.00_ 120.00"
    text = f"Description Qty Unit Price Line Total\n{noisy}\n"

    assert extract_line_items(text)[0].evidence == noisy


def test_noise_before_summary_label_still_ends_the_table():
    text = """
Description Qty Unit Price Line Total
Cable 2 5.00 10.00
"Subtotal: 10.00
Fee 1 1.00 1.00
"""

    assert [i.description for i in extract_line_items(text)] == ["Cable"]


def test_misread_quantity_is_left_empty_and_flagged_not_invented():
    """An unreadable quantity ('io' for '10') must not be guessed, and the row
    must not vanish silently (AI-01 M2-3): it is kept with quantity None and
    the cell is flagged unreadable."""

    text = """
Description Qty Unit Price Line Total
Carton Box io 15.00 150.00
Packing Tape 4 25.00 100.00
"""

    items = extract_line_items(text)

    assert rows(items) == [
        ("Carton Box", None, "15.00", "150.00"),
        ("Packing Tape", "4", "25.00", "100.00"),
    ]
    assert items[0].unreadable == ("quantity",)
    assert items[0].missing == ("quantity",)
    assert items[0].calculation_matches is False

def test_ocr_trailing_period_in_item_description():
    text = (
        "Description Qty Unit Price Line Total\n"
        "Power Adapter. 6 20.00 120.00\n"
    )

    items = extract_line_items(text)

    assert len(items) == 1
    assert items[0].description == "Power Adapter"