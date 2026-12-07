
"""Unit tests for rule-based line-item extraction."""

from ai.line_items_extractor import extract_line_items


def test_extract_three_line_items():
    """Extract all valid rows from an invoice table."""

    text = """
Description    Qty    Unit Price    Total
Laptop         2      1500.00       3000.00
Mouse          3      100.00        300.00
Keyboard       1      120.00        120.00
Subtotal: 3420.00
"""

    items = extract_line_items(text)

    assert len(items) == 3
    assert items[0].description == "Laptop"
    assert items[0].quantity == "2"
    assert items[0].unit_price == "1500.00"
    assert items[0].line_total == "3000.00"
    assert all(item.calculation_matches for item in items)


def test_money_normalization():
    """Convert amounts with commas into decimal strings."""

    text = """
Description Qty Unit Price Total
USB Cable 2 1,250.5 2,501.00
Subtotal: 2501.00
"""

    items = extract_line_items(text)

    assert len(items) == 1
    assert items[0].unit_price == "1250.50"
    assert items[0].line_total == "2501.00"


def test_calculation_mismatch():
    """Keep suspicious rows but mark arithmetic mismatches."""

    text = """
Description Qty Unit Price Total
Laptop 2 1500 2800
Subtotal: 2800
"""

    items = extract_line_items(text)

    assert len(items) == 1
    assert items[0].calculation_matches is False


def test_missing_table_header():
    """Do not extract rows without a recognizable heading."""

    text = """
Invoice No: INV-105
Laptop 2 1500 3000
Total: 3000
"""

    items = extract_line_items(text)

    assert items == []


def test_stop_at_subtotal():
    """Do not interpret summary lines as table rows."""

    text = """
Description Qty Unit Price Total
Laptop 2 1500 3000
Subtotal: 3000
Mouse 1 100 100
"""

    items = extract_line_items(text)

    assert len(items) == 1
    assert items[0].description == "Laptop"


def test_net_amount_and_less_discount_end_the_table():
    """'Net Amount:' / 'Less Discount:' summary lines are not items (D1 templates 5 and 8)."""

    text = """
Qty Description Rate Total
1 Safety helmet 113.96 113.96
2 Wooden desk 4,894.44 9,788.88
Net Amount: 10,016.84
Less Discount: 1,001.68
"""

    items = extract_line_items(text)

    assert [i.description for i in items] == ["Safety helmet", "Wooden desk"]


def test_bilingual_summary_labels_end_the_table():
    """'الإجمالي الفرعي / Sub Total' and 'Less Discount / الخصم:' are summary lines (D2 templates 3, 4)."""

    text = """
Description Qty Price Line Total
Office chair 2 1,938.52 3,877.04
الإجمالي الفرعي / Sub Total 3,877.04
الضريبة / Tax 0.00
"""
    assert [i.description for i in extract_line_items(text)] == ["Office chair"]

    text = """
Description Qty Rate Total
A4 paper box 1 219.53 219.53
Less Discount / الخصم : 21.95
"""
    assert [i.description for i in extract_line_items(text)] == ["A4 paper box"]


def test_item_with_slash_in_description_is_kept():
    text = """
Description Qty Unit Price Total
Cable / Tax-free import 2 5.00 10.00
"""
    assert len(extract_line_items(text)) == 1


def test_item_called_net_amount_with_quantity_is_kept():
    """Only a description that is nothing but the label ends the table."""

    text = """
Description Qty Unit Price Total
Net amount adjustment fee 1 50.00 50.00
"""

    assert len(extract_line_items(text)) == 1


def test_ignore_invalid_row():
    """Skip lines that do not match the expected row format."""

    text = """
Description Qty Unit Price Total
Laptop 2 1500 3000
This line has no numeric columns
Mouse 1 100 100
Subtotal: 3100
"""

    items = extract_line_items(text)

    assert len(items) == 2


def test_reject_zero_quantity():
    """Rows with zero quantity should not become candidates."""

    text = """
Description Qty Unit Price Total
Laptop 0 1500 0
Subtotal: 0
"""

    items = extract_line_items(text)

    assert items == []


def test_fractional_quantity():
    """Support decimal quantities for services or measured goods."""

    text = """
Description Qty Unit Price Total
Consulting Hours 1.5 200 300
Subtotal: 300
"""

    items = extract_line_items(text)

    assert len(items) == 1
    assert items[0].quantity == "1.5"
    assert items[0].calculation_matches is True


def test_glued_bilingual_summary_line_is_not_a_wrapped_description():
    """'الإجمالي الفرعي:500.00 / Net Amount' - the amount is glued to the Arabic label, so the line
    is not a parsable row; it ends the table instead of joining the last item's description."""

    text = """
Description Qty Rate Total
Desk lamp 2 50.00 100.00
Paper tray 1 400.00 400.00
الفرعي:500.00الإجمالي / Net Amount
الضريبة:70.00/ VAT
"""
    items = extract_line_items(text)
    assert [i.description for i in items] == ["Desk lamp", "Paper tray"]
    assert not any(i.wrapped for i in items)


def test_wrapped_description_with_slash_still_joins():
    text = """
Description Qty Unit Price Total
Steel cabinet 1 900.00 900.00
two doors / grey finish
Desk lamp 2 50.00 100.00
"""
    items = extract_line_items(text)
    assert items[0].description == "Steel cabinet two doors / grey finish"


def test_arabic_heading_line_is_not_an_unreadable_cell():
    """The Arabic second line of a bilingual heading does not make the first row suspect."""

    from ai.line_items_extractor import extract_line_items_detailed

    text = """
Description Qty Rate Total
الصنف       الكمية     سعر الوحدة      الإجمالي
Desk lamp 2 50.00 100.00
"""
    items = extract_line_items_detailed(text).items
    assert [i.description for i in items] == ["Desk lamp"]
    assert not items[0].adjacent_unread
    # A wrapped Arabic description is not mistaken for a heading line.
    text = """
Description Qty Rate Total
مصباح مكتب
Desk lamp 2 50.00 100.00
"""
    assert extract_line_items_detailed(text).items[0].adjacent_unread is False
