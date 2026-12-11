
"""Offline tests for workers and secure audit contracts."""

from types import SimpleNamespace
from unittest.mock import MagicMock, Mock
from uuid import uuid4

import pytest

from fastapi import FastAPI
from pydantic import BaseModel

from app import worker
from app.core import final_contract as contract
from app.services import email_sync_worker as email
from app.schemas.email_contracts import EmailProviderError


# ============================================================
# 1. AUDIT REQUEST METADATA
# ============================================================

@pytest.mark.parametrize(
    "host,expected",
    [
        ("127.0.0.1", "127.0.0.1"),
        ("::1", "::1"),
        ("unknown", None),
        (None, None),
    ],
)
def test_audit_request_fields(host, expected):

    request = SimpleNamespace(
        client=SimpleNamespace(
            host=host,
        ),
        headers={
            "user-agent": "x" * 300,
            "x-forwarded-for": "1.2.3.4",
        },
    )

    assert contract.request_fields(request) == {
        "ip": expected,
        "agent": "x" * 256,
    }


# ============================================================
# 2. COPILOT INTENT SECURITY
# ============================================================

@pytest.mark.parametrize(
    "intent,expected",
    [
        ("total_spend", "total_spend"),
        ("unknown", "UNSUPPORTED"),
        (None, "UNSUPPORTED"),
        ([], "UNSUPPORTED"),
    ],
)
def test_audit_intent(intent, expected):

    assert contract.safe_intent(intent) == expected


# ============================================================
# 3. AUDIT DATA SANITIZATION
# ============================================================

def test_safe_audit_slots():

    supplier = str(uuid4())

    slots = {
        "currency": "usd",

        "status": "APPROVED",

        "risk_level": "HIGH",

        "amount_min": "10.50",

        "amount_max": 100,

        "top_n": 5,

        "supplier": {
            "id": supplier,
            "name": "private",
        },

        "period": {
            "start": "2026-01-01",
            "end": "2026-02-01",
            "compare_to": {
                "start": "2025-01-01",
                "end": "2025-02-01",
            },
        },

        "document_number": "secret",

        "password": "secret",
    }

    assert contract.safe_slots(slots) == {
        "currency": "USD",

        "status": "APPROVED",

        "risk_level": "HIGH",

        "amount_min": "10.50",

        "amount_max": "100",

        "top_n": 5,

        "supplier": {
            "id": supplier,
        },

        "period": {
            "start": "2026-01-01",
            "end": "2026-02-01",
            "compare_to": {
                "start": "2025-01-01",
                "end": "2025-02-01",
            },
        },

        "document_number_present": True,
    }


@pytest.mark.parametrize(
    "amount",
    [
        "NaN",
        "Infinity",
        "-1",
        "1e100",
        "0.00000001",
        "bad",
    ],
)
def test_unsafe_audit_slots(amount):

    slots = {
        "amount_min": amount,

        "currency": "$US",

        "top_n": True,

        "status": "secret",

        "supplier": {
            "id": "bad",
        },

        "period": {
            "start": "bad",
            "end": None,
            "compare_to": {
                "start": "bad",
            },
        },
    }

    assert contract.safe_slots(slots) == {
        "period": {},
    }

    assert contract.safe_slots(None) == {}


# ============================================================
# 4. OPENAPI ERROR CONTRACT
# ============================================================

class Item(BaseModel):

    count: int


def test_openapi_error_contract():

    app = FastAPI()

    @app.post("/items")
    def create(item: Item):

        return item

    contract.install_error_contract(app)

    schema = app.openapi()

    response = (
        schema["paths"]
        ["/items"]
        ["post"]
        ["responses"]
        ["422"]
        ["content"]
        ["application/json"]
    )

    assert response["schema"]["$ref"] == (
        "#/components/schemas/DocFlowErrorEnvelope"
    )

    assert response["example"]["error"]["code"] == (
        "VALIDATION_ERROR"
    )

    assert "DocFlowErrorEnvelope" in (
        schema["components"]["schemas"]
    )

    assert app.openapi() == schema


# ============================================================
# 5. AI EXTRACTION DISPATCH
# ============================================================

