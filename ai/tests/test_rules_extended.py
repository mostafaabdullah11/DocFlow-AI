
"""Extended tests for rule-based header extraction.

Covers label aliases, labels whose value is on the next line, regional number
and date formats, distractor fields (due/delivery dates, customer, quantity
totals) and tolerance for scan noise in front of labels.
"""

import pytest

from ai.rules_extractor import canonical_money, extract_rule_candidates
from ai.schemas import DocumentType


def extract(text, document_type=DocumentType.INVOICE):
    """Return {field: value} without the evidence strings."""

    return {
        field: value
        for field, (value, _) in extract_rule_candidates(
            text, document_type
        ).items()
    }


# ----------------------------------------------------------------------
# Number aliases
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    "line",
    [
        "Invoice ID: INV-1",
        "Invoice Reference: INV-1",
        "Invoice #: INV-1",
        "Invoice No: INV-1",
        "Invoice No.: INV-1",
        "Invoice Number: INV-1",
        "Tax Invoice No: INV-1",
        "Inv. Ref: INV-1",
    ],
)
def test_invoice_number_aliases(line):
    assert extract(line)["number"] == "INV-1"


@pytest.mark.parametrize(
    "line",
    [
        "PO Reference: PO-9",
        "PO No: PO-9",
        "PO Number: PO-9",
        "P.O. Number: PO-9",
        "Purchase Order Number: PO-9",
        "Purchase Order Ref: PO-9",
        "Order No: PO-9",
    ],
)
def test_purchase_order_number_aliases(line):
    assert extract(line, DocumentType.PO)["number"] == "PO-9"


def test_unrelated_reference_numbers_are_ignored():
    text = (
        "Customer Reference: CR-48213\n"
        "Shipping Reference: SHP-77120\n"
        "Invoice Reference: INV-NOISE-009\n"
    )

    assert extract(text)["number"] == "INV-NOISE-009"


def test_number_trailing_scan_underscores_are_removed():
    assert extract("PO No: PO-SCAN-005__", DocumentType.PO)["number"] == "PO-SCAN-005"


# ----------------------------------------------------------------------
# Supplier
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    "line",
    [
        "Supplier: Horizon Office Goods",
        "Vendor: Horizon Office Goods",
        "Seller: Horizon Office Goods",
        "Sold By: Horizon Office Goods",
        "Supplier Name: Horizon Office Goods",
    ],
)
def test_supplier_aliases(line):
    assert extract(line)["supplier_name"] == "Horizon Office Goods"


def test_supplier_is_not_mixed_with_adjacent_column():
    text = (
        "Supplier: Cairo Tech Distribution"
        "                    Delivery Date: 05/11/2026"
    )

    assert extract(text, DocumentType.PO)["supplier_name"] == "Cairo Tech Distribution"


@pytest.mark.parametrize(
    "line",
    [
        "Vendor: -Al Noor Electronics",
        "Vendor: 'Al Noor Electronics",
        "Vendor: |Al Noor Electronics",
        "Vendor: _Al Noor Electronics",
    ],
)
def test_scan_marks_glued_to_the_start_of_a_supplier_name_are_removed(line):
    assert extract(line)["supplier_name"] == "Al Noor Electronics"


def test_supplier_names_keep_their_own_punctuation():
    assert extract("Vendor: Smith & Sons (Pty) Ltd.")["supplier_name"] == "Smith & Sons (Pty) Ltd."
    assert extract("Vendor: A-1 Tools")["supplier_name"] == "A-1 Tools"


def test_customer_is_not_taken_as_supplier():
    text = (
        "Bill To: Harbor Retail Ltd\n"
        "Customer: Harbor Retail Ltd\n"
        "Vendor: Sigma Works\n"
    )

    assert extract(text)["supplier_name"] == "Sigma Works"
    assert "supplier_name" not in extract("Customer: Harbor Retail Ltd")


# ----------------------------------------------------------------------
# Labels with the value on the following line
# ----------------------------------------------------------------------

MULTILINE_HEADER = """INVOICE
Invoice Reference:
INV-ML-005

Vendor:
Blue River Trading

Issued On:
16/10/2026

Currency:
USD

Description Quantity Unit Price Line Total
Ergonomic Chair 2 120.00 240.00
Subtotal: 315.00
"""


def test_multiline_header_values():
    values = extract(MULTILINE_HEADER)

    assert values["number"] == "INV-ML-005"
    assert values["supplier_name"] == "Blue River Trading"
    assert values["date"] == "2026-10-16"
    assert values["currency"] == "USD"
    assert values["subtotal"] == "315.00"


def test_multiline_money_value():
    assert extract("Subtotal:\n315.00\nTax:\n31.50")["subtotal"] == "315.00"
    assert extract("Subtotal:\n315.00\nTax:\n31.50")["tax_amount"] == "31.50"


def test_multiline_evidence_is_literal_source_text():
    text = "Vendor:\nBlue River Trading\n"

    _, evidence = extract_rule_candidates(text, DocumentType.INVOICE)["supplier_name"]

    assert evidence in text
    assert "Blue River Trading" in evidence


