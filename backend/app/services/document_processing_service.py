
"""Database-backed document extraction processing service."""

from __future__ import annotations

import json
import logging
from uuid import UUID

from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_session_factory
from app.integrations.ai_adapter import AIAdapter
from app.integrations.fake_ai_adapter import FakeAIAdapter
from app.schemas.documents import (
    DocumentType,
    ExtractionOutcome,
)

logger = logging.getLogger(__name__)


class DocumentNotReadyError(Exception):
    """Document is missing or cannot be claimed for processing."""


def get_processing_adapter() -> AIAdapter:
    """Select an adapter without silently using fake AI in real mode."""

    mode = get_settings().AI_PROCESSING_MODE

    if mode == "fake":
        return FakeAIAdapter()

    raise RuntimeError(
        "Real AI adapter is not available on this branch yet."
    )


def process_document(
    document_id: UUID,
    company_id: UUID,
    adapter: AIAdapter | None = None,
    allow_retry: bool = False,
) -> ExtractionOutcome:
    """Claim, extract, and store a document's extraction result.

    The database claim prevents concurrent processing of the
    same document. Each database transaction uses its own session.

    This function is synchronous and should be executed by a
    background worker, not directly inside an async API route.
    """

    if adapter is None:
        adapter = get_processing_adapter()

    session_factory = get_session_factory()

    # ==========================================
    # STEP 1: CLAIM DOCUMENT ATOMICALLY
    # ==========================================

    with session_factory.begin() as session:
        row = session.execute(
            text(
                """
                UPDATE documents
                SET
                    status = 'PROCESSING',
                    extraction_outcome = NULL,
                    ai_raw = NULL,
                    ocr_text = NULL,
                    error_message = NULL,
                    updated_at = NOW()
                WHERE id = :document_id
                  AND company_id = :company_id
                  AND (
                      status = 'UPLOADED'
                      OR (
                          :allow_retry = TRUE
                          AND status = 'PENDING_REVIEW'
                          AND extraction_outcome = 'FAILED'
                      )
                  )
                RETURNING
                    doc_type,
                    original_filename,
                    file_data
                """
            ),
            {
                "document_id": document_id,
                "company_id": company_id,
                "allow_retry": allow_retry,
            },
        ).mappings().first()

        if row is None:
            raise DocumentNotReadyError(
                "Document was not found or is not eligible "
                "for processing."
            )

        document_type = DocumentType(row["doc_type"])
        filename = row["original_filename"]
        file_content = bytes(row["file_data"])

    # ==========================================
    # STEP 2: RUN AI EXTRACTION
    # ==========================================

    # Extraction runs outside the database transaction.
    try:
        result = adapter.extract(
            file_content=file_content,
            file_name=filename,
            document_type=document_type,
        )

        if result.document_type != document_type:
            raise ValueError(
                "AI adapter returned the wrong document type."
            )

        outcome = ExtractionOutcome(result.outcome)

        if outcome == ExtractionOutcome.FAILED:
            error_message = (
                "; ".join(
                    warning.message
                    for warning in result.warnings
                ) or "Document extraction failed."
            )
        else:
            error_message = None

        ai_raw = json.dumps(
            result.model_dump(mode="json")
        )

    except Exception:
        logger.exception(
            "Document extraction raised an exception: %s",
            document_id,
        )

        # Do not expose internal exception details to API users.
        outcome = ExtractionOutcome.FAILED
        error_message = "Document extraction failed."
        ai_raw = None

    # ==========================================
    # STEP 3: SAVE EXTRACTION RESULT
    # ==========================================

    with session_factory.begin() as session:
        update_result = session.execute(
            text(
                """
                UPDATE documents
                SET
                    status = 'PENDING_REVIEW',
                    extraction_outcome = :outcome,
                    ai_raw = CAST(:ai_raw AS JSONB),
                    error_message = :error_message,
                    updated_at = NOW()
                WHERE id = :document_id
                  AND company_id = :company_id
                  AND status = 'PROCESSING'
                """
            ),
            {
                "document_id": document_id,
                "company_id": company_id,
                "outcome": outcome.value,
                "ai_raw": ai_raw,
                "error_message": error_message,
            },
        )

        # Verify that exactly one document was updated.
        if update_result.rowcount != 1:
            raise RuntimeError(
                "Document processing result could not be saved. "
                "The document is no longer in PROCESSING status."
            )

    return outcome
