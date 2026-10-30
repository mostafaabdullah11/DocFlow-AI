
"""Gemini transport: one-call document extraction, bounded retry, usage ledger,
call budget, circuit breaker and secret hygiene. A fake SDK stands in for the
network; no credentials or internet are needed."""

import json
import sys
from types import SimpleNamespace

import pytest

from hybrid_helpers import matching_document

from ai import llm_extractor
from ai.llm_extractor import (
    GeminiBudgetExceeded,
    GeminiCircuitOpen,
    GeminiHeaderModel,
    LLMDocument,
    RetryPolicy,
    attempts_used,
    gemini_response_schema,
    usage_snapshot,
)
from ai.schemas import DocumentType

SECRET = "dummy-test-key-not-a-real-credential-0123456789"


class FakeAPIError(Exception):
    """Mimics google.genai.errors.APIError: carries an HTTP status in `.code`."""

    def __init__(self, code, message="boom"):
        super().__init__(f"{code} {message}")
        self.code = code


def response(document, input_tokens=120, output_tokens=60, thought_tokens=5):
    return SimpleNamespace(
        parsed=document,
        text=None,
        usage_metadata=SimpleNamespace(
            prompt_token_count=input_tokens,
            candidates_token_count=output_tokens,
            thoughts_token_count=thought_tokens,
        ),
    )


def install_sdk(monkeypatch, script):
    """Fake google-genai. `script` is a list of responses or exceptions, in order."""

    calls = []
    configs = []

    class FakeModels:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            configs.append(kwargs["config"])
            outcome = script[min(len(calls), len(script)) - 1]

            if isinstance(outcome, BaseException):
                raise outcome

            return outcome

    class FakeClient:
        def __init__(self, *, api_key, http_options):
            assert api_key == SECRET
            self.models = FakeModels()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class Plain:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    fake_types = SimpleNamespace(
        HttpOptions=Plain, GenerateContentConfig=Plain, ThinkingConfig=Plain,
    )
    fake_genai = SimpleNamespace(Client=FakeClient, types=fake_types)

    monkeypatch.setitem(sys.modules, "google", SimpleNamespace(genai=fake_genai))
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    return calls, configs


