"""AI-01 M2-1: Gemini is opt-in, nothing is sent without authorization, and
importing the AI package has no configuration or network side effects."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pymupdf
import pytest

from hybrid_helpers import INVOICE_TEXT, StubModel, matching_document

from ai import hybrid_extractor
from ai.hybrid_extractor import gemini_authorized, process_text, resolve_mode
from ai.llm_extractor import load_local_env_file
from ai.pipeline import process_document
from ai.schemas import ExecutionStatus, ExtractionMode, Outcome

ROOT = Path(__file__).resolve().parents[2]


def forbid_default_model(monkeypatch):
    def refuse():
        raise AssertionError("a Gemini client must not be built without authorization")

    monkeypatch.setattr(hybrid_extractor, "default_header_model", refuse)


def invoice_pdf(tmp_path):
    path = tmp_path / "invoice.pdf"
    with pymupdf.open() as document:
        page = document.new_page()
        for index, line in enumerate(INVOICE_TEXT.splitlines()):
            page.insert_text((56, 60 + index * 16), line, fontsize=10)
        document.save(path)
    return path


# ----------------------------------------------------------------------
# Import has no side effects
# ----------------------------------------------------------------------

def test_importing_the_ai_package_does_not_read_a_dotenv_file(tmp_path):
    """A .env in the working directory must not leak into the environment."""

    (tmp_path / ".env").write_text(
        "GEMINI_API_KEY=dummy-key-from-dotenv\nDOCFLOW_ENABLE_LLM=1\n", encoding="utf-8"
    )
    environment = {
        key: value for key, value in os.environ.items()
        if key not in ("GEMINI_API_KEY", "DOCFLOW_ENABLE_LLM", "DOCFLOW_EXTRACTION_MODE")
    }
    environment["PYTHONPATH"] = str(ROOT)
    code = (
        "import os, json\n"
        "import ai.pipeline, ai.hybrid_extractor, ai.llm_extractor, ai.batch_evaluation\n"
        "import ai.evaluation, ai.invoice_extractor, ai.po_extractor\n"
        "from ai.hybrid_extractor import resolve_mode\n"
        "print(json.dumps({'key': os.getenv('GEMINI_API_KEY'),\n"
        "  'flag': os.getenv('DOCFLOW_ENABLE_LLM'), 'mode': resolve_mode().value}))\n"
    )

    completed = subprocess.run(
        [sys.executable, "-c", code], cwd=tmp_path, env=environment,
        capture_output=True, text=True, timeout=120, check=True,
    )
    state = json.loads(completed.stdout.strip().splitlines()[-1])

    assert state == {"key": None, "flag": None, "mode": "RULES_ONLY"}


def test_no_module_calls_load_dotenv_at_import_time():
    for path in (ROOT / "ai").glob("*.py"):
        source = path.read_text(encoding="utf-8")
        top_level = [line for line in source.splitlines() if line.startswith("load_dotenv(")]
        assert not top_level, path.name


# ----------------------------------------------------------------------
# Mode resolution and authorization
# ----------------------------------------------------------------------

def test_without_any_configuration_the_mode_is_rules_only(monkeypatch):
    monkeypatch.delenv("DOCFLOW_ENABLE_LLM", raising=False)

    assert gemini_authorized() is False
    assert resolve_mode() == ExtractionMode.RULES_ONLY


@pytest.mark.parametrize("value", ["", "0", "true", "yes", "2"])
def test_only_the_exact_value_1_authorizes_gemini(monkeypatch, value):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", value)

    assert gemini_authorized() is False


def test_hybrid_requested_without_authorization_sends_nothing(monkeypatch):
    forbid_default_model(monkeypatch)

    result = process_text(INVOICE_TEXT, "INVOICE", mode="hybrid")
    meta = result.extraction

    assert meta.mode == ExtractionMode.HYBRID
    assert meta.gemini.executed is False and meta.gemini.ok is False
    assert meta.gemini.error == "NOT_AUTHORIZED"
    assert meta.execution == ExecutionStatus.HYBRID_DEGRADED     # never "completed"
    assert "LLM_NOT_AUTHORIZED" in result.warnings
    assert "GEMINI_UNAVAILABLE" in meta.review_reasons
    assert result.header.number == "INV-1"                       # rules still ran


def test_gemini_only_without_authorization_executes_nothing(monkeypatch):
    forbid_default_model(monkeypatch)

    result = process_text(INVOICE_TEXT, "INVOICE", mode="gemini_only")

    assert result.extraction.execution == ExecutionStatus.NOT_EXECUTED
    assert result.extraction.rules.executed is False
    assert result.extraction.gemini.executed is False
    assert result.outcome == Outcome.FAILED


def test_configured_mode_is_ignored_without_the_opt_in(monkeypatch):
    forbid_default_model(monkeypatch)
    monkeypatch.setenv("DOCFLOW_EXTRACTION_MODE", "gemini_only")

    result = process_text(INVOICE_TEXT, "INVOICE")

    assert result.extraction.mode == ExtractionMode.RULES_ONLY


def test_authorized_hybrid_runs_both_sources_even_when_rules_found_everything(monkeypatch):
    llm = StubModel(matching_document())
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setattr(hybrid_extractor, "default_header_model", lambda: llm)

    result = process_text(INVOICE_TEXT, "INVOICE")

    assert result.extraction.mode == ExtractionMode.HYBRID
    assert result.extraction.rules.executed and result.extraction.rules.header_fields >= 7
    assert llm.calls == 1
    assert result.extraction.execution == ExecutionStatus.HYBRID_COMPLETED


def test_an_injected_model_is_an_explicit_authorization(monkeypatch):
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "0")
    llm = StubModel(matching_document())

    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="hybrid")

    assert llm.calls == 1
    assert result.extraction.execution == ExecutionStatus.HYBRID_COMPLETED


def test_a_failed_gemini_run_is_degraded_not_completed():
    result = process_text(INVOICE_TEXT, "INVOICE", llm=StubModel(error=TimeoutError()), mode="hybrid")

    assert result.extraction.execution == ExecutionStatus.HYBRID_DEGRADED
    assert result.extraction.gemini.executed is True and result.extraction.gemini.ok is False
    assert "LLM_FALLBACK:TimeoutError" in result.warnings


def test_process_document_default_is_rules_only_and_offline(tmp_path, monkeypatch):
    forbid_default_model(monkeypatch)
    monkeypatch.delenv("DOCFLOW_ENABLE_LLM", raising=False)

    result = process_document(invoice_pdf(tmp_path), "INVOICE")

    assert result.extraction.mode == ExtractionMode.RULES_ONLY
    assert result.extraction.execution == ExecutionStatus.RULES_ONLY
    assert result.extraction.gemini.executed is False
    assert result.header.number == "INV-1"


# ----------------------------------------------------------------------
# Explicit .env loading
# ----------------------------------------------------------------------

def test_env_file_is_loaded_only_when_asked_and_never_overrides(tmp_path, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("GEMINI_API_KEY=from-file\nDOCFLOW_LLM_MODEL=file-model\n", encoding="utf-8")
    monkeypatch.setenv("DOCFLOW_LLM_MODEL", "already-set")

    assert load_local_env_file(tmp_path / "absent.env") is False
    assert os.getenv("GEMINI_API_KEY") is None

    assert load_local_env_file(env) is True
    assert os.getenv("GEMINI_API_KEY") == "from-file"
    assert os.getenv("DOCFLOW_LLM_MODEL") == "already-set"

    monkeypatch.delenv("GEMINI_API_KEY")


def test_rules_only_evaluation_cli_never_reads_the_env_file(monkeypatch, tmp_path):
    from ai import batch_evaluation, llm_extractor

    def refuse(*args, **kwargs):
        raise AssertionError("rules_only must not read a .env file")

    monkeypatch.setattr(llm_extractor, "load_local_env_file", refuse)

    batch_evaluation.main(["--only", "po_01", "--report", str(tmp_path / "r.json")])

    report = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert report["summary"]["execution"]["gemini_executed"] == 0
    assert report["summary"]["execution"]["api_attempts"] == 0


def test_the_api_key_never_appears_in_a_result(monkeypatch):
    secret = "sk-test-must-never-appear-anywhere"
    monkeypatch.setenv("GEMINI_API_KEY", secret)
    monkeypatch.setenv("DOCFLOW_ENABLE_LLM", "1")
    monkeypatch.setenv("DOCFLOW_LLM_MODEL", "some-model")
    monkeypatch.setenv("DOCFLOW_LLM_MAX_ATTEMPTS", "1")

    class Boom(Exception):
        pass

    llm = StubModel(error=Boom(secret))
    result = process_text(INVOICE_TEXT, "INVOICE", llm=llm, mode="hybrid")

    assert secret not in result.model_dump_json()
