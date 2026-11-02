
"""Evaluation runner in the three modes, and the replay cache behind it.

A stub stands in for Gemini, so these tests spend no API calls. The stub
returns ground-truth-free output derived from the document text only.
"""

import json
import re
import shutil
from pathlib import Path

import pytest

from hybrid_helpers import StubModel, document, field, item, matching_document

from ai.batch_evaluation import estimate_cost_usd, evaluate_dataset, main
from ai.llm_cache import CacheMiss, ReplayCachedModel
from ai.llm_extractor import CallInfo
from ai.schemas import DocumentType, ExtractionMode

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "ai-eval" / "documents"
GROUND_TRUTH = ROOT / "ai-eval" / "ground_truth"

SAMPLE = ["invoice_with_items_01", "po_01"]


@pytest.fixture
def subset(tmp_path):
    """A two-document copy of the dataset, so runs are fast and hermetic."""

    docs, truth = tmp_path / "documents", tmp_path / "ground_truth"
    docs.mkdir()
    truth.mkdir()

    for name in SAMPLE:
        shutil.copy(DOCUMENTS / f"{name}.pdf", docs)
        shutil.copy(GROUND_TRUTH / f"{name}.json", truth)

    return docs, truth


class TextDrivenStub(StubModel):
    """Builds a perfect-looking Gemini answer from the text it is sent."""

    def extract_document(self, text, document_type):
        self.calls += 1
        self.texts.append(text)
        self.last_call = self.info

        def grab(label):
            match = re.search(rf"^{label}[: ]+(.+)$", text, re.MULTILINE | re.IGNORECASE)
            return (match.group(1).strip(), match.group(0).strip()) if match else (None, None)

        fields = {}

        for name, label in (("subtotal", "Subtotal"), ("tax_amount", "Tax"), ("total_amount", "Total")):
            value, evidence = grab(label)

            if value:
                fields[name] = field(f"{float(value):.2f}", evidence)

        rows = [
            item(m.group(1), m.group(2), m.group(3), m.group(4), evidence=m.group(0))
            for m in re.finditer(r"^(\S.*?) (\d+) (\d+\.\d\d) (\d+\.\d\d)$", text, re.MULTILINE)
            if not m.group(1).lower().startswith(("subtotal", "tax", "total", "description"))
        ]

        return document(items=rows, **fields)


# ----------------------------------------------------------------------
# Modes
# ----------------------------------------------------------------------

def test_default_evaluation_is_rules_only_and_makes_no_gemini_call(subset):
    llm = TextDrivenStub()

    report = evaluate_dataset(*subset, llm=llm)

    assert llm.calls == 0
    assert report["summary"]["mode"] == "RULES_ONLY"
    assert report["summary"]["execution"]["gemini_executed"] == 0
    assert report["summary"]["execution"]["execution_status"]["RULES_ONLY"] == 2
    assert report["summary"]["documents_fully_correct"] == 2


def test_hybrid_evaluation_runs_both_sources_for_every_document(subset):
    llm = TextDrivenStub()

    report = evaluate_dataset(*subset, mode="hybrid", llm=llm)
    execution = report["summary"]["execution"]

    assert llm.calls == 2
    assert execution["rules_executed"] == 2
    assert execution["gemini_executed"] == 2
    assert execution["gemini_ok"] == 2
    assert execution["execution_status"]["HYBRID_COMPLETED"] == 2
    assert execution["average_gemini_latency_ms"] == 12
    for record in report["documents"]:
        assert record["extraction"]["rules"]["executed"] is True
        assert record["extraction"]["gemini"]["executed"] is True


def test_gemini_only_evaluation_skips_the_rules(subset):
    llm = TextDrivenStub()

    report = evaluate_dataset(*subset, mode="gemini_only", llm=llm)
    execution = report["summary"]["execution"]

    assert report["summary"]["mode"] == "GEMINI_ONLY"
    assert execution["rules_executed"] == 0
    assert execution["execution_status"]["GEMINI_ONLY"] == 2


def test_failing_gemini_degrades_every_hybrid_document(subset):
    llm = StubModel(error=TimeoutError("slow"))

    report = evaluate_dataset(*subset, mode="hybrid", llm=llm)
    execution = report["summary"]["execution"]

    assert execution["execution_status"]["HYBRID_DEGRADED"] == 2
    assert execution["gemini_failed_documents"] == 2
    assert execution["review_required_documents"] == 2
    assert report["summary"]["documents_fully_correct"] == 2    # rules still deliver


def test_the_evaluation_can_be_limited_to_named_documents(subset):
    report = evaluate_dataset(*subset, only=["po_01"])

    assert [r["name"] for r in report["documents"]] == ["po_01"]


def test_metric_definitions_are_the_same_in_every_mode(subset):
    rules = evaluate_dataset(*subset)["summary"]
    hybrid = evaluate_dataset(*subset, mode="hybrid", llm=TextDrivenStub())["summary"]

    for key in ("header", "line_items"):
        assert set(rules[key]) == set(hybrid[key])


def test_ground_truth_is_never_an_input_to_extraction(subset):
    llm = TextDrivenStub()

    evaluate_dataset(*subset, mode="hybrid", llm=llm)

    truth_text = " ".join(
        (subset[1] / f"{name}.json").read_text(encoding="utf-8") for name in SAMPLE
    )
    assert all("document_type" not in sent and '"line_no"' not in sent for sent in llm.texts)
    assert all(sent not in truth_text for sent in llm.texts)


# ----------------------------------------------------------------------
# Cost accounting
# ----------------------------------------------------------------------