@pytest.mark.parametrize(
    "mode,filename",
    [
        ("fake", "x.pdf"),
        ("real", "x.xlsx"),
        ("real", "x.pdf"),
    ],
)
def test_extraction_dispatch(
    monkeypatch,
    mode,
    filename,
):

    from app.services import processing_service

    from app.integrations import (
        extended_sources,
        real_ai_adapter,
    )

    fake = Mock(
        return_value="fake-result",
    )

    sheet = Mock(
        return_value="sheet-result",
    )

    adapter = Mock()

    adapter.return_value.extract_for_storage.return_value = (
        "real-result"
    )

    monkeypatch.setattr(
        worker,
        "get_settings",
        lambda: SimpleNamespace(
            LOG_LEVEL="INFO",
            AI_PROCESSING_MODE=mode,
        ),
    )

    monkeypatch.setattr(
        worker,
        "configure_logging",
        Mock(),
    )

    monkeypatch.setattr(
        worker,
        "verify_processing_configuration",
        Mock(),
    )

    monkeypatch.setattr(
        processing_service,
        "fake_output",
        fake,
    )

    monkeypatch.setattr(
        extended_sources,
        "extract_spreadsheet",
        sheet,
    )

    monkeypatch.setattr(
        real_ai_adapter,
        "RealAIAdapter",
        adapter,
    )

    connection = Mock()

    worker.extraction_process(
        connection,
        {
            "file_data": bytearray(b"data"),
            "original_filename": filename,
            "doc_type": "INVOICE",
        },
    )

    if mode == "fake":

        fake.assert_called_once_with(
            b"data",
            filename,
            "INVOICE",
        )

        expected = "fake-result"

        adapter.assert_not_called()

    elif filename.endswith(".xlsx"):

        sheet.assert_called_once_with(
            b"data",
            "INVOICE",
        )

        expected = "sheet-result"

        adapter.assert_not_called()

    else:

        adapter.return_value.extract_for_storage.assert_called_once_with(
            b"data",
            filename,
            "INVOICE",
        )

        expected = "real-result"

    connection.send.assert_called_once_with(
        (
            "success",
            expected,
        )
    )

    connection.close.assert_called_once()


# ============================================================
# 6. EXTRACTION FAILURE SECURITY
# ============================================================

def test_extraction_failure_redacts_error(
    monkeypatch,
):

    monkeypatch.setattr(
        worker,
        "get_settings",
        Mock(
            side_effect=RuntimeError(
                "private data"
            )
        ),
    )

    connection = Mock()

    worker.extraction_process(
        connection,
        {},
    )

    connection.send.assert_called_once_with(
        (
            "failure",
            "RuntimeError",
        )
    )

    connection.close.assert_called_once()


# ============================================================
# 7. CHILD PROCESS TIMEOUT AND CLEANUP
# ============================================================

@pytest.mark.parametrize(
    "scenario",
    [
        "success",
        "start_error",
        "timeout",
        "eof",
        "failure",
        "terminate",
        "kill",
    ],
)
def test_child_process_cleanup(
    monkeypatch,
    scenario,
):

    context = MagicMock()

    receiver = Mock()

    sender = Mock()

    context.Pipe.return_value = (
        receiver,
        sender,
    )

    process = context.Process.return_value

    receiver.poll.return_value = (
        scenario != "timeout"
    )

    receiver.recv.return_value = (
        (
            "failure"
            if scenario == "failure"
            else "success"
        ),
        "result",
    )

    if scenario == "kill":

        process.is_alive.side_effect = [
            True,
            True,
        ]

    elif scenario == "terminate":

        process.is_alive.side_effect = [
            True,
            False,
        ]

    else:

        process.is_alive.side_effect = [
            False,
            False,
        ]

    if scenario == "eof":

        receiver.recv.side_effect = EOFError

    if scenario == "start_error":

        process.start.side_effect = OSError

    monkeypatch.setattr(
        worker.multiprocessing,
        "get_context",
        Mock(
            return_value=context,
        ),
    )

    instance = object.__new__(
        worker.ReleaseProcessingWorker
    )

    instance.timeout_seconds = 5

    errors = {
        "start_error": OSError,
        "timeout": TimeoutError,
        "eof": RuntimeError,
        "failure": RuntimeError,
    }

    if scenario in errors:

        with pytest.raises(
            errors[scenario]
        ):

            instance.extract(
                {
                    "id": "test",
                }
            )

    else:

        assert instance.extract(
            {
                "id": "test",
            }
        ) == "result"

    sender.close.assert_called_once()

    receiver.close.assert_called_once()

    if scenario != "start_error":

        process.close.assert_called_once()

        assert process.terminate.called == (
            scenario in {
                "terminate",
                "kill",
            }
        )

        assert process.kill.called == (
            scenario == "kill"
        )


# ============================================================
# 8. WORKER ENVIRONMENT CONFIGURATION
# ============================================================

def test_environment_integer(monkeypatch):

    monkeypatch.delenv(
        "DOCFLOW_TEST_INT",
        raising=False,
    )

    assert worker.environment_integer(
        "DOCFLOW_TEST_INT",
        5,
    ) == 5

    monkeypatch.setenv(
        "DOCFLOW_TEST_INT",
        "7",
    )

    assert worker.environment_integer(
        "DOCFLOW_TEST_INT",
        5,
    ) == 7

    monkeypatch.setenv(
        "DOCFLOW_TEST_INT",
        "bad",
    )

    with pytest.raises(
        RuntimeError,
        match="must be an integer",
    ):

        worker.environment_integer(
            "DOCFLOW_TEST_INT",
            5,
        )