@pytest.fixture(autouse=True)
def credentials(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", SECRET)


def model(sleeps=None, **kwargs):
    sleeps = sleeps if sleeps is not None else []

    return GeminiHeaderModel(
        model="fake-model",
        timeout=4,
        sleep=sleeps.append,
        retry=RetryPolicy(max_attempts=3, base_delay=0.0),
        **kwargs,
    )


def extract(llm, text="Invoice No: INV-1"):
    return llm.extract_document(text, DocumentType.INVOICE)


# ----------------------------------------------------------------------
# Document extraction: header + items in one structured call
# ----------------------------------------------------------------------

def test_document_extraction_uses_the_document_schema_in_one_call(monkeypatch):
    calls, configs = install_sdk(monkeypatch, [response(matching_document())])

    result = extract(model(), "Invoice No: INV-1")

    assert isinstance(result, LLMDocument)
    assert result.number.value == "INV-1"
    assert len(result.items) == 2
    assert len(calls) == 1
    assert configs[0].response_json_schema == gemini_response_schema(LLMDocument)
    assert "items" in configs[0].response_json_schema["properties"]
    assert configs[0].response_mime_type == "application/json"
    assert configs[0].temperature == 0


def test_document_prompt_marks_the_text_as_untrusted_and_lists_the_distinctions(monkeypatch):
    calls, configs = install_sdk(monkeypatch, [response(matching_document())])

    extract(model(), "Invoice No: INV-1")
    instructions = configs[0].system_instruction.lower()

    assert "untrusted" in instructions
    for phrase in ("due date", "delivery date", "buyer", "subtotal", "discount",
                   "verbatim", "never guess", "credentials"):
        assert phrase in instructions
    assert "DOCUMENT TEXT (UNTRUSTED DATA)" in calls[0]["contents"]
    assert "DOCUMENT TYPE (declared by the system): INVOICE" in calls[0]["contents"]


def test_only_the_document_text_is_sent(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [response(matching_document())])

    extract(model(), "Invoice No: INV-1")

    assert SECRET not in calls[0]["contents"]
    assert calls[0]["contents"].count("Invoice No: INV-1") == 1


def test_json_text_response_is_validated(monkeypatch):
    document = matching_document()
    install_sdk(monkeypatch, [SimpleNamespace(parsed=None, text=document.model_dump_json())])

    assert extract(model()).number.value == "INV-1"


def test_invalid_structured_json_is_an_error_and_is_not_retried(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [SimpleNamespace(parsed=None, text="{not json")])

    with pytest.raises(ValueError):
        extract(model())

    assert len(calls) == 1


def test_schema_violating_json_is_an_error(monkeypatch):
    install_sdk(monkeypatch, [SimpleNamespace(parsed=None, text='{"number": "INV-1"}')])

    with pytest.raises(ValueError):
        extract(model())


def test_empty_response_is_explicit_error(monkeypatch):
    install_sdk(monkeypatch, [SimpleNamespace(parsed=None, text=None)])

    with pytest.raises(RuntimeError, match="no structured result"):
        extract(model())


def test_oversized_text_is_rejected_before_any_request(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [response(matching_document())])

    with pytest.raises(ValueError, match="24000"):
        extract(model(), "x" * 25_000)

    assert calls == []


# ----------------------------------------------------------------------
# Bounded retry
# ----------------------------------------------------------------------

@pytest.mark.parametrize("code", [429, 503, 504, 500, 502, 408])
def test_transient_http_errors_are_retried_then_succeed(monkeypatch, code):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(code), response(matching_document())])
    sleeps = []

    result = extract(model(sleeps))

    assert result.number.value == "INV-1"
    assert len(calls) == 2
    assert len(sleeps) == 1


@pytest.mark.parametrize(
    "error",
    [TimeoutError("t"), ConnectionError("c"), type("ReadTimeout", (Exception,), {})("rt")],
)
def test_timeouts_and_connection_errors_are_retried(monkeypatch, error):
    calls, _ = install_sdk(monkeypatch, [error, response(matching_document())])

    assert extract(model()).number.value == "INV-1"
    assert len(calls) == 2


@pytest.mark.parametrize("code", [400, 401, 403, 404])
def test_client_errors_are_not_retried(monkeypatch, code):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(code)])
    sleeps = []

    with pytest.raises(FakeAPIError):
        extract(model(sleeps))

    assert len(calls) == 1
    assert sleeps == []


def test_retries_are_bounded_by_max_attempts(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(503)])
    sleeps = []

    with pytest.raises(FakeAPIError):
        extract(model(sleeps))

    assert len(calls) == 3               # never more than max_attempts
    assert len(sleeps) == 2              # no sleep after the last failure


def test_max_attempts_can_be_set_by_environment(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(503)])
    monkeypatch.setenv("DOCFLOW_LLM_MAX_ATTEMPTS", "1")

    with pytest.raises(FakeAPIError):
        GeminiHeaderModel(model="fake-model", sleep=lambda s: None).extract_document(
            "Invoice No: INV-1", DocumentType.INVOICE
        )

    assert len(calls) == 1


def test_backoff_grows_and_is_capped():
    policy = RetryPolicy(max_attempts=5, base_delay=2.0, max_delay=10.0)

    delays = [policy.delay(attempt) for attempt in (1, 2, 3, 4)]

    assert 2.0 <= delays[0] < 2.3
    assert 4.0 <= delays[1] < 4.5
    assert 8.0 <= delays[2] < 8.9
    assert 10.0 <= delays[3] < 11.1          # capped at max_delay (+10% jitter)


