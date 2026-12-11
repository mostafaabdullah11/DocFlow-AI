
"""Durable queue and worker contract tests."""

from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest

from app.repositories.processing_jobs_repository import (
    DEFAULT_MAX_ATTEMPTS,
    JobLease,
    ProcessingJobs,
    enqueue,
    retry_delay,
)

from app.services.processing_worker import (
    ProcessingWorker,
)


@pytest.fixture
def lease():

    return JobLease(
        uuid4(),
        uuid4(),
        uuid4(),
        "worker:unique",
        1,
        4,
    )


@pytest.mark.parametrize(
    "attempt,expected",
    [
        (1, 30),
        (2, 120),
        (3, 600),
        (4, 600),
        (100, 600),
    ],
)
def test_backoff(
    attempt,
    expected,
):

    assert retry_delay(
        attempt
    ) == expected


def test_invalid_backoff():

    with pytest.raises(ValueError):

        retry_delay(0)


def repository():

    session = MagicMock()

    factory = Mock()

    factory.begin.return_value = (
        nullcontext(session)
    )

    return (
        ProcessingJobs(factory),
        session,
    )


def test_enqueue_existing_job(lease):

    session = MagicMock()

    session.execute.return_value.scalar_one_or_none.return_value = (
        lease.id
    )

    assert enqueue(
        session,
        lease.company,
        lease.document,
        "EXTRACT",
    ) == lease.id

    assert not any(

        "INSERT INTO processing_jobs"
        in str(call.args[0])

        for call
        in session.execute.call_args_list
    )


def test_enqueue_new_job_supports_three_retries(
    lease,
):

    session = MagicMock()

    session.execute.return_value.scalar_one_or_none.return_value = (
        None
    )

    session.execute.return_value.scalar_one.return_value = (
        lease.id
    )

    result = enqueue(
        session,
        lease.company,
        lease.document,
        "EXTRACT",
    )

    assert result == lease.id

    arguments = session.execute.call_args.args[1]

    assert (
        arguments["max_attempts"]
        == DEFAULT_MAX_ATTEMPTS
        == 4
    )


def test_enqueue_invalid_kind(lease):

    session = Mock()

    with pytest.raises(ValueError):

        enqueue(
            session,
            lease.company,
            lease.document,
            "INVALID",
        )

    session.execute.assert_not_called()


def test_stale_lease_cannot_publish(lease):

    jobs, session = repository()

    session.execute.return_value.mappings.return_value.one_or_none.return_value = (
        None
    )

    callback = Mock()

    assert jobs.settle(
        lease,
        success=True,
        apply_result=callback,
    ) is None

    callback.assert_not_called()


@pytest.mark.parametrize(
    "success,attempts,expected",
    [
        (True, 1, "SUCCEEDED"),
        (False, 1, "QUEUED"),
        (False, 2, "QUEUED"),
        (False, 3, "QUEUED"),
        (False, 4, "DEAD"),
    ],
)
def test_settle_contract(
    lease,
    success,
    attempts,
    expected,
):

    jobs, session = repository()

    session.execute.return_value.mappings.return_value.one_or_none.return_value = {
        "attempts": attempts,
        "max_attempts": 4,
    }

    callback = Mock()

    assert jobs.settle(
        lease,
        success=success,
        apply_result=callback,
    ) == expected

    if expected == "QUEUED":

        callback.assert_not_called()

    else:

        callback.assert_called_once_with(
            session,
            lease,
            expected == "DEAD",
        )

    args = session.execute.call_args.args[1]

    assert args["status"] == expected

    assert args["token"] == lease.token

    assert args["delay"] == retry_delay(
        attempts
    )


def test_metrics_zero_fill(lease):

    jobs, session = repository()

    session.execute.return_value.mappings.return_value.all.return_value = [
        {
            "status": "QUEUED",
            "total": 2,
        },
    ]

    assert jobs.metrics(
        lease.company
    ) == {

        "QUEUED": 2,

        "RUNNING": 0,

        "SUCCEEDED": 0,

        "FAILED": 0,

        "DEAD": 0,
    }


def make_worker(lease):

    worker = ProcessingWorker(
        Mock(),
        worker_id="test",
    )

    worker.jobs = Mock()

    worker.jobs.claim.return_value = lease

    worker.workflow = Mock()

    worker.load_input = Mock(
        return_value={
            "status": "PROCESSING",
            "updated_at": "revision",
        }
    )

    worker.extract = Mock(
        return_value=SimpleNamespace(
            outcome="SUCCESS"
        )
    )

    return worker


def test_worker_idle(lease):

    worker = make_worker(lease)

    worker.jobs.claim.return_value = None

    assert worker.run_once(
        lease.company
    ) is False

    worker.extract.assert_not_called()


def test_worker_success_atomic_callback(
    lease,
):

    worker = make_worker(lease)

    assert worker.run_once(
        lease.company
    ) is True

    worker.jobs.settle.assert_called_once()

    assert (
        worker.jobs.settle.call_args.kwargs[
            "success"
        ]
        is True
    )

    callback = (
        worker.jobs.settle.call_args.kwargs[
            "apply_result"
        ]
    )

    session = Mock()

    callback(
        session,
        lease,
        False,
    )

    worker.workflow.finish_processing.assert_called_once_with(
        lease.company,
        lease.document,
        "revision",
        worker.extract.return_value,
        transaction=session,
    )


def test_worker_failed_extraction_retries(
    lease,
):

    worker = make_worker(lease)

    worker.extract.return_value = (
        SimpleNamespace(
            outcome="FAILED"
        )
    )

    assert worker.run_once(
        lease.company
    ) is True

    worker.jobs.settle.assert_called_once_with(
        lease,
        success=False,
        apply_result=worker.finalize_failure,
    )


def test_worker_terminal_manual_review(
    lease,
):

    worker = make_worker(lease)

    session = Mock()

    worker.finalize_failure(
        session,
        lease,
        False,
    )

    session.execute.assert_not_called()

    worker.finalize_failure(
        session,
        lease,
        True,
    )

    sql = str(
        session.execute.call_args.args[0]
    )

    assert "PENDING_REVIEW" in sql

    assert "FAILED" in sql


def test_recovery_expired_lease(lease):

    jobs, session = repository()

    session.execute.return_value.mappings.return_value.all.return_value = [
        {
            "id": lease.id,
            "document_id": lease.document,
            "attempts": 4,
            "max_attempts": 4,
            "locked_by": lease.token,
        },
    ]

    session.execute.return_value.scalar_one_or_none.return_value = (
        lease.id
    )

    callback = Mock()

    assert jobs.recover(
        lease.company,
        600,
        callback,
    ) == 1

    assert callback.call_args.args[2] is True

    assert (
        session.execute.call_args.args[1]["status"]
        == "DEAD"
    )


def test_recovery_requeues_nonterminal_job(
    lease,
):

    jobs, session = repository()

    session.execute.return_value.mappings.return_value.all.return_value = [
        {
            "id": lease.id,
            "document_id": lease.document,
            "attempts": 2,
            "max_attempts": 4,
            "locked_by": lease.token,
        },
    ]

    session.execute.return_value.scalar_one_or_none.return_value = (
        lease.id
    )

    callback = Mock()

    assert jobs.recover(
        lease.company,
        600,
        callback,
    ) == 1

    callback.assert_not_called()

    args = session.execute.call_args.args[1]

    assert args["status"] == "QUEUED"

    assert args["delay"] == 120
