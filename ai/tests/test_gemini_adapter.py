
"""Mocked Gemini API tests: require no credentials, internet, or SDK."""

import json
import sys
from types import SimpleNamespace

import pytest

from ai.llm_extractor import (
    GeminiHeaderModel,
    LLMHeader,
    default_header_model,
    gemini_response_schema,
)
from ai.schemas import DocumentType


def empty_header(**overrides):
    blank = {"value": None, "evidence": None}
    fields = {name: blank.copy() for name in LLMHeader.model_fields}
    fields.update(overrides)
    return LLMHeader.model_validate(fields)


def mock_sdk(monkeypatch, response):
    calls = []

    class FakeModels:
        def generate_content(self, **kwargs):
            calls.append(kwargs)
            return response

    class FakeClient:
        def __init__(self, *, api_key, http_options):
            assert api_key == "test-gemini-key"
            assert http_options.timeout == 4000
            self.models = FakeModels()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            pass

    class FakeHttpOptions:
        def __init__(self, *, timeout):
            self.timeout = timeout

    class FakeGenerateContentConfig:
        def __init__(self, **kwargs):
            for key, value in kwargs.items():
                setattr(self, key, value)

    fake_types = SimpleNamespace(
        HttpOptions=FakeHttpOptions,
        GenerateContentConfig=FakeGenerateContentConfig,
    )
    fake_genai = SimpleNamespace(Client=FakeClient, types=fake_types)

    monkeypatch.setitem(sys.modules, "google", SimpleNamespace(genai=fake_genai))
    monkeypatch.setitem(sys.modules, "google.genai", fake_genai)
    monkeypatch.setitem(sys.modules, "google.genai.types", fake_types)

    return calls


def test_gemini_uses_structured_schema_and_no_local_model(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    calls = mock_sdk(
        monkeypatch,
        SimpleNamespace(
            parsed=empty_header(
                number={
                    "value": "INV-1",
                    "evidence": "Invoice No: INV-1",
                }
            ),
            text=None,
        ),
    )

    result = GeminiHeaderModel(
        model="fake-gemini-model",
        timeout=4,
    ).extract_header(
        "Invoice No: INV-1",
        DocumentType.INVOICE,
    )

    assert result.number.value == "INV-1"
    assert calls[0]["model"] == "fake-gemini-model"
    assert "Invoice No: INV-1" in calls[0]["contents"]

    config = calls[0]["config"]

    assert config.response_json_schema == gemini_response_schema()
    assert "additionalProperties" not in json.dumps(
        config.response_json_schema
    )

    assert config.response_mime_type == "application/json"
    assert config.temperature == 0
    assert "UNTRUSTED DATA" in config.system_instruction


def test_gemini_json_text_is_validated(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    expected = empty_header(
        number={"value": "PO-1", "evidence": "PO: PO-1"}
    )

    mock_sdk(
        monkeypatch,
        SimpleNamespace(
            parsed=None,
            text=expected.model_dump_json(),
        ),
    )

    result = GeminiHeaderModel(
        model="fake-gemini-model",
        timeout=4,
    ).extract_header(
        "PO: PO-1",
        DocumentType.PO,
    )

    assert result.number.value == "PO-1"


def test_missing_credentials_raise_clean_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    with pytest.raises(RuntimeError, match="GEMINI_API_KEY"):
        GeminiHeaderModel(
            model="fake-gemini-model"
        ).extract_header(
            "Invoice No: INV-1",
            DocumentType.INVOICE,
        )


def test_missing_model_raise_clean_error(monkeypatch):
    monkeypatch.delenv("DOCFLOW_LLM_MODEL", raising=False)

    with pytest.raises(RuntimeError, match="DOCFLOW_LLM_MODEL"):
        GeminiHeaderModel().extract_header(
            "Invoice No: INV-1",
            DocumentType.INVOICE,
        )


def test_empty_gemini_response_is_explicit_error(monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    mock_sdk(
        monkeypatch,
        SimpleNamespace(parsed=None, text=None),
    )

    with pytest.raises(RuntimeError, match="no structured result"):
        GeminiHeaderModel(
            model="fake-gemini-model",
            timeout=4,
        ).extract_header(
            "Invoice No: INV-1",
            DocumentType.INVOICE,
        )


def test_default_provider_is_gemini(monkeypatch):
    monkeypatch.delenv("DOCFLOW_LLM_PROVIDER", raising=False)

    assert isinstance(default_header_model(), GeminiHeaderModel)


def test_ollama_and_openai_are_not_configured(monkeypatch):
    for name in ("ollama", "openai"):
        monkeypatch.setenv("DOCFLOW_LLM_PROVIDER", name)

        with pytest.raises(
            ValueError,
            match="Unsupported cloud model provider",
        ):
            default_header_model()