def test_call_info_reports_attempts_and_tokens(monkeypatch):
    install_sdk(monkeypatch, [FakeAPIError(503), response(matching_document(), 321, 123, 7)])
    llm = model()

    extract(llm)

    info = llm.last_call
    assert info.attempts == 2
    assert (info.input_tokens, info.output_tokens, info.thought_tokens) == (321, 123, 7)
    assert info.error is None
    assert info.latency_ms is not None


def test_failed_call_info_keeps_the_sanitized_error(monkeypatch):
    install_sdk(monkeypatch, [FakeAPIError(504)])
    llm = model()

    with pytest.raises(FakeAPIError):
        extract(llm)

    assert llm.last_call.error == "FakeAPIError:504"
    assert llm.last_call.attempts == 3


# ----------------------------------------------------------------------
# Usage ledger and budget
# ----------------------------------------------------------------------

def test_every_attempt_including_retries_is_counted(monkeypatch):
    install_sdk(monkeypatch, [FakeAPIError(503), FakeAPIError(504), response(matching_document())])

    extract(model())

    usage = usage_snapshot()
    assert usage["attempts"] == 3
    assert usage["failures"] == 2
    assert (usage["input_tokens"], usage["output_tokens"], usage["thought_tokens"]) == (120, 60, 5)


def test_ledger_file_records_attempts_without_secrets_or_text(monkeypatch, tmp_path):
    ledger = tmp_path / "usage.jsonl"
    monkeypatch.setenv("DOCFLOW_LLM_USAGE_LOG", str(ledger))
    install_sdk(monkeypatch, [FakeAPIError(503), response(matching_document())])

    extract(model(), "Invoice No: INV-1 Supplier: Private Corp")

    lines = [json.loads(line) for line in ledger.read_text(encoding="utf-8").splitlines()]
    assert [line["status"] for line in lines] == ["error", "ok"]
    assert lines[0]["error"] == "FakeAPIError:503"
    assert lines[1]["input_tokens"] == 120
    raw = ledger.read_text(encoding="utf-8")
    assert SECRET not in raw
    assert "Private Corp" not in raw


def test_budget_stops_requests_when_exhausted(monkeypatch, tmp_path):
    monkeypatch.setenv("DOCFLOW_LLM_USAGE_LOG", str(tmp_path / "usage.jsonl"))
    monkeypatch.setenv("DOCFLOW_LLM_CALL_BUDGET", "2")
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(503)])
    llm = model()

    with pytest.raises(GeminiBudgetExceeded):
        extract(llm)

    assert len(calls) == 2                       # the third attempt was never sent
    assert attempts_used() == 2
    assert llm.last_call.error == "GeminiBudgetExceeded"

    with pytest.raises(GeminiBudgetExceeded):    # and later documents send nothing
        extract(llm)

    assert len(calls) == 2


def test_budget_counts_attempts_from_earlier_runs_in_the_ledger(monkeypatch, tmp_path):
    ledger = tmp_path / "usage.jsonl"
    ledger.write_text('{"kind":"x"}\n{"kind":"y"}\n{"kind":"z"}\n', encoding="utf-8")
    monkeypatch.setenv("DOCFLOW_LLM_USAGE_LOG", str(ledger))
    monkeypatch.setenv("DOCFLOW_LLM_CALL_BUDGET", "3")
    calls, _ = install_sdk(monkeypatch, [response(matching_document())])

    with pytest.raises(GeminiBudgetExceeded):
        extract(model())

    assert calls == []


def test_no_budget_means_no_limit(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [response(matching_document())])

    for _ in range(5):
        extract(model())

    assert len(calls) == 5


# ----------------------------------------------------------------------
# Circuit breaker
# ----------------------------------------------------------------------

