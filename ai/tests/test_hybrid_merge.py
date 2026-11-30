
"""Decision rules for merging rules (regex) and Gemini results, case by case."""

import pytest

from hybrid_helpers import INVOICE_TEXT, document, field, item

from ai.hybrid_merge import (
    CONF_AGREE,
    CONF_CONFLICT,
    CONF_GEMINI_ONLY,
    CONF_RESOLVED,
    CONF_RULES_ALONE,
    CONF_RULES_UNCONFIRMED,
    has_wrong_label,
    is_grounded,
    merge_header,
    merge_items,
    normalize_value,
    resolve_financial_conflicts,
)
from ai.line_items_extractor import extract_line_items
from ai.schemas import DocumentType, FieldSource, Header, LineItem

INVOICE = DocumentType.INVOICE
PO = DocumentType.PO


def merge(rules, proposal, text=INVOICE_TEXT, doc_type=INVOICE, gemini_ok=True):
    return merge_header(rules, proposal, text, doc_type, gemini_ok=gemini_ok)


# ----------------------------------------------------------------------
# Case A - both agree
# ----------------------------------------------------------------------

def test_agreement_keeps_the_value_and_records_both_sources():
    rules = {"number": ("INV-1", "Invoice No: INV-1")}
    proposal = document(number=field("INV-1", "Invoice No: INV-1"))

    merged = merge(rules, proposal)

    assert merged.values["number"] == "INV-1"
    assert merged.scores["header.number"] == CONF_AGREE
    assert merged.sources["header.number"] == FieldSource.BOTH_AGREE
    assert merged.warnings == []


def test_agreement_is_judged_after_normalization():
    rules = {"total_amount": ("3630.00", "Total: 3630.00")}
    proposal = document(total_amount=field("3630", "Total: 3630.00"))

    assert merge(rules, proposal).sources["header.total_amount"] == FieldSource.BOTH_AGREE


def test_agreement_on_european_amounts():
    text = "Grand Total: 1.481,40"
    rules = {"total_amount": ("1481.40", "Grand Total: 1.481,40")}
    proposal = document(total_amount=field("1481.40", "Grand Total: 1.481,40"))

    merged = merge(rules, proposal, text=text)

    assert merged.sources["header.total_amount"] == FieldSource.BOTH_AGREE


# ----------------------------------------------------------------------
# Case B - rules only
# ----------------------------------------------------------------------

def test_rules_value_is_kept_when_gemini_did_not_return_it():
    rules = {"number": ("INV-1", "Invoice No: INV-1")}

    merged = merge(rules, document())

    assert merged.values["number"] == "INV-1"
    assert merged.sources["header.number"] == FieldSource.RULES_ONLY
    assert merged.scores["header.number"] == CONF_RULES_UNCONFIRMED


def test_rules_only_value_is_scored_higher_when_gemini_never_ran():
    rules = {"number": ("INV-1", "Invoice No: INV-1")}

    merged = merge(rules, None, gemini_ok=False)

    assert merged.scores["header.number"] == CONF_RULES_ALONE
    assert CONF_RULES_ALONE > CONF_RULES_UNCONFIRMED


def test_rules_value_survives_an_ungrounded_gemini_value():
    rules = {"total_amount": ("3630.00", "Total: 3630.00")}
    proposal = document(total_amount=field("1.00", "Total: 1.00"))

    merged = merge(rules, proposal)

    assert merged.values["total_amount"] == "3630.00"
    assert "LLM_UNGROUNDED:header.total_amount" in merged.warnings
    assert merged.sources["header.total_amount"] == FieldSource.RULES_ONLY


# ----------------------------------------------------------------------
# Case C - Gemini only
# ----------------------------------------------------------------------

def test_grounded_gemini_value_fills_a_field_rules_missed():
    text = "Supplier: ABC\nSettlement due: 4321 EGP"
    proposal = document(total_amount=field("4321", "Settlement due: 4321 EGP"))

    merged = merge({}, proposal, text=text)

    assert merged.values["total_amount"] == "4321.00"
    assert merged.sources["header.total_amount"] == FieldSource.GEMINI_ONLY
    assert merged.scores["header.total_amount"] == CONF_GEMINI_ONLY


def test_ungrounded_gemini_value_is_rejected():
    proposal = document(number=field("INV-999", "Invoice No: INV-999"))

    merged = merge({}, proposal)

    assert "number" not in merged.values
    assert "LLM_UNGROUNDED:header.number" in merged.warnings
    assert merged.sources["header.number"] == FieldSource.MISSING


