
"""Unit tests for B-03 extracted data persistence.

All database operations are simulated. PostgreSQL is not required.
"""

from contextlib import contextmanager
from decimal import Decimal
from uuid import uuid4

import pytest

from app.schemas.documents import (
    DocumentType,
    ExtractionMethod,
    ExtractionOutcome,
    ExtractionResult,
    FieldConfidence,
    InvoiceData,
    LineItem,
    PurchaseOrderData,
)

from app.services import extracted_data_persistence_service as service


class FakeResult:
    def __init__(self, row=None, value=None):
        self.row = row
        self.value = value

    def mappings(self):
        return self

    def first(self):
        return self.row

    def scalar_one_or_none(self):
        return self.value


class FakeSession:
    """Record executed SQL and simulate database responses."""

    def __init__(self, document_type="INVOICE", status="PROCESSING"):
        self.document_type = document_type
        self.status = status
        self.record_id = uuid4()
        self.statements = []
        self.fail_on_item = False

    def execute(self, statement, params=None):
        sql = str(statement)
        params = params or {}
        self.statements.append((sql, params))

        if "FROM documents" in sql:
            return FakeResult(
                row={
                    "doc_type": self.document_type,
                    "status": self.status,
                }
            )

        if "INSERT INTO invoices" in sql:
            return FakeResult(value=self.record_id)

        if "INSERT INTO purchase_orders" in sql:
            return FakeResult(value=self.record_id)

        if (
            self.fail_on_item
            and (
                "INSERT INTO invoice_items" in sql
                or "INSERT INTO po_items" in sql
            )
        ):
            raise RuntimeError("Simulated database insertion failure")

        return FakeResult()


@pytest.fixture
def fake_database(monkeypatch):
    """Replace the database session factory with a fake transaction."""

    session = FakeSession()
    transaction = {
        "committed": False,
        "rolled_back": False,
    }

    class FakeFactory:
        @contextmanager
        def begin(self):
            try:
                yield session
            except Exception:
                transaction["rolled_back"] = True
                raise
            else:
                transaction["committed"] = True

    monkeypatch.setattr(
        service,
        "get_session_factory",
        lambda: FakeFactory(),
    )

    return session, transaction


def make_invoice(outcome=ExtractionOutcome.SUCCESS):
    return ExtractionResult(
        document_type=DocumentType.INVOICE,
        outcome=outcome,
        method=ExtractionMethod.MOCK,
        invoice=InvoiceData(
            invoice_number="INV-100",
            supplier_name="Example Supplier",
            currency="egp",
            subtotal=Decimal("100.00"),
            tax_amount=Decimal("14.00"),
            total_amount=Decimal("114.00"),
            line_items=[
                LineItem(
                    description="Item A",
                    quantity=Decimal("2"),
                    unit_price=Decimal("30.00"),
                    line_total=Decimal("60.00"),
                ),
                LineItem(
                    description="Item B",
                    quantity=Decimal("1"),
                    unit_price=Decimal("40.00"),
                    line_total=Decimal("40.00"),
                ),
            ],
        ),
        confidences=[
            FieldConfidence(field="invoice_number", score=0.95)
        ],
    )


def make_po(outcome=ExtractionOutcome.SUCCESS):
    return ExtractionResult(
        document_type=DocumentType.PO,
        outcome=outcome,
        method=ExtractionMethod.MOCK,
        purchase_order=PurchaseOrderData(
            po_number="PO-200",
            supplier_name="Example Supplier",
            currency="USD",
            total_amount=Decimal("250.00"),
            line_items=[
                LineItem(
                    description="Laptop",
                    quantity=Decimal("1"),
                    unit_price=Decimal("250.00"),
                    line_total=Decimal("250.00"),
                )
            ],
        ),
    )


def find_statements(session, sql_fragment):
    return [
        (sql, params)
        for sql, params in session.statements
        if sql_fragment in sql
    ]


