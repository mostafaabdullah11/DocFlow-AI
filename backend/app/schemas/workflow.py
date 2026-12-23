from datetime import date
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    field_validator,
)


Money = Annotated[
    Decimal,
    Field(
        max_digits=14,
        decimal_places=2,
        allow_inf_nan=False,
    ),
]

Quantity = Annotated[
    Decimal,
    Field(
        max_digits=18,
        decimal_places=3,
        allow_inf_nan=False,
    ),
]

UnitPrice = Annotated[
    Decimal,
    Field(
        max_digits=14,
        decimal_places=4,
        allow_inf_nan=False,
    ),
]


class WorkflowModel(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )


class EditableLineItem(WorkflowModel):
    description: str | None = Field(
        default=None,
        max_length=2000,
    )

    quantity: Quantity | None = None
    unit_price: UnitPrice | None = None
    line_total: Money | None = None


class EditableDocumentData(WorkflowModel):
    number: str | None = Field(
        default=None,
        max_length=255,
    )

    supplier_name: str | None = Field(
        default=None,
        max_length=500,
    )

    po_reference: str | None = Field(default=None, max_length=255)

    business_date: date | None = None
    currency: str | None = None

    subtotal: Money | None = None
    tax_amount: Money | None = None
    discount_amount: Money | None = None
    total_amount: Money | None = None

    items: list[EditableLineItem] = Field(
        default_factory=list,
        max_length=500,
    )

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value):

        if value is None or not value:
            return None

        value = value.upper()

        if (
            len(value) != 3
            or not value.isascii()
            or not value.isalpha()
        ):
            raise ValueError(
                "Currency must contain three letters."
            )

        return value


class RevisionRequest(WorkflowModel):
    revision: AwareDatetime


class SaveDocumentRequest(RevisionRequest):
    data: EditableDocumentData

    # Optional: an empty note is allowed when saving verified data.
    note: str = Field(
        default="",
        max_length=500,
    )


class MatchRequest(RevisionRequest):
    invoice_document_id: UUID
    po_document_id: UUID