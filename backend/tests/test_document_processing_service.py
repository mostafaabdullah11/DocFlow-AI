
"""Unit tests for B-02 document processing service.

Uses a fake database session.
No real PostgreSQL connection is required.
"""

from contextlib import contextmanager
from uuid import uuid4

import pytest

from app.integrations.fake_ai_adapter import FakeAIAdapter
from app.schemas.documents import ExtractionOutcome
from app.services import document_processing_service as processing


class FakeResult:
    """Simulate a SQLAlchemy execution result."""

    def __init__(self, row=None, rowcount=0):
        self.row = row
        self.rowcount = rowcount

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeDatabase:
    """Simulate the document status transitions in PostgreSQL."""

    def __init__(self):
        self.document_id = uuid4()
        self.company_id = uuid4()

        self.status = "UPLOADED"
        self.extraction_outcome = None
        self.ai_raw = None
        self.error_message = None
        self.ocr_text = None

        self.fail_final_update = False
        self.claim_count = 0
        self.save_count = 0

    @contextmanager
    def begin(self):
        yield self

    def execute(self, statement, params):
        query = str(statement)

        if params["document_id"] != self.document_id:
            return FakeResult()

        if params["company_id"] != self.company_id:
            return FakeResult()

        # First UPDATE: claim the document.
        if "RETURNING" in query:
            eligible = (
                self.status == "UPLOADED"
                or (
                    params["allow_retry"]
                    and self.status == "PENDING_REVIEW"
                    and self.extraction_outcome == "FAILED"
                )
            )

            if not eligible:
                return FakeResult()

            self.status = "PROCESSING"
            self.extraction_outcome = None
            self.ai_raw = None
            self.ocr_text = None
            self.error_message = None
            self.claim_count += 1

            return FakeResult(
                row={
                    "doc_type": "INVOICE",
                    "original_filename": "invoice.pdf",
                    "file_data": b"%PDF-1.4 test document",
                },
                rowcount=1,
            )

        # Second UPDATE: save the extraction result.
        if self.fail_final_update:
            return FakeResult(rowcount=0)

        if self.status != "PROCESSING":
            return FakeResult(rowcount=0)

        self.status = "PENDING_REVIEW"
        self.extraction_outcome = params["outcome"]
        self.ai_raw = params["ai_raw"]
        self.error_message = params["error_message"]
        self.save_count += 1

        return FakeResult(rowcount=1)


@pytest.fixture
def fake_db(monkeypatch):
    db = FakeDatabase()

    # Replace PostgreSQL sessions with an in-memory fake.
    monkeypatch.setattr(
        processing,
        "get_session_factory",
        lambda: db,
    )

    return db


def run_processing(db, scenario="SUCCESS", allow_retry=False):
    return processing.process_document(
        document_id=db.document_id,
        company_id=db.company_id,
        adapter=FakeAIAdapter(scenario=scenario),
        allow_retry=allow_retry,
    )


def test_successful_extraction(fake_db):
    outcome = run_processing(fake_db)

    assert outcome == ExtractionOutcome.SUCCESS
    assert fake_db.status == "PENDING_REVIEW"
    assert fake_db.extraction_outcome == "SUCCESS"
    assert fake_db.ai_raw is not None
    assert fake_db.error_message is None
    assert fake_db.claim_count == 1
    assert fake_db.save_count == 1


def test_partial_extraction(fake_db):
    outcome = run_processing(fake_db, "PARTIAL")

    assert outcome == ExtractionOutcome.PARTIAL
    assert fake_db.status == "PENDING_REVIEW"
    assert fake_db.extraction_outcome == "PARTIAL"
    assert fake_db.ai_raw is not None


def test_failed_extraction(fake_db):
    outcome = run_processing(fake_db, "FAILED")

    assert outcome == ExtractionOutcome.FAILED
    assert fake_db.status == "PENDING_REVIEW"
    assert fake_db.extraction_outcome == "FAILED"
    assert fake_db.error_message is not None


def test_successful_document_cannot_be_processed_twice(fake_db):
    run_processing(fake_db)

    with pytest.raises(processing.DocumentNotReadyError):
        run_processing(fake_db)

    assert fake_db.claim_count == 1


def test_failed_document_can_be_retried(fake_db):
    first = run_processing(fake_db, "FAILED")

    assert first == ExtractionOutcome.FAILED

    second = run_processing(
        fake_db,
        scenario="SUCCESS",
        allow_retry=True,
    )

    assert second == ExtractionOutcome.SUCCESS
    assert fake_db.extraction_outcome == "SUCCESS"
    assert fake_db.error_message is None
    assert fake_db.claim_count == 2
    assert fake_db.save_count == 2


def test_failed_document_requires_retry_permission(fake_db):
    run_processing(fake_db, "FAILED")

    with pytest.raises(processing.DocumentNotReadyError):
        run_processing(fake_db, "SUCCESS", allow_retry=False)


def test_wrong_company_cannot_process_document(fake_db):
    with pytest.raises(processing.DocumentNotReadyError):
        processing.process_document(
            document_id=fake_db.document_id,
            company_id=uuid4(),
            adapter=FakeAIAdapter(),
        )

    assert fake_db.claim_count == 0


def test_processing_document_cannot_be_claimed_again(fake_db):
    fake_db.status = "PROCESSING"

    with pytest.raises(processing.DocumentNotReadyError):
        run_processing(fake_db)

    assert fake_db.claim_count == 0


def test_adapter_exception_records_failed_outcome(fake_db):
    class BrokenAdapter:
        def extract(self, file_content, file_name, document_type):
            raise RuntimeError("Simulated AI failure")

    outcome = processing.process_document(
        document_id=fake_db.document_id,
        company_id=fake_db.company_id,
        adapter=BrokenAdapter(),
    )

    assert outcome == ExtractionOutcome.FAILED
    assert fake_db.status == "PENDING_REVIEW"
    assert fake_db.extraction_outcome == "FAILED"
    assert fake_db.error_message == "Document extraction failed."


def test_failed_database_update_is_detected(fake_db):
    fake_db.fail_final_update = True

    with pytest.raises(RuntimeError, match="could not be saved"):
        run_processing(fake_db)

    assert fake_db.save_count == 0


def test_concurrent_processing_is_rejected(fake_db):
    class ConcurrentAdapter:
        def extract(self, file_content, file_name, document_type):
            # The first job has claimed the document.
            assert fake_db.status == "PROCESSING"

            # A competing job tries to claim it.
            with pytest.raises(processing.DocumentNotReadyError):
                run_processing(fake_db)

            return FakeAIAdapter().extract(
                file_content,
                file_name,
                document_type,
            )

    outcome = processing.process_document(
        document_id=fake_db.document_id,
        company_id=fake_db.company_id,
        adapter=ConcurrentAdapter(),
    )

    assert outcome == ExtractionOutcome.SUCCESS
    assert fake_db.claim_count == 1
    assert fake_db.save_count == 1