def test_invoice_persistence(fake_database):
    session, transaction = fake_database

    document_id = uuid4()
    company_id = uuid4()

    result = service.persist_extraction(
        document_id,
        company_id,
        make_invoice(),
    )

    assert result.document_id == document_id
    assert result.record_id == session.record_id
    assert result.record_type == DocumentType.INVOICE
    assert result.line_items_saved == 2
    assert transaction["committed"]

    assert len(find_statements(session, "INSERT INTO invoices")) == 1
    assert len(find_statements(session, "INSERT INTO invoice_items")) == 2


def test_purchase_order_persistence(fake_database):
    session, transaction = fake_database
    session.document_type = "PO"

    result = service.persist_extraction(
        uuid4(),
        uuid4(),
        make_po(),
    )

    assert result.record_type == DocumentType.PO
    assert result.line_items_saved == 1
    assert transaction["committed"]

    assert len(find_statements(session, "INSERT INTO purchase_orders")) == 1
    assert len(find_statements(session, "INSERT INTO po_items")) == 1


def test_invoice_line_numbers(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    items = find_statements(session, "INSERT INTO invoice_items")

    assert [params["line_no"] for _, params in items] == [1, 2]


def test_currency_normalized_to_uppercase(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    invoice_insert = find_statements(session, "INSERT INTO invoices")[0]

    assert invoice_insert[1]["currency"] == "EGP"


def test_decimal_precision_preserved(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    invoice_insert = find_statements(session, "INSERT INTO invoices")[0]

    assert invoice_insert[1]["total_amount"] == Decimal("114.00")


def test_confidence_scores_saved(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    invoice_insert = find_statements(session, "INSERT INTO invoices")[0]

    assert '"invoice_number"' in invoice_insert[1]["field_confidence"]
    assert '"score": 0.95' in invoice_insert[1]["field_confidence"]


def test_company_is_used_in_document_query(fake_database):
    session, _ = fake_database
    company_id = uuid4()
    document_id = uuid4()

    service.persist_extraction(
        document_id,
        company_id,
        make_invoice(),
    )

    sql, params = find_statements(session, "FROM documents")[0]

    assert "company_id = :company_id" in sql
    assert "FOR UPDATE" in sql
    assert params["company_id"] == company_id
    assert params["document_id"] == document_id


def test_failed_extraction_rejected(fake_database):
    session, transaction = fake_database

    extraction = ExtractionResult(
        document_type=DocumentType.INVOICE,
        outcome=ExtractionOutcome.FAILED,
        method=ExtractionMethod.MOCK,
    )

    with pytest.raises(service.ExtractionPersistenceError):
        service.persist_extraction(uuid4(), uuid4(), extraction)

    assert session.statements == []
    assert not transaction["committed"]


def test_missing_invoice_payload_rejected(fake_database):
    extraction = ExtractionResult(
        document_type=DocumentType.INVOICE,
        outcome=ExtractionOutcome.PARTIAL,
        method=ExtractionMethod.MOCK,
    )

    with pytest.raises(service.ExtractionPersistenceError):
        service.persist_extraction(uuid4(), uuid4(), extraction)


def test_wrong_document_type_rejected(fake_database):
    session, transaction = fake_database
    session.document_type = "PO"

    with pytest.raises(service.ExtractionPersistenceError):
        service.persist_extraction(uuid4(), uuid4(), make_invoice())

    assert transaction["rolled_back"]
    assert not transaction["committed"]


@pytest.mark.parametrize(
    "status",
    ["UPLOADED", "APPROVED", "REVIEWED"],
)
def test_ineligible_status_rejected(fake_database, status):
    session, transaction = fake_database
    session.status = status

    with pytest.raises(service.ExtractionPersistenceError):
        service.persist_extraction(uuid4(), uuid4(), make_invoice())

    assert transaction["rolled_back"]


def test_line_item_failure_rolls_back(fake_database):
    session, transaction = fake_database
    session.fail_on_item = True

    with pytest.raises(
        RuntimeError,
        match="Simulated database insertion failure",
    ):
        service.persist_extraction(uuid4(), uuid4(), make_invoice())

    assert transaction["rolled_back"]
    assert not transaction["committed"]


def test_existing_line_items_are_replaced(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    deletes = find_statements(session, "DELETE FROM invoice_items")
    inserts = find_statements(session, "INSERT INTO invoice_items")

    assert len(deletes) == 1
    assert len(inserts) == 2
    assert session.statements.index(deletes[0]) < session.statements.index(
        inserts[0]
    )


def test_upsert_uses_document_unique_constraint(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    sql, _ = find_statements(session, "INSERT INTO invoices")[0]

    assert "ON CONFLICT (document_id)" in sql
    assert "DO UPDATE" in sql
    assert "RETURNING id" in sql


def test_partial_extraction_can_be_persisted(fake_database):
    session, transaction = fake_database

    result = service.persist_extraction(
        uuid4(),
        uuid4(),
        make_invoice(outcome=ExtractionOutcome.PARTIAL),
    )

    assert result.line_items_saved == 2
    assert transaction["committed"]

@pytest.mark.parametrize(
    ("original", "expected"),
    [
        (" inv-001 ", "INV001"),
        ("PO-2026/100", "PO2026100"),
        ("  ab 123 ", "AB123"),
        ("", None),
        (None, None),
        ("---", None),
    ],
)
def test_normalize_number(original, expected):
    assert service.normalize_number(original) == expected


@pytest.mark.parametrize(
    ("original", "expected"),
    [
        (" Acme   Trading ", "ACME TRADING"),
        ("alpha supplier", "ALPHA SUPPLIER"),
        ("  ABC   LTD  ", "ABC LTD"),
        ("", None),
        (None, None),
    ],
)
def test_normalize_supplier(original, expected):
    assert service.normalize_supplier(original) == expected


def test_invoice_normalized_values_are_persisted(fake_database):
    session, _ = fake_database

    service.persist_extraction(uuid4(), uuid4(), make_invoice())

    _, params = find_statements(
        session, "INSERT INTO invoices"
    )[0]

    assert params["normalized_number"] == "INV100"
    assert params["normalized_supplier"] == "EXAMPLE SUPPLIER"


def test_po_normalized_values_are_persisted(fake_database):
    session, _ = fake_database
    session.document_type = "PO"

    service.persist_extraction(uuid4(), uuid4(), make_po())

    _, params = find_statements(
        session, "INSERT INTO purchase_orders"
    )[0]

    assert params["normalized_number"] == "PO200"
    assert params["normalized_supplier"] == "EXAMPLE SUPPLIER"

# B-03: Numeric precision and additional safety tests


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("subtotal", "1000000000000.00"),
        ("tax_amount", "1.001"),
        ("discount_amount", "0.009"),
        ("total_amount", "999999999999.999"),
    ],
)
def test_invoice_numeric_limits_rejected_before_session(
    fake_database, field, bad_value
):
    session, transaction = fake_database
    extraction = make_invoice()
    setattr(extraction.invoice, field, Decimal(bad_value))

    with pytest.raises(service.ExtractionPersistenceError, match=field):
        service.persist_extraction(uuid4(), uuid4(), extraction)

    assert not session.statements
    assert not transaction["committed"]
    assert not transaction["rolled_back"]


@pytest.mark.parametrize(
    ("field", "bad_value"),
    [
        ("quantity", "999999999999999.9999"),
        ("quantity", "1000000000000000.000"),
        ("unit_price", "10000000000.0000"),
        ("unit_price", "1.00001"),
        ("line_total", "1000000000000"),
        ("line_total", "2.123"),
    ],
)
@pytest.mark.parametrize("kind", ["INVOICE", "PO"])
def test_line_item_numeric_limits_rejected_before_session(
    fake_database, kind, field, bad_value
):
    session, transaction = fake_database
    session.document_type = kind

    extraction = make_invoice() if kind == "INVOICE" else make_po()
    data = (
        extraction.invoice
        if kind == "INVOICE"
        else extraction.purchase_order
    )

    setattr(data.line_items[0], field, Decimal(bad_value))

    with pytest.raises(service.ExtractionPersistenceError, match=field):
        service.persist_extraction(uuid4(), uuid4(), extraction)

    assert not session.statements
    assert not transaction["committed"]


@pytest.mark.parametrize("kind", ["INVOICE", "PO"])
def test_boundary_maximum_values_are_accepted(fake_database, kind):
    session, transaction = fake_database
    session.document_type = kind

    extraction = make_invoice() if kind == "INVOICE" else make_po()
    data = (
        extraction.invoice
        if kind == "INVOICE"
        else extraction.purchase_order
    )

    data.total_amount = Decimal("999999999999.99")
    data.line_items[0].quantity = Decimal("999999999999999.999")
    data.line_items[0].unit_price = Decimal("9999999999.9999")
    data.line_items[0].line_total = Decimal("999999999999.99")

    service.persist_extraction(uuid4(), uuid4(), extraction)

    assert transaction["committed"]


def test_trailing_decimal_zeroes_are_valid(fake_database):
    _, transaction = fake_database
    extraction = make_invoice()

    extraction.invoice.total_amount = Decimal("114.0000")
    extraction.invoice.line_items[0].quantity = Decimal("2.00000")

    service.persist_extraction(uuid4(), uuid4(), extraction)

    assert transaction["committed"]


@pytest.mark.parametrize("kind", ["INVOICE", "PO"])
def test_purchase_or_invoice_currency_is_ascii_letters(
    fake_database, kind
):
    session, transaction = fake_database
    session.document_type = kind

    extraction = make_invoice() if kind == "INVOICE" else make_po()
    data = (
        extraction.invoice
        if kind == "INVOICE"
        else extraction.purchase_order
    )

    data.currency = "12A"

    with pytest.raises(
        service.ExtractionPersistenceError,
        match="currency",
    ):
        service.persist_extraction(uuid4(), uuid4(), extraction)

    assert not session.statements
    assert not transaction["committed"]


def test_purchase_order_total_precision_rejected(fake_database):
    session, transaction = fake_database
    session.document_type = "PO"

    extraction = make_po()
    extraction.purchase_order.total_amount = Decimal("1000000000000.00")

    with pytest.raises(
        service.ExtractionPersistenceError,
        match="total_amount",
    ):
        service.persist_extraction(uuid4(), uuid4(), extraction)

    assert not session.statements
    assert not transaction["committed"]


def test_precision_validator_accepts_null_and_zero():
    service._validate_decimal(None, "amount", 14, 2)
    service._validate_decimal(Decimal("0"), "amount", 14, 2)
    service._validate_decimal(Decimal("1.2300"), "amount", 14, 2)


def test_precision_validator_rejects_nonfinite_values():
    for value in (Decimal("NaN"), Decimal("Infinity")):
        with pytest.raises(service.ExtractionPersistenceError):
            service._validate_decimal(value, "amount", 14, 2)


def test_missing_document_is_rejected_and_rolled_back(
    fake_database, monkeypatch
):
    session, transaction = fake_database
    original_execute = session.execute

    def no_document(statement, params=None):
        if "FROM documents" in str(statement):
            session.statements.append((str(statement), params or {}))
            return FakeResult(row=None)
        return original_execute(statement, params)

    monkeypatch.setattr(session, "execute", no_document)

    with pytest.raises(
        service.ExtractionPersistenceError,
        match="not found",
    ):
        service.persist_extraction(uuid4(), uuid4(), make_invoice())

    assert transaction["rolled_back"]
    assert not find_statements(session, "INSERT INTO invoices")


def test_upsert_cannot_update_different_company(
    fake_database, monkeypatch
):
    session, transaction = fake_database
    original_execute = session.execute

    def upsert_rejected(statement, params=None):
        if "INSERT INTO invoices" in str(statement):
            session.statements.append((str(statement), params or {}))
            return FakeResult(value=None)
        return original_execute(statement, params)

    monkeypatch.setattr(session, "execute", upsert_rejected)

    with pytest.raises(
        service.ExtractionPersistenceError,
        match="could not be saved",
    ):
        service.persist_extraction(uuid4(), uuid4(), make_invoice())

    assert transaction["rolled_back"]
    assert not find_statements(session, "DELETE FROM invoice_items")