def test_gemini_value_with_evidence_that_does_not_support_it_is_rejected():
    proposal = document(number=field("INV-999", "Invoice No: INV-1"))

    merged = merge({}, proposal)

    assert "number" not in merged.values


def test_gemini_value_without_evidence_is_rejected():
    proposal = document(number=field("INV-1", None))

    assert "number" not in merge({}, proposal).values


def test_gemini_date_taken_from_a_due_date_label_is_rejected():
    text = "Invoice No: INV-1\nDue Date: 03/11/2026"
    proposal = document(date=field("2026-11-03", "Due Date: 03/11/2026"))

    merged = merge({}, proposal, text=text)

    assert "date" not in merged.values
    assert "LLM_WRONG_LABEL:header.date" in merged.warnings


def test_gemini_supplier_taken_from_a_customer_label_is_rejected():
    text = "Bill To: Harbor Retail Ltd\nVendor: Sigma Works"
    proposal = document(supplier_name=field("Harbor Retail Ltd", "Bill To: Harbor Retail Ltd"))

    merged = merge({}, proposal, text=text)

    assert "supplier_name" not in merged.values
    assert "LLM_WRONG_LABEL:header.supplier_name" in merged.warnings


def test_gemini_total_taken_from_a_quantity_total_is_rejected():
    text = "Total Quantity: 10\nGrand Total: 168.00"
    proposal = document(total_amount=field("10.00", "Total Quantity: 10"))

    merged = merge({}, proposal, text=text)

    assert "total_amount" not in merged.values


def test_order_date_is_not_a_delivery_date_for_purchase_orders():
    text = "Order Date: 22/10/2026\nDelivery Date: 03/11/2026"
    proposal = document(date=field("2026-11-03", "Delivery Date: 03/11/2026"))

    merged = merge({}, proposal, text=text, doc_type=PO)

    assert "date" not in merged.values


def test_a_label_inside_the_value_does_not_disqualify_it():
    """A supplier named 'Customer Care Supplies' or an id 'INV-ORDER-77' is legitimate."""

    assert not has_wrong_label(
        "supplier_name", "Supplier: Customer Care Supplies", INVOICE, "Customer Care Supplies",
    )
    assert not has_wrong_label(
        "number", "Invoice No: INV-ORDER-77", INVOICE, "INV-ORDER-77",
    )
    assert has_wrong_label("number", "Customer Reference: CR-1", INVOICE, "CR-1")


def test_bare_value_evidence_carries_no_label_and_is_accepted():
    text = "INV-1\nSomething"
    proposal = document(number=field("INV-1", "INV-1"))

    assert merge({}, proposal, text=text).values["number"] == "INV-1"


# ----------------------------------------------------------------------
# Case D - disagreement
# ----------------------------------------------------------------------

def test_unresolved_conflict_keeps_rules_and_requires_review():
    text = "Total: 3420\nOther amount: 5555"
    rules = {"total_amount": ("3420.00", "Total: 3420")}
    proposal = document(total_amount=field("5555", "Other amount: 5555"))

    merged = merge(rules, proposal, text=text)

    assert merged.values["total_amount"] == "3420.00"
    assert "FIELD_CONFLICT:header.total_amount" in merged.warnings
    assert merged.scores["header.total_amount"] == CONF_CONFLICT
    assert merged.sources["header.total_amount"] == FieldSource.CONFLICT_RULES_KEPT
    assert merged.conflicts["total_amount"] == ("3420.00", "5555.00")


def test_gemini_is_never_silently_preferred():
    text = "Invoice No: INV-1\nReference: INV-7"
    rules = {"number": ("INV-1", "Invoice No: INV-1")}
    proposal = document(number=field("INV-7", "Reference: INV-7"))

    merged = merge(rules, proposal, text=text)

    assert merged.values["number"] == "INV-1"
    assert "FIELD_CONFLICT:header.number" in merged.warnings


