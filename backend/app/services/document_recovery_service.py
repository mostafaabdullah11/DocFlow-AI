
"""Recovery of uploaded documents awaiting background processing."""

from __future__ import annotations

import logging

from sqlalchemy import text

from app.db.session import get_session_factory
from app.services.document_processing_service import (
    DocumentNotReadyError,
    process_document,
)

logger = logging.getLogger(__name__)


def recover_uploaded_documents(
    batch_size: int = 100,
) -> dict[str, int]:
    """Recover a batch of documents left in UPLOADED state.

    Documents are claimed atomically by process_document().
    Already claimed documents are skipped.

    PROCESSING documents are intentionally excluded:
    reclaiming them safely requires a lease or worker
    ownership mechanism.
    """

    if not 1 <= batch_size <= 1000:
        raise ValueError("batch_size must be between 1 and 1000")

    session_factory = get_session_factory()

    with session_factory() as session:
        rows = session.execute(
            text(
                """
                SELECT id, company_id
                FROM documents
                WHERE status = 'UPLOADED'
                ORDER BY created_at ASC, id ASC
                LIMIT :batch_size
                """
            ),
            {"batch_size": batch_size},
        ).mappings().all()

    recovered = 0
    skipped = 0
    errors = 0

    for row in rows:
        try:
            process_document(
                document_id=row["id"],
                company_id=row["company_id"],
            )
            recovered += 1

        except DocumentNotReadyError:
            skipped += 1

        except Exception:
            errors += 1
            logger.exception(
                "Unable to recover document %s",
                row["id"],
            )

    summary = {
        "recovered": recovered,
        "skipped": skipped,
        "errors": errors,
    }

    logger.info("Document recovery summary: %s", summary)

    return summary
