import pytest
from pydantic import ValidationError
from ai.schemas import DocumentType, Header, LineItem, ExtractionResult, Outcome


def test_valid_contract_and_decimal_output():
    doc = ExtractionResult(
        document_type=DocumentType.INVOICE,
        header=Header(number="INV-1", date="2026-10-20", currency="EGP", total_amount="1600"),
        items=[LineItem(line_no=1, description="Keyboard", quantity="2", unit_price="500", line_total="1000")],
        outcome=Outcome.PARTIAL,
    )
    data = doc.model_dump(mode="json")
    assert data["header"]["total_amount"] == "1600.00"
    assert data["items"][0]["unit_price"] == "500.00"
    assert data["document_type"] == "INVOICE"


@pytest.mark.parametrize("bad", ["20/10/2026", "2026-02-30"])
def test_invalid_date_rejected(bad):
    with pytest.raises(ValidationError):
        Header(date=bad)


def test_float_money_rejected():
    with pytest.raises(ValidationError):
        Header(total_amount=12.75)


def test_invalid_currency_rejected():
    with pytest.raises(ValidationError):
        Header(currency="egp")


def test_confidence_out_of_range_rejected():
    with pytest.raises(ValidationError):
        ExtractionResult(document_type="INVOICE", header=Header(), outcome="FAILED", field_confidence={"header.number": 1.3})