def test_conflict_is_resolved_for_gemini_when_rules_used_a_wrong_label():
    text = "Due Date: 03/11/2026\nIssue Date: 29/10/2026"
    rules = {"date": ("2026-11-03", "Due Date: 03/11/2026")}
    proposal = document(date=field("2026-10-29", "Issue Date: 29/10/2026"))

    merged = merge(rules, proposal, text=text)

    assert merged.values["date"] == "2026-10-29"
    assert merged.sources["header.date"] == FieldSource.CONFLICT_RESOLVED_GEMINI
    assert merged.scores["header.date"] == CONF_RESOLVED
    assert "FIELD_CONFLICT_RESOLVED:header.date:GEMINI:WRONG_LABEL" in merged.warnings
    assert not any(w.startswith("FIELD_CONFLICT:") for w in merged.warnings)


def test_ocr_misread_conflict_is_kept_for_review_not_trusted():
    """Rules and Gemini disagree on an OCR-garbled number: no silent choice."""

    text = "Invoice No: INV-SGAN-007\nInvoice Ref: INV-SCAN-007"
    rules = {"number": ("INV-SGAN-007", "Invoice No: INV-SGAN-007")}
    proposal = document(number=field("INV-SCAN-007", "Invoice Ref: INV-SCAN-007"))

    merged = merge(rules, proposal, text=text)

    assert merged.scores["header.number"] <= CONF_CONFLICT
    assert "FIELD_CONFLICT:header.number" in merged.warnings


# ----------------------------------------------------------------------
# Case E - both missing
# ----------------------------------------------------------------------

def test_both_missing_stays_missing():
    merged = merge({}, document())

    assert merged.values == {}
    assert merged.sources["header.number"] == FieldSource.MISSING
    assert "header.number" not in merged.scores


def test_gemini_null_value_means_missing_not_empty_string():
    merged = merge({}, document(number=field(None, None)))

    assert "number" not in merged.values


# ----------------------------------------------------------------------
# Document type cross-check
# ----------------------------------------------------------------------

def test_document_type_mismatch_is_flagged():
    merged = merge({}, document(document_type="PO"))

    assert "DOCUMENT_TYPE_MISMATCH" in merged.warnings


def test_matching_or_unknown_document_type_is_fine():
    assert "DOCUMENT_TYPE_MISMATCH" not in merge({}, document(document_type="invoice")).warnings
    assert "DOCUMENT_TYPE_MISMATCH" not in merge({}, document(document_type=None)).warnings
    assert "DOCUMENT_TYPE_MISMATCH" not in merge({}, document(document_type="memo")).warnings


# ----------------------------------------------------------------------
# Normalization and grounding helpers
# ----------------------------------------------------------------------

@pytest.mark.parametrize(
    ("field_name", "raw", "expected"),
    [
        ("total_amount", "3,630.00", "3630.00"),
        ("total_amount", "1.234,50", "1234.50"),
        ("total_amount", "3630", "3630.00"),
        ("date", "2026-10-20", "2026-10-20"),
        ("date", "20/10/2026", "2026-10-20"),
        ("date", "20 Oct 2026", "2026-10-20"),
        ("currency", "egp", "EGP"),
        ("number", "  INV-1 ", "INV-1"),
    ],
)
def test_normalize_value(field_name, raw, expected):
    assert normalize_value(field_name, raw) == expected


@pytest.mark.parametrize(
    ("field_name", "raw"),
    [("total_amount", "abc"), ("date", "yesterday"), ("currency", "EG"), ("number", "  ")],
)
def test_normalize_value_rejects_unusable_input(field_name, raw):
    assert normalize_value(field_name, raw) is None


def test_grounding_requires_verbatim_evidence_and_matching_value():
    assert is_grounded("total_amount", "3630.00", "Total: 3630.00", INVOICE_TEXT)
    assert not is_grounded("total_amount", "3630.00", "Total: 3631.00", INVOICE_TEXT)
    assert not is_grounded("total_amount", "3630.00", "Total: 3630.00 extra", INVOICE_TEXT)
    assert not is_grounded("total_amount", "9999.00", "Total: 3630.00", INVOICE_TEXT)
    assert not is_grounded("number", "INV-1", None, INVOICE_TEXT)


def test_grounding_ignores_case_and_whitespace_differences():
    assert is_grounded("number", "INV-1", "invoice   no:  inv-1", INVOICE_TEXT)


# ----------------------------------------------------------------------
# Financial conflict resolution
# ----------------------------------------------------------------------

def header(**values):
    return Header(**values)


def rows(*totals):
    return [LineItem(line_no=i, line_total=t) for i, t in enumerate(totals, 1)]


