
"""B-02 unit tests for Status and Reprocess API logic.

No real PostgreSQL connection or external AI calls.
"""

from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi import BackgroundTasks, HTTPException

from app.api import documents


class FakeResult:
    def __init__(self, row=None):
        self.row = row

    def mappings(self):
        return self

    def first(self):
        return self.row


class FakeDocumentDatabase:
    def __init__(self):
        self.document_id = uuid4()
        self.company_id = uuid4()
        self.status = "PENDING_REVIEW"
        self.outcome = "FAILED"
        self.error = "Extraction failed."
        self.updated_at = datetime.now(timezone.utc)

        self.scheduled = 0

    def __call__(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def begin(self):
        return self

    def execute(self, statement, params):
        query = str(statement)

        # Simulate tenant-scoped database access.
        if (
            params["document_id"] != self.document_id
            or params["company_id"] != self.company_id
        ):
            return FakeResult()

        if "UPDATE documents" in query:
            # Only failed extractions are eligible.
            if not (
                self.status == "PENDING_REVIEW"
                and self.outcome == "FAILED"
            ):
                return FakeResult()

            self.status = "UPLOADED"
            self.outcome = None
            self.error = None
            self.updated_at = datetime.now(timezone.utc)

            return FakeResult(self._status_row())

        if "SELECT" in query and "FROM documents" in query:
            if self.status == "MISSING":
                return FakeResult()

            if "extraction_outcome" in query:
                return FakeResult(self._status_row())

            return FakeResult({"id": self.document_id})

        raise AssertionError(f"Unexpected SQL: {query}")

    def _status_row(self):
        return {
            "id": self.document_id,
            "status": self.status,
            "extraction_outcome": self.outcome,
            "error_message": self.error,
            "updated_at": self.updated_at,
        }


class FakeAuthService:
    def __init__(self, company_id):
        self.company_id = company_id

    def get_current_user_record(self, token):
        return SimpleNamespace(company_id=self.company_id)


@pytest.fixture
def db(monkeypatch):
    fake_db = FakeDocumentDatabase()

    monkeypatch.setattr(
        documents,
        "get_session_factory",
        lambda: fake_db,
    )

    monkeypatch.setattr(
        documents,
        "require_postgres",
        lambda: None,
    )

    return fake_db


def status_request(db, company_id=None):
    service = FakeAuthService(
        company_id or db.company_id
    )

    return documents.get_document_processing_status(
        document_id=db.document_id,
        token="test-token",
        service=service,
    )


def reprocess_request(db, tasks, company_id=None):
    service = FakeAuthService(
        company_id or db.company_id
    )

    return documents.reprocess_document(
        document_id=db.document_id,
        background_tasks=tasks,
        token="test-token",
        service=service,
    )


def test_status_returns_failed_extraction(db):
    response = status_request(db)

    assert response.document_id == db.document_id
    assert response.status == "PENDING_REVIEW"
    assert response.extraction_outcome == "FAILED"
    assert response.error_message == "Extraction failed."


def test_status_returns_processing(db):
    db.status = "PROCESSING"
    db.outcome = None
    db.error = None

    response = status_request(db)

    assert response.status == "PROCESSING"
    assert response.extraction_outcome is None


def test_status_returns_404_for_other_company(db):
    with pytest.raises(HTTPException) as error:
        status_request(db, company_id=uuid4())

    assert error.value.status_code == 404


def test_reprocess_accepts_failed_document(db):
    tasks = BackgroundTasks()

    response = reprocess_request(db, tasks)

    assert response.document_id == db.document_id
    assert response.status == "UPLOADED"
    assert response.extraction_outcome is None
    assert db.status == "UPLOADED"
    assert len(tasks.tasks) == 1


def test_reprocess_schedules_correct_document(db):
    tasks = BackgroundTasks()

    reprocess_request(db, tasks)

    task = tasks.tasks[0]

    assert task.func == documents.schedule_document_processing.__globals__[
        "run_document_processing"
    ]
    assert task.args == (
        db.document_id,
        db.company_id,
        False,
    )


def test_reprocess_rejects_duplicate_request(db):
    tasks = BackgroundTasks()

    reprocess_request(db, tasks)

    with pytest.raises(HTTPException) as error:
        reprocess_request(db, tasks)

    assert error.value.status_code == 409
    assert len(tasks.tasks) == 1


def test_reprocess_rejects_successful_document(db):
    db.outcome = "SUCCESS"
    tasks = BackgroundTasks()

    with pytest.raises(HTTPException) as error:
        reprocess_request(db, tasks)

    assert error.value.status_code == 409
    assert len(tasks.tasks) == 0


def test_reprocess_rejects_processing_document(db):
    db.status = "PROCESSING"
    db.outcome = None
    tasks = BackgroundTasks()

    with pytest.raises(HTTPException) as error:
        reprocess_request(db, tasks)

    assert error.value.status_code == 409
    assert len(tasks.tasks) == 0


def test_reprocess_returns_404_for_other_company(db):
    tasks = BackgroundTasks()

    with pytest.raises(HTTPException) as error:
        reprocess_request(
            db,
            tasks,
            company_id=uuid4(),
        )

    assert error.value.status_code == 404
    assert len(tasks.tasks) == 0


def test_reprocess_returns_404_for_missing_document(db):
    db.status = "MISSING"
    tasks = BackgroundTasks()

    with pytest.raises(HTTPException) as error:
        reprocess_request(db, tasks)

    assert error.value.status_code == 404
    assert len(tasks.tasks) == 0