def test_empty_label_does_not_consume_next_label():
    values = extract("Vendor:\nCurrency: USD\n")

    assert "supplier_name" not in values
    assert values["currency"] == "USD"


def test_empty_label_does_not_consume_next_heading():
    text = "Vendor:\n\nDescription Qty Unit Price Total\nCable 1 5.00 5.00\n"

    assert "supplier_name" not in extract(text)


def test_label_value_may_be_separated_by_one_blank_line_only():
    assert extract("Vendor:\n\nBlue River Trading")["supplier_name"] == "Blue River Trading"
    assert "supplier_name" not in extract("Vendor:\n\n\nBlue River Trading")


def test_multiline_identifier_must_stand_alone_on_its_line():
    assert "number" not in extract("Invoice Reference:\nBlue River Trading")


def test_multiline_date_must_be_a_date():
    values = extract("Issued On:\nBlue River Trading")

    assert "date" not in values


def test_same_line_value_still_wins_over_later_multiline_label():
    values = extract("Supplier: Alpha Ltd\nVendor:\nBeta Ltd")

    assert values["supplier_name"] == "Alpha Ltd"


# ----------------------------------------------------------------------
# Money formats
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1.234,50", "1234.50"),
        ("1,234.50", "1234.50"),
        ("246,90", "246.90"),
        ("250,00", "250.00"),
        ("12,5", "12.50"),
        ("1234.50", "1234.50"),
        ("1,500", "1500.00"),
        ("1.500", "1500.00"),
        ("1.234.567,89", "1234567.89"),
        ("EGP 1,250.00", "1250.00"),
        ("$1,250.00", "1250.00"),
        ("1.481,40 EUR", "1481.40"),
        ("(125.00)", "-125.00"),
    ],
)
def test_canonical_money(raw, expected):
    assert canonical_money(raw) == expected


@pytest.mark.parametrize("raw", ["abc", "", "12-34", "1.2.3x"])
def test_canonical_money_rejects_non_amounts(raw):
    assert canonical_money(raw) is None


def test_european_header_amounts():
    text = "Subtotal: 1.234,50\nVAT: 246,90\nGrand Total: 1.481,40\n"

    values = extract(text)

    assert values["subtotal"] == "1234.50"
    assert values["tax_amount"] == "246.90"
    assert values["total_amount"] == "1481.40"


def test_us_header_amounts_are_unchanged():
    text = "Subtotal: 2,700.00\nVAT: 378.00\nGrand Total: 3,078.00\n"

    values = extract(text)

    assert values["subtotal"] == "2700.00"
    assert values["tax_amount"] == "378.00"
    assert values["total_amount"] == "3078.00"


# ----------------------------------------------------------------------
# Dates
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("printed", "iso"),
    [
        ("29 Oct 2026", "2026-10-29"),
        ("29 October 2026", "2026-10-29"),
        ("Oct 29, 2026", "2026-10-29"),
        ("16/10/2026", "2026-10-16"),
        ("17.10.2026", "2026-10-17"),
        ("2026-10-29", "2026-10-29"),
        ("05-11-2026", "2026-11-05"),
    ],
)
def test_date_formats_are_normalized(printed, iso):
    assert extract(f"Invoice Date: {printed}")["date"] == iso


def test_numeric_dates_are_day_first():
    assert extract("Invoice Date: 03/11/2026")["date"] == "2026-11-03"


def test_issue_date_is_chosen_over_due_date():
    text = "Due Date: 12 Nov 2026\nIssue Date: 29 Oct 2026\n"

    assert extract(text)["date"] == "2026-10-29"


def test_due_date_alone_is_not_an_issue_date():
    assert "date" not in extract("Due Date: 03/11/2026")


def test_date_issued_alias_is_not_confused_with_due_date():
    text = "Date Issued: 20/10/2026\nDue Date: 03/11/2026\n"

    assert extract(text)["date"] == "2026-10-20"


def test_order_date_is_chosen_over_delivery_date():
    text = "Delivery Date: 03/11/2026\nOrder Date: 22/10/2026\n"

    assert extract(text, DocumentType.PO)["date"] == "2026-10-22"


def test_delivery_date_alone_is_not_an_order_date():
    assert "date" not in extract("Delivery Date: 03/11/2026", DocumentType.PO)


def test_two_column_order_and_delivery_dates():
    text = "PO Reference: PO-1" + " " * 20 + "Order Date: 28/10/2026\n" \
        "Supplier: ACME" + " " * 20 + "Delivery Date: 05/11/2026\n"

    values = extract(text, DocumentType.PO)

    assert values["date"] == "2026-10-28"
    assert values["supplier_name"] == "ACME"


def test_purchase_order_date_alias():
    values = extract("Purchase Order Date: 23/10/2026", DocumentType.PO)

    assert values["date"] == "2026-10-23"


# ----------------------------------------------------------------------
# Discount, tax and totals
# ----------------------------------------------------------------------