def test_conflict_is_settled_by_the_amount_that_makes_the_arithmetic_hold():
    current = header(subtotal="3300.00", tax_amount="330.00", total_amount="3000.00")
    conflicts = {"total_amount": ("3000.00", "3630.00")}

    assert resolve_financial_conflicts(current, [], conflicts) == {"total_amount": "3630.00"}


def test_conflict_is_settled_for_rules_when_rules_are_consistent():
    current = header(subtotal="3300.00", tax_amount="330.00", total_amount="3630.00")
    conflicts = {"total_amount": ("3630.00", "9999.00")}

    assert resolve_financial_conflicts(current, [], conflicts) == {"total_amount": "3630.00"}


def test_conflict_uses_the_item_rows_too():
    current = header(subtotal="3000.00", total_amount="3300.00")
    conflicts = {"subtotal": ("3000.00", "3300.00")}

    # rows add up to 3300, so the Gemini subtotal is the consistent one
    # (and the total 3300 then needs no tax)
    result = resolve_financial_conflicts(current, rows("3000.00", "300.00"), conflicts)

    assert result == {"subtotal": "3300.00"}


def test_conflict_stays_unresolved_when_nothing_can_be_compared():
    current = header(total_amount="3000.00")
    conflicts = {"total_amount": ("3000.00", "3630.00")}

    assert resolve_financial_conflicts(current, [], conflicts) == {}


def test_conflict_stays_unresolved_when_both_candidates_are_equally_consistent():
    current = header(subtotal="100.00", tax_amount="10.00", total_amount="110.00")
    # candidates 110 (arithmetic holds) and 100 (tax-inclusive reading also holds)
    conflicts = {"total_amount": ("110.00", "100.00")}

    assert resolve_financial_conflicts(current, [], conflicts) == {}


def test_conflict_stays_unresolved_when_neither_candidate_is_consistent():
    current = header(subtotal="100.00", tax_amount="10.00", total_amount="500.00")
    conflicts = {"total_amount": ("500.00", "400.00")}

    assert resolve_financial_conflicts(current, [], conflicts) == {}


def test_no_conflicts_means_nothing_to_resolve():
    assert resolve_financial_conflicts(header(), [], {}) == {}


# ----------------------------------------------------------------------
# Line-item merge
# ----------------------------------------------------------------------

def merged_rows(text, llm_items, gemini_ok=True):
    return merge_items(extract_line_items(text), llm_items, text, gemini_ok=gemini_ok)


def test_agreeing_rows_are_kept_once():
    result = merged_rows(INVOICE_TEXT, [
        item("Laptop", "2", "1500.00", "3000.00"),
        item("Mouse", "3", "100.00", "300.00"),
    ])

    assert [(m.item.line_no, m.item.description) for m in result.items] == [
        (1, "Laptop"), (2, "Mouse"),
    ]
    assert all(m.source == FieldSource.BOTH_AGREE for m in result.items)
    assert all(score == CONF_AGREE for m in result.items for score in m.scores.values())
    assert result.warnings == []


def test_rows_found_only_by_rules_are_kept_and_marked_unconfirmed():
    result = merged_rows(INVOICE_TEXT, [item("Laptop", "2", "1500.00", "3000.00")])

    assert [m.item.description for m in result.items] == ["Laptop", "Mouse"]
    assert result.items[1].source == FieldSource.RULES_ONLY
    assert result.items[1].scores["line_total"] == CONF_RULES_UNCONFIRMED


def test_a_grounded_row_found_only_by_gemini_is_added_in_document_order():
    # The middle row is not three plain columns. The rules keep it as an
    # INCOMPLETE row (line total only, AI-01 M2-3: rows are never dropped
    # silently); Gemini supplies the complete row, and quantity x price =
    # total settles the difference in Gemini's favour.
    text = (
        "Description Qty Unit Price Total\n"
        "Laptop 2 1500.00 3000.00\n"
        "Wireless Mouse, qty 3 @ 100.00 = 300.00\n"
        "Keyboard 1 120.00 120.00\n"
    )
    result = merged_rows(text, [
        item("Laptop", "2", "1500.00", "3000.00"),
        item("Wireless Mouse", "3", "100.00", "300.00",
             evidence="Wireless Mouse, qty 3 @ 100.00 = 300.00"),
        item("Keyboard", "1", "120.00", "120.00"),
    ])

    assert [m.item.description for m in result.items] == [
        "Laptop", "Wireless Mouse", "Keyboard",
    ]
    assert result.items[1].source == FieldSource.CONFLICT_RESOLVED_GEMINI
    assert (result.items[1].item.quantity, result.items[1].item.unit_price) == ("3", "100.00")
    assert "FIELD_CONFLICT_RESOLVED:items.1:GEMINI:ARITHMETIC" in result.warnings
    assert [m.item.line_no for m in result.items] == [1, 2, 3]