# ============================================================
# 9. EMAIL PROVIDER ERROR HANDLING
# ============================================================

@pytest.mark.parametrize(
    "category,expected",
    [
        (
            "SYNC_BUSY",
            "skipped",
        ),
        (
            "PROVIDER_AUTHORIZATION_REQUIRED",
            "failed",
        ),
    ],
)
def test_email_worker_provider_errors(
    category,
    expected,
):

    company = uuid4()

    connection = uuid4()

    repo = Mock()

    repo.list.return_value = [
        {
            "id": connection,
        }
    ]

    provider = Mock(
        side_effect=EmailProviderError(
            category
        ),
    )

    service = Mock()

    instance = email.EmailSyncWorker(
        provider,
        repository=repo,
        service=service,
        classify=Mock(),
    )

    result = instance.run_once(company)

    assert result[expected] == 1

    assert sum(result.values()) == 1

    service.sync.assert_not_called()


# ============================================================
# 10. EMAIL SYNCHRONIZATION LIFECYCLE
# ============================================================

def test_email_worker_success_disconnect_and_stop():

    company = uuid4()

    active = uuid4()

    disconnected = uuid4()

    repo = Mock()

    repo.list.return_value = [
        {
            "id": disconnected,
            "disconnected_at": "yesterday",
        },
        {
            "id": active,
        },
    ]

    service = Mock()

    provider = Mock()

    classifier = Mock()

    instance = email.EmailSyncWorker(
        provider,
        repository=repo,
        service=service,
        classify=classifier,
    )

    assert instance.run_once(company) == {
        "synced": 1,
        "skipped": 1,
        "failed": 0,
    }

    repo.get.assert_called_once_with(
        company,
        active,
    )

    service.sync.assert_called_once_with(
        company,
        active,
        provider.return_value,
        classify=classifier,
        days=30,
    )

    stop = Mock()

    stop.is_set.return_value = True

    assert instance.run_once(
        company,
        stop,
    ) == {
        "synced": 0,
        "skipped": 0,
        "failed": 0,
    }

    assert service.sync.call_count == 1


# ============================================================
# 11. EMAIL FACTORY VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "value",
    [
        "bad",
        "module:",
        ":name",
    ],
)
def test_bad_factory(value):

    with pytest.raises(ValueError):

        email.load_factory(value)


# ============================================================
# 12. UNEXPECTED EMAIL WORKER FAILURE
# ============================================================

def test_email_worker_unexpected_error():

    company = uuid4()

    repo = Mock()

    repo.list.return_value = [
        {
            "id": uuid4(),
        }
    ]

    service = Mock()

    provider = Mock(
        side_effect=RuntimeError(
            "private"
        )
    )

    instance = email.EmailSyncWorker(
        provider,
        repository=repo,
        service=service,
        classify=Mock(),
    )

    assert instance.run_once(company) == {
        "synced": 0,
        "skipped": 0,
        "failed": 1,
    }

    service.sync.assert_not_called()


# ============================================================
# 13. PROVIDER FACTORY LOADING
# ============================================================

def test_factory_loading():

    assert email.load_factory(None) is (
        email.configured_mail_provider
    )

    assert email.load_factory(
        "builtins:len"
    ) is len

    with pytest.raises(ValueError):

        email.load_factory(
            "builtins:__name__"
        )


# ============================================================
# 14. WORKER CLI VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "option,value",
    [
        ("--concurrency", "9"),
        ("--timeout-seconds", "0"),
        ("--poll-seconds", "0"),
        ("--lease-seconds", "1"),
    ],
)
def test_worker_cli_rejects_invalid_settings(
    monkeypatch,
    option,
    value,
):

    monkeypatch.setattr(
        "sys.argv",
        [
            "worker",
            "--company",
            str(uuid4()),
            option,
            value,
        ],
    )

    monkeypatch.setattr(
        worker,
        "get_settings",
        Mock(
            return_value=SimpleNamespace(
                AUTH_STORAGE="postgres",
            ),
        ),
    )

    monkeypatch.setattr(
        worker,
        "verify_processing_configuration",
        Mock(),
    )

    with pytest.raises(SystemExit) as exc:

        worker.main()

    assert exc.value.code == 2

    worker.verify_processing_configuration.assert_not_called()


# ============================================================
# END OF OFFLINE WORKER TESTS
# ============================================================
