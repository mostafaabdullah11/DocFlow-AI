
"""Background execution of document extraction jobs."""

import logging
from uuid import UUID

from fastapi import BackgroundTasks

from app.services.document_processing_service import (
    DocumentNotReadyError,
    process_document,
)

logger = logging.getLogger(__name__)


def run_document_processing(
    document_id: UUID,
    company_id: UUID,
    allow_retry: bool = False,
) -> None:
    """Run extraction in a background task."""

    try:
        outcome = process_document(
            document_id=document_id,
            company_id=company_id,
            allow_retry=allow_retry,
        )

        logger.info(
            "Document %s processing completed: %s",
            document_id,
            outcome.value,
        )

    except DocumentNotReadyError:
        logger.warning(
            "Document %s is not eligible for processing.",
            document_id,
        )

    except Exception:
        logger.exception(
            "Unexpected processing error for document %s.",
            document_id,
        )


def schedule_document_processing(
    background_tasks: BackgroundTasks,
    document_id: UUID,
    company_id: UUID,
    allow_retry: bool = False,
) -> None:
    """Schedule document extraction after the HTTP response."""

    background_tasks.add_task(
        run_document_processing,
        document_id,
        company_id,
        allow_retry,
    )