def test_an_ungrounded_gemini_row_is_rejected():
    result = merged_rows(INVOICE_TEXT, [
        item("Laptop", "2", "1500.00", "3000.00"),
        item("Mouse", "3", "100.00", "300.00"),
        item("Ghost Item", "1", "5.00", "5.00"),
    ])

    assert [m.item.description for m in result.items] == ["Laptop", "Mouse"]
    assert "LLM_UNGROUNDED:llm_items.2" in result.warnings


def test_a_gemini_row_whose_numbers_are_not_in_its_evidence_is_rejected():
    result = merged_rows(INVOICE_TEXT, [
        item("Laptop", "2", "1500.00", "9999.00", evidence="Laptop 2 1500.00 3000.00"),
        item("Mouse", "3", "100.00", "300.00"),
    ])

    assert "LLM_UNGROUNDED:llm_items.0" in result.warnings
    assert [m.item.description for m in result.items] == ["Laptop", "Mouse"]
    assert result.items[0].source == FieldSource.RULES_ONLY


def test_duplicate_gemini_rows_do_not_create_duplicate_items():
    result = merged_rows(INVOICE_TEXT, [
        item("Laptop", "2", "1500.00", "3000.00"),
        item("Laptop", "2", "1500.00", "3000.00"),
        item("Mouse", "3", "100.00", "300.00"),
    ])

    assert [m.item.description for m in result.items] == ["Laptop", "Mouse"]
    assert "LLM_ITEM_REJECTED:llm_items.1" in result.warnings


def test_repeated_table_heading_does_not_duplicate_rows():
    text = (
        "Description Qty Unit Price Total\n"
        "Keyboard 2 35.00 70.00\n"
        "Page 1 of 2\n"
        "Description Qty Unit Price Total\n"
        "Webcam 2 40.00 80.00\n"
    )
    result = merged_rows(text, [
        item("Keyboard", "2", "35.00", "70.00"),
        item("Webcam", "2", "40.00", "80.00"),
    ])

    assert [m.item.description for m in result.items] == ["Keyboard", "Webcam"]


def test_item_order_follows_the_document_not_the_model():
    result = merged_rows(INVOICE_TEXT, [
        item("Mouse", "3", "100.00", "300.00"),
        item("Laptop", "2", "1500.00", "3000.00"),
    ])

    assert [m.item.description for m in result.items] == ["Laptop", "Mouse"]


def test_row_conflict_is_resolved_by_arithmetic():
    text = "Description Qty Unit Price Total\nLaptop 2 1500.00 3000.00\n"
    # Gemini misread the quantity; its row no longer multiplies out.
    result = merged_rows(text, [item(
        "Laptop", "3", "1500.00", "3000.00", evidence="Laptop 2 1500.00 3000.00",
    )])

    # The quantity "3" is not in the evidence, so the row is ungrounded and
    # rules win without any conflict.
    assert result.items[0].item.quantity == "2"
    assert result.items[0].source == FieldSource.RULES_ONLY


def test_row_conflict_between_two_grounded_rows_prefers_the_consistent_one():
    # Both rows are grounded in the text, but only one multiplies out.
    text = (
        "Description Qty Unit Price Total\n"
        "Cable 2 5.00 10.00 3\n"
    )
    rules_row = type("C", (), dict(
        description="Cable", quantity="3", unit_price="5.00", line_total="10.00",
        evidence="Cable 2 5.00 10.00 3",
    ))()
    gemini_row = item("Cable", "2", "5.00", "10.00", evidence="Cable 2 5.00 10.00 3")

    result = merge_items([rules_row], [gemini_row], text, gemini_ok=True)

    assert result.items[0].item.quantity == "2"
    assert result.items[0].source == FieldSource.CONFLICT_RESOLVED_GEMINI
    assert "FIELD_CONFLICT_RESOLVED:items.0:GEMINI:ARITHMETIC" in result.warnings