def test_discount_is_extracted_separately():
    text = (
        "Subtotal: 180.00\n"
        "Discount: 20.00\n"
        "VAT: 16.00\n"
        "Amount Due: 176.00\n"
    )

    values = extract(text)

    assert values["subtotal"] == "180.00"
    assert values["discount_amount"] == "20.00"
    assert values["tax_amount"] == "16.00"
    assert values["total_amount"] == "176.00"


def test_no_discount_line_means_no_discount_value():
    assert "discount_amount" not in extract("Subtotal: 315.00\nTax: 31.50\n")


def test_total_discount_alias():
    assert extract("Total Discount: 6.00")["discount_amount"] == "6.00"


@pytest.mark.parametrize(
    "line",
    ["VAT: 16.00", "Tax: 16.00", "Tax Amount: 16.00", "GST: 16.00", "Sales Tax: 16.00"],
)
def test_tax_aliases(line):
    assert extract(line)["tax_amount"] == "16.00"


@pytest.mark.parametrize(
    "line",
    [
        "Grand Total: 168.00",
        "Total Amount: 168.00",
        "Total: 168.00",
        "Amount Due: 168.00",
        "Balance Due: 168.00",
        "Total Payable: 168.00",
    ],
)
def test_total_aliases(line):
    assert extract(line)["total_amount"] == "168.00"


def test_grand_total_is_not_the_subtotal():
    values = extract("Subtotal: 146.00\nDiscount: 6.00\nTax: 28.00\nGrand Total: 168.00")

    assert values["subtotal"] == "146.00"
    assert values["total_amount"] == "168.00"


def test_total_quantity_is_not_the_total_amount():
    text = "Total Quantity: 10\nSubtotal: 146.00\nGrand Total: 168.00\n"

    assert extract(text)["total_amount"] == "168.00"
    assert "total_amount" not in extract("Total Quantity: 10\n")


# ----------------------------------------------------------------------
# Scan noise in front of a label
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("line", "field", "expected"),
    [
        ('"Subtotal: 250.00', "subtotal", "250.00"),
        ("- VAT: 35.00", "tax_amount", "35.00"),
        ("7 Total: 285.00", "total_amount", "285.00"),
        ("a Order Date: 24/10/2026", "date", "2026-10-24"),
        ("_PO No: PO-SCAN-005", "number", "PO-SCAN-005"),
        ("i. PO No: PO-SCAN-005", "number", "PO-SCAN-005"),
        (". Subtotal: 250.00", "subtotal", "250.00"),
    ],
)
def test_noise_before_label_is_tolerated(line, field, expected):
    document_type = DocumentType.PO if "PO" in line or "Order" in line else DocumentType.INVOICE

    assert extract(line, document_type)[field] == expected


@pytest.mark.parametrize(
    "line",
    [
        "Due Date: 03/11/2026",
        "Ship Date: 05/11/2026",
        "Pay Date: 05/11/2026",
        "Net Total Weight: 5",
    ],
)
def test_noise_tolerance_does_not_turn_other_labels_into_known_ones(line):
    values = extract(line)

    assert "date" not in values
    assert "total_amount" not in values


# ----------------------------------------------------------------------
# Currency
# ----------------------------------------------------------------------

@pytest.mark.parametrize("code", ["EUR", "USD", "GBP", "EGP", "AED"])
def test_currency_codes(code):
    assert extract(f"Currency: {code}")["currency"] == code


def test_currency_on_the_next_line():
    assert extract("Currency:\nAED")["currency"] == "AED"


def test_unknown_currency_code_is_rejected():
    assert "currency" not in extract("Currency: XYZ")


# ----------------------------------------------------------------------
# Two columns collapsed onto one line by OCR
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("line", "supplier", "other"),
    [
        # OCR keeps one space where the page had a column gap.
        ("Supplier: Acme Parts Due Date: 03/11/2026", "Acme Parts", None),
        ("Vendor: Nile Trading Co Delivery Date: 05/11/2026", "Nile Trading Co", None),
        ("Supplier: Acme Parts Invoice Date: 01/02/2026", "Acme Parts", ("date", "2026-02-01")),
        ("Vendor: Acme Parts Currency: EUR", "Acme Parts", ("currency", "EUR")),
    ],
)
def test_a_known_label_after_a_complete_pair_starts_a_new_field(line, supplier, other):
    values = extract(line)

    assert values["supplier_name"] == supplier
    if other:
        assert values[other[0]] == other[1]


@pytest.mark.parametrize(
    ("line", "supplier"),
    [
        ("Supplier: Total Supplies Ltd", "Total Supplies Ltd"),      # no separator after 'Total'
        ("Supplier: Date Palm Trading", "Date Palm Trading"),
        ("Supplier: Acme Parts Tax Free Zone", "Acme Parts Tax Free Zone"),
    ],
)
def test_label_words_inside_a_name_never_split_it(line, supplier):
    assert extract(line)["supplier_name"] == supplier


def test_a_label_split_keeps_multi_word_labels_whole():
    values = extract("Subtotal: 250.00 Grand Total: 285.00")

    assert values["subtotal"] == "250.00"
    assert values["total_amount"] == "285.00"
