"""Persistence helpers for AI extraction contract v2."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import text

from app.schemas.extraction_v2 import (
    EvidenceBox,
    ExtractionV2Metadata,
)


def valid_database_bbox(evidence: EvidenceBox) -> bool:
    precision = Decimal("0.00001")

    x0, y0, x1, y1 = (
        Decimal(str(value)).quantize(precision)
        for value in evidence.bbox
    )

    return (
        0 <= x0 < x1 <= 1
        and 0 <= y0 < y1 <= 1
    )


def insert_evidence(
    session,
    *,
    company,
    document_id,
    extraction_run: int,
    target: str,
    field_name: str,
    evidence: EvidenceBox,
    line_item_id: UUID | None = None,
    method: str | None = None,
    confidence: float | None = None,
    raw_confidence: float | None = None,
    reasons: list[str] | None = None,
) -> bool:

    if not valid_database_bbox(evidence):
        return False

    x0, y0, x1, y1 = evidence.bbox

    session.execute(
        text("""
            INSERT INTO extraction_evidence (
                company_id,
                document_id,
                target,
                field_name,
                line_item_id,
                page,
                bbox_x0,
                bbox_y0,
                bbox_x1,
                bbox_y1,
                source_text,
                method,
                confidence,
                raw_confidence,
                reasons,
                extraction_run
            )
            VALUES (
                :company,
                :document,
                :target,
                :field_name,
                :line_item_id,
                :page,
                :x0,
                :y0,
                :x1,
                :y1,
                :source_text,
                :method,
                :confidence,
                :raw_confidence,
                CAST(:reasons AS TEXT[]),
                :extraction_run
            )
        """),
        {
            "company": company,
            "document": document_id,
            "target": target,
            "field_name": field_name,
            "line_item_id": line_item_id,
            "page": evidence.page,
            "x0": x0,
            "y0": y0,
            "x1": x1,
            "y1": y1,
            "source_text": evidence.text,
            "method": method,
            "confidence": confidence,
            "raw_confidence": raw_confidence,
            "reasons": reasons or [],
            "extraction_run": extraction_run,
        },
    )

    return True


def persist_extraction_v2(
    session,
    company,
    document_id,
    kind: str,
    metadata: ExtractionV2Metadata,
    extraction_run: int,
    *,
    line_item_ids: dict[int, UUID] | None = None,
) -> dict[str, int]:

    if extraction_run < 1:
        raise ValueError(
            "Extraction run must be positive."
        )

    if kind not in {"INVOICE", "PO"}:
        raise ValueError(
            "Unsupported document type."
        )

    line_item_ids = line_item_ids or {}

    saved = 0
    skipped = 0

    session.execute(
        text("""
            UPDATE documents
            SET language = :language
            WHERE company_id = :company
              AND id = :document
        """),
        {
            "company": company,
            "document": document_id,
            "language": metadata.language,
        },
    )

    if kind == "INVOICE":
        session.execute(
            text("""
                UPDATE invoices
                SET po_reference = :po_reference
                WHERE company_id = :company
                  AND document_id = :document
                  AND NOT EXISTS (
                      SELECT 1 FROM field_corrections c
                      WHERE c.company_id = :company AND c.document_id = :document
                        AND c.field_name = 'po_reference'
                  )
            """),
            {
                "company": company,
                "document": document_id,
                "po_reference": metadata.po_reference,
            },
        )

    for field_name, detail in metadata.fields.items():

        for evidence in detail.evidence:

            inserted = insert_evidence(
                session,
                company=company,
                document_id=document_id,
                extraction_run=extraction_run,
                target="FIELD",
                field_name=field_name,
                evidence=evidence,
                method=detail.method,
                confidence=detail.confidence,
                raw_confidence=detail.raw_confidence,
                reasons=detail.reasons,
            )

            if inserted:
                saved += 1
            else:
                skipped += 1

    for line in metadata.line_evidence:

        for evidence in line.evidence:

            inserted = insert_evidence(
                session,
                company=company,
                document_id=document_id,
                extraction_run=extraction_run,
                target="LINE_ITEM",
                field_name=f"items[{line.line_no}]",
                line_item_id=line_item_ids.get(
                    line.line_no
                ),
                evidence=evidence,
                reasons=line.reasons,
            )

            if inserted:
                saved += 1
            else:
                skipped += 1

    return {
        "saved": saved,
        "skipped": skipped,
    }