def test_unresolvable_row_conflict_keeps_rules_and_warns_with_the_final_index():
    # Neither reading multiplies out (2 x 5.00 and 3 x 5.00 are both != 11.00),
    # so arithmetic cannot decide and the conflict must stay visible.
    text = (
        "Description Qty Unit Price Total\n"
        "Mouse 1 5.00 5.00\n"
        "Cable 2 3 5.00 11.00\n"
    )
    rules_rows = [
        type("C", (), dict(description="Mouse", quantity="1", unit_price="5.00",
                           line_total="5.00", evidence="Mouse 1 5.00 5.00"))(),
        type("C", (), dict(description="Cable", quantity="2", unit_price="5.00",
                           line_total="11.00", evidence="Cable 2 3 5.00 11.00"))(),
    ]
    gemini = [
        item("Mouse", "1", "5.00", "5.00"),
        item("Cable", "3", "5.00", "11.00", evidence="Cable 2 3 5.00 11.00"),
    ]

    result = merge_items(rules_rows, gemini, text, gemini_ok=True)

    assert result.items[1].source == FieldSource.CONFLICT_RULES_KEPT
    assert result.items[1].item.quantity == "2"                 # rules kept
    assert "FIELD_CONFLICT:items.1.quantity" in result.warnings  # index of the row
    assert result.items[1].scores["quantity"] == CONF_CONFLICT
    assert result.items[1].scores["description"] == CONF_AGREE   # unchanged fields keep theirs


def test_without_gemini_rows_all_rows_are_rules_only():
    """Rules-alone rows are scored on their own evidence (AI-01 M2-10), not a
    flat 0.75: a row whose quantity x price = total is strongly supported."""

    from ai.confidence import ITEM_DESCRIPTION, ITEM_NUMBERS_CONSISTENT

    result = merged_rows(INVOICE_TEXT, None, gemini_ok=False)

    assert [m.source for m in result.items] == [FieldSource.RULES_ONLY] * 2
    assert result.items[0].scores["line_total"] == ITEM_NUMBERS_CONSISTENT
    assert result.items[0].scores["description"] == ITEM_DESCRIPTION


def test_gemini_only_rows_when_rules_found_nothing():
    text = "Item list\nLaptop 2 1500.00 3000.00\n"
    result = merge_items([], [item("Laptop", "2", "1500.00", "3000.00")], text, gemini_ok=True)

    assert len(result.items) == 1
    assert result.items[0].source == FieldSource.GEMINI_ONLY
    assert result.items[0].scores["description"] == CONF_GEMINI_ONLY


def test_space_between_quantity_and_price_is_not_a_thousands_separator():
    """Regression: '3 100.00' was read as one number, so a correct row was rejected."""

    text = "Description Qty Unit Price Total\nMouse 3 100.00 300.00\n"
    result = merged_rows(text, [item("Mouse", "3", "100.00", "300.00")])

    assert result.warnings == []
    assert result.items[0].source == FieldSource.BOTH_AGREE


def test_scan_noise_on_a_description_is_not_a_conflict():
    """Regression (found in the live run): Gemini copies 'Power Adapter,' verbatim
    from the OCR text while the rules strip the stray delimiter. Both sources are
    normalized the same way, so the row is an agreement, not a conflict."""

    text = "Description Qty Unit Price Total\nPower Adapter, 6 20.00 120.00\n"
    result = merged_rows(text, [item(
        "Power Adapter,", "6", "20.00", "120.00", evidence="Power Adapter, 6 20.00 120.00",
    )])

    assert result.warnings == []
    assert result.items[0].source == FieldSource.BOTH_AGREE
    assert result.items[0].item.description == "Power Adapter"


def test_spaced_thousands_in_a_header_amount_are_still_grounded():
    text = "Grand Total: 1 234,50"

    assert is_grounded("total_amount", "1234.50", "Grand Total: 1 234,50", text)


def test_both_readings_of_spaced_digits_are_available():
    from ai.hybrid_merge import amount_values

    assert {"3100.00", "3.00", "100.00"} <= amount_values("3 100.00")


def test_quantities_are_compared_numerically():
    text = "Description Qty Unit Price Total\nSand 2.5 4.00 10.00\n"
    result = merged_rows(text, [item("Sand", "2.50", "4.00", "10.00", evidence="Sand 2.5 4.00 10.00")])

    assert result.items[0].source == FieldSource.BOTH_AGREE
