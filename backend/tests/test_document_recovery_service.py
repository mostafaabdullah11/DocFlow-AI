
"""Unit tests for B-02 document recovery service.

All database operations are mocked.
No real PostgreSQL connection is needed.
"""

from uuid import uuid4
from unittest.mock import Mock

import pytest

from app.services import document_recovery_service as recovery


class FakeQueryResult:
    def __init__(self, rows):
        self.rows = rows

    def mappings(self):
        return self

    def all(self):
        return self.rows


class FakeSession:
    def __init__(self, rows):
        self.rows = rows
        self.last_params = None

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, statement, params):
        assert "status = 'UPLOADED'" in str(statement)
        self.last_params = params

        return FakeQueryResult(
            self.rows[:params["batch_size"]]
        )


def make_document():
    return {
        "id": uuid4(),
        "company_id": uuid4(),
    }


def setup_recovery(monkeypatch, rows, process_mock=None):
    session = FakeSession(rows)

    monkeypatch.setattr(
        recovery,
        "get_session_factory",
        lambda: lambda: session,
    )

    if process_mock is None:
        process_mock = Mock()

    monkeypatch.setattr(
        recovery,
        "process_document",
        process_mock,
    )

    return session, process_mock


def test_recovery_processes_uploaded_documents(monkeypatch):
    rows = [make_document(), make_document()]
    _, process_mock = setup_recovery(monkeypatch, rows)

    summary = recovery.recover_uploaded_documents()

    assert summary == {
        "recovered": 2,
        "skipped": 0,
        "errors": 0,
    }

    assert process_mock.call_count == 2

    for row in rows:
        process_mock.assert_any_call(
            document_id=row["id"],
            company_id=row["company_id"],
        )


def test_recovery_handles_empty_queue(monkeypatch):
    _, process_mock = setup_recovery(monkeypatch, [])

    summary = recovery.recover_uploaded_documents()

    assert summary == {
        "recovered": 0,
        "skipped": 0,
        "errors": 0,
    }

    process_mock.assert_not_called()


def test_recovery_skips_already_claimed_documents(monkeypatch):
    rows = [make_document()]

    process_mock = Mock(
        side_effect=recovery.DocumentNotReadyError(
            "Already claimed"
        )
    )

    setup_recovery(monkeypatch, rows, process_mock)

    summary = recovery.recover_uploaded_documents()

    assert summary == {
        "recovered": 0,
        "skipped": 1,
        "errors": 0,
    }


def test_recovery_handles_processing_errors(monkeypatch):
    rows = [make_document()]

    process_mock = Mock(
        side_effect=RuntimeError("Simulated processing error")
    )

    setup_recovery(monkeypatch, rows, process_mock)

    summary = recovery.recover_uploaded_documents()

    assert summary == {
        "recovered": 0,
        "skipped": 0,
        "errors": 1,
    }


def test_recovery_continues_after_one_failure(monkeypatch):
    rows = [make_document(), make_document()]

    process_mock = Mock(
        side_effect=[
            RuntimeError("First document failed"),
            None,
        ]
    )

    setup_recovery(monkeypatch, rows, process_mock)

    summary = recovery.recover_uploaded_documents()

    assert summary == {
        "recovered": 1,
        "skipped": 0,
        "errors": 1,
    }

    assert process_mock.call_count == 2


def test_recovery_respects_batch_size(monkeypatch):
    rows = [
        make_document(),
        make_document(),
        make_document(),
    ]

    session, process_mock = setup_recovery(
        monkeypatch,
        rows,
    )

    summary = recovery.recover_uploaded_documents(
        batch_size=2
    )

    assert summary["recovered"] == 2
    assert process_mock.call_count == 2
    assert session.last_params == {
        "batch_size": 2
    }


@pytest.mark.parametrize(
    "batch_size",
    [0, -1, 1001],
)
def test_recovery_rejects_invalid_batch_sizes(batch_size):
    with pytest.raises(ValueError):
        recovery.recover_uploaded_documents(
            batch_size=batch_size
        )
