
"""Shared builders and stubs for hybrid-extraction tests (no network, no SDK)."""

from ai.llm_extractor import CallInfo, LLMDocument, LLMField, LLMHeader, LLMItem

HEADER_NAMES = tuple(LLMHeader.model_fields)

INVOICE_TEXT = """INVOICE
Invoice No: INV-1
Supplier: ABC Supplies
Invoice Date: 20/10/2026
Currency: EGP

Description Qty Unit Price Total
Laptop 2 1500.00 3000.00
Mouse 3 100.00 300.00

Subtotal: 3300.00
Tax: 330.00
Total: 3630.00
"""


def field(value=None, evidence=None):
    return LLMField(value=value, evidence=evidence)


def item(description, quantity, unit_price, line_total, evidence=None, line_no=None):
    if evidence is None:
        evidence = f"{description} {quantity} {unit_price} {line_total}"

    return LLMItem(
        line_no=line_no,
        description=description,
        quantity=quantity,
        unit_price=unit_price,
        line_total=line_total,
        evidence=evidence,
    )


def document(items=(), document_type=None, **fields):
    """An LLMDocument whose header fields default to 'not found'."""

    values = {name: fields.get(name, field()) for name in HEADER_NAMES}

    return LLMDocument(document_type=document_type, items=list(items), **values)


def matching_document(items=None, **overrides):
    """What a perfect Gemini would return for INVOICE_TEXT."""

    fields = dict(
        number=field("INV-1", "Invoice No: INV-1"),
        supplier_name=field("ABC Supplies", "Supplier: ABC Supplies"),
        date=field("2026-10-20", "Invoice Date: 20/10/2026"),
        currency=field("EGP", "Currency: EGP"),
        subtotal=field("3300.00", "Subtotal: 3300.00"),
        tax_amount=field("330.00", "Tax: 330.00"),
        total_amount=field("3630.00", "Total: 3630.00"),
    )
    fields.update(overrides)

    if items is None:
        items = [
            item("Laptop", "2", "1500.00", "3000.00"),
            item("Mouse", "3", "100.00", "300.00"),
        ]

    return document(items=items, document_type="INVOICE", **fields)


class StubModel:
    """A Gemini stand-in that records calls and reports call metadata."""

    model = "stub-model"

    def __init__(self, result=None, error=None, info=None):
        self.result = result
        self.error = error
        self.calls = 0
        self.texts = []
        self.info = info or CallInfo(
            model="stub-model",
            attempts=1,
            latency_ms=12,
            input_tokens=100,
            output_tokens=50,
            thought_tokens=0,
        )
        self.last_call = None

    def extract_document(self, text, document_type):
        self.calls += 1
        self.texts.append(text)
        self.last_call = self.info

        if self.error is not None:
            raise self.error

        return self.result


class HeaderOnlyStub:
    """The original Phase 1 contract: extract_header only."""

    def __init__(self, result):
        self.result = result
        self.calls = 0

    def extract_header(self, text, document_type):
        self.calls += 1

        return self.result
