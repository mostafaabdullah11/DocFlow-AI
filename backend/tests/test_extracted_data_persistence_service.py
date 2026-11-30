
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
