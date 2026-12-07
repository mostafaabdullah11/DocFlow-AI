"""DocFlow AI <-> Backend extraction contract (Pydantic v2).

Documented in docs/ai/extraction-contract.md and docs/ai/fields.md. The
contract is implemented and tested on the AI side; formal Backend sign-off is
still pending (no approval record exists in the repository).
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator


def _decimal_string(value: str) -> str:
    if not isinstance(value, str):
        raise ValueError("decimal values must be JSON strings")
    if not value or value != value.strip() or ',' in value:
        raise ValueError("expected a canonical decimal string, without commas")
    try:
        amount = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError("invalid decimal string") from exc
    if not amount.is_finite():
        raise ValueError("non-finite decimal value")
    if value.startswith('+') or 'e' in value.lower():
        raise ValueError("use plain decimal notation")
    return value


def _money_string(value: str) -> str:
    value = _decimal_string(value)
    if Decimal(value).as_tuple().exponent < -2:
        raise ValueError("monetary amounts support at most two decimal places in MVP")
    return f"{Decimal(value):.2f}"


DecimalString = Annotated[str, AfterValidator(_decimal_string)]
MoneyString = Annotated[str, AfterValidator(_money_string)]


class DocumentType(str, Enum):
    INVOICE = "INVOICE"
    PO = "PO"


class Outcome(str, Enum):
    SUCCESS = "SUCCESS"
    PARTIAL = "PARTIAL"
    FAILED = "FAILED"


class Header(BaseModel):
    model_config = ConfigDict(extra="forbid")
    number: str | None = None
    supplier_name: str | None = None
    date: str | None = None
    currency: str | None = None
    subtotal: MoneyString | None = None
    tax_amount: MoneyString | None = None
    discount_amount: MoneyString | None = None
    total_amount: MoneyString | None = None

    @field_validator("date")
    @classmethod
    def validate_date(cls, value: str | None) -> str | None:
        if value is not None:
            try:
                parsed = date.fromisoformat(value)
            except (ValueError, TypeError) as exc:
                raise ValueError("date must be YYYY-MM-DD") from exc
            if parsed.isoformat() != value:
                raise ValueError("date must be canonical YYYY-MM-DD")
        return value

    @field_validator("currency")
    @classmethod
    def validate_currency(cls, value: str | None) -> str | None:
        if value is not None and (len(value) != 3 or not value.isascii() or not value.isalpha() or value != value.upper()):
            raise ValueError("currency must be a 3-letter uppercase ISO-style code")
        return value


class LineItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    line_no: int = Field(ge=1)
    description: str | None = None
    quantity: DecimalString | None = None
    unit_price: MoneyString | None = None
    line_total: MoneyString | None = None


class ExtractionMode(str, Enum):
    """Which extraction sources the caller asked for."""

    RULES_ONLY = "RULES_ONLY"
    GEMINI_ONLY = "GEMINI_ONLY"
    HYBRID = "HYBRID"


class ExecutionStatus(str, Enum):
    """Which sources actually ran. This is NOT document correctness (see Outcome)."""

    RULES_ONLY = "RULES_ONLY"
    GEMINI_ONLY = "GEMINI_ONLY"
    HYBRID_COMPLETED = "HYBRID_COMPLETED"  # rules and Gemini both produced a result
    HYBRID_DEGRADED = "HYBRID_DEGRADED"    # Hybrid requested, Gemini failed or was skipped
    # No extraction source ran: the document could not be read, held no text,
    # or GEMINI_ONLY was requested without an authorized Gemini.
    NOT_EXECUTED = "NOT_EXECUTED"


class TextSource(str, Enum):
    """How the text that extraction worked on was obtained."""

    PDF_TEXT = "PDF_TEXT"   # embedded PDF text layer only
    OCR = "OCR"             # Tesseract only (scanned PDF pages or an image)
    MIXED = "MIXED"         # some pages from the text layer, some from OCR
    NONE = "NONE"           # no usable text


class FieldSource(str, Enum):
    """Where the final value of a field came from."""

    BOTH_AGREE = "BOTH_AGREE"
    RULES_ONLY = "RULES_ONLY"          # Gemini did not confirm it
    GEMINI_ONLY = "GEMINI_ONLY"        # rules did not find it
    CONFLICT_RULES_KEPT = "CONFLICT_RULES_KEPT"            # unresolved, needs review
    CONFLICT_RESOLVED_RULES = "CONFLICT_RESOLVED_RULES"
    CONFLICT_RESOLVED_GEMINI = "CONFLICT_RESOLVED_GEMINI"
    MISSING = "MISSING"


class SourceStatus(BaseModel):
    """Execution record of one extraction source. Never holds secrets."""

    model_config = ConfigDict(extra="forbid")
    executed: bool = False
    ok: bool = False
    error: str | None = None   # sanitized, e.g. 'ServerError:503'
    attempts: int = 0          # API attempts, including retries (Gemini only)
    latency_ms: int | None = None
    header_fields: int = 0
    items: int = 0
    cached: bool = False       # served from an evaluation replay cache, no API call
    model: str | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    thought_tokens: int | None = None


class DocumentInfo(BaseModel):
    """What the input document was and how its text was read. Never holds content."""

    model_config = ConfigDict(extra="forbid")
    format: str | None = None          # PDF | JPEG | PNG, confirmed from content
    pages: int = 0
    embedded_text_pages: int = 0       # read from the PDF text layer
    ocr_pages: int = 0                 # read by Tesseract
    empty_pages: int = 0               # no text found
    failed_pages: list[int] = Field(default_factory=list)   # OCR failed on these pages
    text_source: TextSource = TextSource.NONE
    error: str | None = None           # failure code when the document was unreadable


class ExtractionMetadata(BaseModel):
    """How a result was produced. Optional extension of ExtractionResult."""

    model_config = ConfigDict(extra="forbid")
    mode: ExtractionMode
    execution: ExecutionStatus
    rules: SourceStatus = Field(default_factory=SourceStatus)
    gemini: SourceStatus = Field(default_factory=SourceStatus)
    field_sources: dict[str, FieldSource] = Field(default_factory=dict)
    review_required: bool = False
    review_reasons: list[str] = Field(default_factory=list)
    # Set by process_document (absent for text-only process_text results).
    document: DocumentInfo | None = None


class ExtractionResult(BaseModel):
    model_config = ConfigDict(extra="forbid")
    document_type: DocumentType
    header: Header
    items: list[LineItem] = Field(default_factory=list)
    field_confidence: dict[str, float] = Field(default_factory=dict)
    ocr_text: str = ""
    outcome: Outcome
    warnings: list[str] = Field(default_factory=list)
    # Backward-compatible extension: absent for results built by older callers.
    extraction: ExtractionMetadata | None = None

    @field_validator("field_confidence")
    @classmethod
    def validate_scores(cls, value: dict[str, float]) -> dict[str, float]:
        for field_name, score in value.items():
            if not (0 <= score <= 1):
                raise ValueError(f"invalid heuristic score for {field_name}")
        return value
