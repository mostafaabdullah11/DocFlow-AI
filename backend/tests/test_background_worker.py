
"""Unit tests for B-02 background worker."""

from uuid import uuid4
from unittest.mock import Mock

from fastapi import BackgroundTasks

from app.schemas.documents import ExtractionOutcome
from app.services import background_worker


def test_worker_runs_processing(monkeypatch):
    document_id = uuid4()
    company_id = uuid4()

    mock_process = Mock(
        return_value=ExtractionOutcome.SUCCESS
    )

    monkeypatch.setattr(
        background_worker,
        "process_document",
        mock_process,
    )

    background_worker.run_document_processing(
        document_id,
        company_id,
    )

    mock_process.assert_called_once_with(
        document_id=document_id,
        company_id=company_id,
        allow_retry=False,
    )


def test_worker_passes_retry_flag(monkeypatch):
    document_id = uuid4()
    company_id = uuid4()

    mock_process = Mock(
        return_value=ExtractionOutcome.SUCCESS
    )

    monkeypatch.setattr(
        background_worker,
        "process_document",
        mock_process,
    )

    background_worker.run_document_processing(
        document_id,
        company_id,
        allow_retry=True,
    )

    mock_process.assert_called_once_with(
        document_id=document_id,
        company_id=company_id,
        allow_retry=True,
    )


def test_worker_handles_not_ready_document(monkeypatch):
    mock_process = Mock(
        side_effect=background_worker.DocumentNotReadyError(
            "Not eligible"
        )
    )

    monkeypatch.setattr(
        background_worker,
        "process_document",
        mock_process,
    )

    # Expected: worker handles the exception internally.
    background_worker.run_document_processing(
        uuid4(),
        uuid4(),
    )

    assert mock_process.call_count == 1


def test_worker_handles_unexpected_exception(monkeypatch):
    mock_process = Mock(
        side_effect=RuntimeError("Simulated failure")
    )

    monkeypatch.setattr(
        background_worker,
        "process_document",
        mock_process,
    )

    # Expected: worker logs unexpected errors.
    background_worker.run_document_processing(
        uuid4(),
        uuid4(),
    )

    assert mock_process.call_count == 1


def test_worker_schedules_processing():
    tasks = BackgroundTasks()
    document_id = uuid4()
    company_id = uuid4()

    background_worker.schedule_document_processing(
        background_tasks=tasks,
        document_id=document_id,
        company_id=company_id,
    )

    assert len(tasks.tasks) == 1

    task = tasks.tasks[0]

    assert task.func == background_worker.run_document_processing
    assert task.args == (
        document_id,
        company_id,
        False,
    )


def test_worker_schedules_retry():
    tasks = BackgroundTasks()
    document_id = uuid4()
    company_id = uuid4()

    background_worker.schedule_document_processing(
        background_tasks=tasks,
        document_id=document_id,
        company_id=company_id,
        allow_retry=True,
    )

    assert len(tasks.tasks) == 1
    assert tasks.tasks[0].args[2] is True