def test_cost_is_estimated_only_from_supplied_prices():
    usage = {"input_tokens": 1_000_000, "output_tokens": 200_000, "thought_tokens": 50_000}

    assert estimate_cost_usd(usage, None, None) is None
    assert estimate_cost_usd(usage, 0.30, None) is None
    assert estimate_cost_usd(usage, 0.30, 2.50) == pytest.approx(0.30 + 250_000 * 2.50 / 1e6)


def test_zero_live_tokens_cost_nothing():
    usage = {"input_tokens": 0, "output_tokens": 0, "thought_tokens": 0}

    assert estimate_cost_usd(usage, 0.30, 2.50) == 0


# ----------------------------------------------------------------------
# Replay cache
# ----------------------------------------------------------------------

def test_replay_cache_sends_each_input_to_the_api_once(tmp_path):
    inner = StubModel(matching_document())
    cache = ReplayCachedModel(inner, tmp_path / "cache.json")

    first = cache.extract_document("Invoice No: INV-1", DocumentType.INVOICE)
    first_info = cache.last_call
    second = cache.extract_document("Invoice No: INV-1", DocumentType.INVOICE)

    assert inner.calls == 1
    assert second == first
    assert first_info.cached is False and first_info.attempts == 1
    assert cache.last_call.cached is True and cache.last_call.attempts == 0


def test_replay_cache_keeps_latency_and_tokens_but_marks_them_replayed(tmp_path):
    cache = ReplayCachedModel(StubModel(matching_document()), tmp_path / "cache.json")

    cache.extract_document("text", DocumentType.INVOICE)
    cache.extract_document("text", DocumentType.INVOICE)

    info = cache.last_call
    assert (info.latency_ms, info.input_tokens, info.output_tokens) == (12, 100, 50)
    assert info.cached is True


def test_replay_cache_distinguishes_text_and_document_type(tmp_path):
    inner = StubModel(matching_document())
    cache = ReplayCachedModel(inner, tmp_path / "cache.json")

    cache.extract_document("a", DocumentType.INVOICE)
    cache.extract_document("b", DocumentType.INVOICE)
    cache.extract_document("a", DocumentType.PO)

    assert inner.calls == 3


def test_replay_cache_persists_across_instances(tmp_path):
    path = tmp_path / "cache.json"
    ReplayCachedModel(StubModel(matching_document()), path).extract_document("t", DocumentType.INVOICE)
    inner = StubModel(matching_document())

    ReplayCachedModel(inner, path).extract_document("t", DocumentType.INVOICE)

    assert inner.calls == 0


def test_replay_cache_never_stores_failures(tmp_path):
    path = tmp_path / "cache.json"
    cache = ReplayCachedModel(StubModel(error=TimeoutError()), path)

    with pytest.raises(TimeoutError):
        cache.extract_document("t", DocumentType.INVOICE)

    assert not path.exists() or json.loads(path.read_text(encoding="utf-8")) == {}


def test_offline_replay_refuses_to_call_the_api(tmp_path):
    inner = StubModel(matching_document())
    cache = ReplayCachedModel(inner, tmp_path / "cache.json", offline=True)

    with pytest.raises(CacheMiss):
        cache.extract_document("never recorded", DocumentType.INVOICE)

    assert inner.calls == 0


def test_replay_cache_file_holds_no_credentials(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-secret-123")
    path = tmp_path / "cache.json"
    ReplayCachedModel(StubModel(matching_document()), path).extract_document("t", DocumentType.INVOICE)

    assert "dummy-secret-123" not in path.read_text(encoding="utf-8")


def test_cached_documents_are_counted_as_replayed_not_as_live_calls(subset, tmp_path):
    cache = ReplayCachedModel(TextDrivenStub(), tmp_path / "cache.json")

    evaluate_dataset(*subset, mode="hybrid", llm=cache)
    second = evaluate_dataset(*subset, mode="gemini_only", llm=cache)["summary"]["execution"]

    assert second["gemini_documents_replayed_from_cache"] == 2
    assert second["gemini_executed"] == 2
    assert second["api_attempts"] == 0


# ----------------------------------------------------------------------
# Command line
# ----------------------------------------------------------------------

def test_command_line_default_is_rules_only_and_offline(monkeypatch, capsys, tmp_path):
    def refuse():
        raise AssertionError("no model may be created in the default mode")

    monkeypatch.setattr("ai.llm_extractor.default_header_model", refuse)

    main(["--only", "po_01", "--report", str(tmp_path / "r.json")])

    report = json.loads((tmp_path / "r.json").read_text(encoding="utf-8"))
    assert report["summary"]["mode"] == "RULES_ONLY"
    assert "EXECUTION (RULES_ONLY)" in capsys.readouterr().out


def test_command_line_hybrid_uses_the_cache_and_the_budget_flags(monkeypatch, tmp_path):
    llm = TextDrivenStub()
    monkeypatch.setattr("ai.llm_extractor.default_header_model", lambda: llm)

    main([
        "--mode", "hybrid", "--only", "po_01",
        "--cache", str(tmp_path / "c.json"),
        "--usage-log", str(tmp_path / "u.jsonl"),
        "--call-budget", "5",
        "--report", str(tmp_path / "r.json"),
    ])

    import os
    assert os.environ["DOCFLOW_LLM_CALL_BUDGET"] == "5"
    assert os.environ["DOCFLOW_LLM_USAGE_LOG"] == str(tmp_path / "u.jsonl")
    assert llm.calls == 1
    assert (tmp_path / "c.json").is_file()
    monkeypatch.delenv("DOCFLOW_LLM_CALL_BUDGET")
    monkeypatch.delenv("DOCFLOW_LLM_USAGE_LOG")