def test_circuit_opens_after_repeated_document_failures(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(503)])
    llm = model()

    for _ in range(2):                           # two documents fail after full retries
        with pytest.raises(FakeAPIError):
            extract(llm)

    assert len(calls) == 6

    with pytest.raises(GeminiCircuitOpen):       # the third makes no request at all
        extract(llm)

    assert len(calls) == 6
    assert llm.last_call.error == "GeminiCircuitOpen"


def test_circuit_closes_after_the_cooldown(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(503)] * 6 + [response(matching_document())])
    clock = {"now": 1000.0}
    monkeypatch.setattr(llm_extractor.time, "monotonic", lambda: clock["now"])
    llm = model()

    for _ in range(2):
        with pytest.raises(FakeAPIError):
            extract(llm)

    clock["now"] += 121.0

    assert extract(llm).number.value == "INV-1"


def test_a_success_resets_the_failure_count(monkeypatch):
    install_sdk(monkeypatch, [
        FakeAPIError(503), FakeAPIError(503), FakeAPIError(503),     # document 1 fails
        response(matching_document()),                                 # document 2 succeeds
        FakeAPIError(503), FakeAPIError(503), FakeAPIError(503),     # document 3 fails
    ])
    llm = model()

    with pytest.raises(FakeAPIError):
        extract(llm)
    extract(llm)
    with pytest.raises(FakeAPIError):
        extract(llm)

    # only one failure since the last success, so the circuit is still closed
    with pytest.raises(FakeAPIError):
        extract(llm)


def test_non_transient_errors_do_not_open_the_circuit(monkeypatch):
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(400)])
    llm = model()

    for _ in range(4):
        with pytest.raises(FakeAPIError):
            extract(llm)

    assert len(calls) == 4


def test_circuit_can_be_disabled(monkeypatch):
    monkeypatch.setenv("DOCFLOW_LLM_CIRCUIT_THRESHOLD", "0")
    calls, _ = install_sdk(monkeypatch, [FakeAPIError(503)])
    llm = model()

    for _ in range(3):
        with pytest.raises(FakeAPIError):
            extract(llm)

    assert len(calls) == 9


# ----------------------------------------------------------------------
# Configuration and secrets
# ----------------------------------------------------------------------

def test_thinking_level_is_sent_only_when_configured(monkeypatch):
    _, configs = install_sdk(monkeypatch, [response(matching_document())] * 2)

    extract(model())
    monkeypatch.setenv("DOCFLOW_LLM_THINKING_LEVEL", "low")
    extract(model())

    assert not hasattr(configs[0], "thinking_config")
    assert configs[1].thinking_config.thinking_level == "LOW"


def test_missing_key_and_model_are_clean_errors(monkeypatch):
    install_sdk(monkeypatch, [response(matching_document())])
    monkeypatch.delenv("GEMINI_API_KEY")

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        extract(model())

    monkeypatch.setenv("GEMINI_API_KEY", SECRET)

    with pytest.raises(RuntimeError, match="DOCFLOW_LLM_MODEL"):
        GeminiHeaderModel(model="").extract_document("x", DocumentType.INVOICE)


def test_error_labels_never_contain_the_api_key(monkeypatch):
    error = FakeAPIError(503, f"request with key {SECRET} failed")
    install_sdk(monkeypatch, [error])
    llm = model()

    with pytest.raises(FakeAPIError):
        extract(llm)

    assert SECRET not in llm.last_call.error
    assert SECRET not in json.dumps(usage_snapshot())
    assert llm_extractor.error_label(error) == "FakeAPIError:503"


def test_header_only_extraction_is_unchanged_and_also_retries(monkeypatch):
    calls, configs = install_sdk(monkeypatch, [FakeAPIError(503), response(matching_document())])

    result = model().extract_header("Invoice No: INV-1", DocumentType.INVOICE)

    assert result.number.value == "INV-1"
    assert len(calls) == 2
    assert configs[0].response_json_schema == gemini_response_schema()
    assert "line items" in configs[0].system_instruction.lower()
