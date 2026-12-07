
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
