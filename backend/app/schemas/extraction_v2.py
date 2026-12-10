
"""Backend contract for AI extraction v2 (BE-02-J)."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


DocumentLanguage = Literal["en", "ar", "mixed"]

EvidenceTarget = Literal["FIELD", "LINE_ITEM"]


class EvidenceBox(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(ge=1)

    bbox: tuple[float, float, float, float]

    text: str = ""

    @model_validator(mode="after")
    def validate_bbox(self):
        x0, y0, x1, y1 = self.bbox

        if not (
            0 <= x0 < x1 <= 1
            and 0 <= y0 < y1 <= 1
        ):
            raise ValueError(
                "Evidence coordinates must form a valid "
                "normalized bounding box."
            )

        return self


class ExtractionFieldDetail(BaseModel):
    model_config = ConfigDict(extra="forbid")

    value: str | None = None

    confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    raw_confidence: float | None = Field(
        default=None,
        ge=0,
        le=1,
    )

    method: str = "MISSING"

    reasons: list[str] = Field(
        default_factory=list,
    )

    evidence: list[EvidenceBox] = Field(
        default_factory=list,
    )


class ExtractionLineEvidence(BaseModel):
    model_config = ConfigDict(extra="forbid")

    line_no: int = Field(ge=1)

    evidence: list[EvidenceBox] = Field(
        default_factory=list,
    )

    reasons: list[str] = Field(
        default_factory=list,
    )


class ExtractionV2Metadata(BaseModel):
    model_config = ConfigDict(extra="ignore")

    contract_version: Literal[2] = 2

    language: DocumentLanguage | None = None

    ocr_engine: dict[str, str] | None = None

    extraction_profile: str | None = None

    model_versions: dict[str, str] = Field(
        default_factory=dict,
    )

    fields: dict[str, ExtractionFieldDetail] = Field(
        default_factory=dict,
    )

    line_evidence: list[ExtractionLineEvidence] = Field(
        default_factory=list,
    )

    @property
    def po_reference(self) -> str | None:
        detail = self.fields.get("po_reference")

        return detail.value if detail else None
