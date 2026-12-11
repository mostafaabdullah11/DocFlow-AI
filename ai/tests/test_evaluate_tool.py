"""AI-01 M2-5: the comprehensive evaluation tool (ai-eval/evaluate.py)."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

from ai.schemas import ExtractionResult

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def evaluate():
    spec = importlib.util.spec_from_file_location("evaluate", ROOT / "ai-eval" / "evaluate.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules["evaluate"] = module
    spec.loader.exec_module(module)
    return module


def test_run_writes_report_markdown_and_real_predictions(evaluate, tmp_path):
    report = evaluate.run(only=["po_01", "invoice_discount_04"], results_dir=tmp_path)

    assert (tmp_path / "evaluation_rules_only.json").is_file()
    assert "## Per header field" in (tmp_path / "evaluation_rules_only.md").read_text(encoding="utf-8")
    predictions = sorted((tmp_path / "predictions" / "rules_only").glob("*.json"))
    assert [p.stem for p in predictions] == ["invoice_discount_04", "po_01"]
    for path in predictions:
        ExtractionResult.model_validate_json(path.read_text(encoding="utf-8"))

    summary = report["summary"]
    assert summary["documents"] == 2
    assert summary["complete_document_success_rate"] == 1.0
    assert summary["unflagged_wrong_successes"] == 0


def test_per_field_metrics_report_their_sample_counts(evaluate, tmp_path):
    summary = evaluate.run(only=["po_01", "invoice_discount_04"], results_dir=tmp_path)["summary"]
    discount = summary["per_field"]["discount_amount"]

    # discount appears on one document; the other correctly leaves it empty.
    assert discount["documents"] == 2
    assert discount["expected"] == 1
    assert (discount["correct"], discount["both_absent"]) == (1, 1)
    assert discount["accuracy"] == 1.0 and discount["accuracy_when_present"] == 1.0
    assert set(summary["per_item_field"]) == {"description", "quantity", "unit_price", "line_total"}


def record(header_status, item_status="CORRECT"):
    fields = {name: {"status": header_status.get(name, "CORRECT"), "expected": "x",
                     "predicted": "x"} for name in (
        "number", "supplier_name", "date", "currency", "subtotal",
        "tax_amount", "discount_amount", "total_amount")}
    counts = {key: sum(f["status"] == key.upper() for f in fields.values())
              for key in ("correct", "wrong", "missing", "unexpected")}
    counts["both_absent"] = sum(f["status"] == "BOTH_ABSENT" for f in fields.values())
    match = item_status == "CORRECT"
    row = {"line_no": 1, "status": item_status,
           "fields": {n: {"matches": match} for n in ("description", "quantity", "unit_price", "line_total")}}
    return {
        "fully_correct": all(f["status"] in ("CORRECT", "BOTH_ABSENT") for f in fields.values()) and match,
        "outcome": "SUCCESS", "review_required": False, "unflagged_wrong_success": False,
        "header": counts | {"fields": fields},
        "items": {"expected_rows": 1, "predicted_rows": 1, "correct_rows": int(match),
                  "wrong_rows": int(not match), "missing_rows": 0, "unexpected_rows": 0,
                  "field_correct": 4 if match else 0, "field_total": 4, "rows": [row]},
        "errors": [],
    }


def test_metric_definitions_for_missing_wrong_unexpected_and_absent(evaluate):
    summary = evaluate.summarize([
        record({"total_amount": "WRONG"}),
        record({"total_amount": "MISSING"}),
        record({"total_amount": "UNEXPECTED"}),
        record({"total_amount": "BOTH_ABSENT"}),
    ])
    total = summary["per_field"]["total_amount"]

    assert total["expected"] == 2                     # WRONG + MISSING (truth present)
    assert total["accuracy"] == 0.25                  # only the correctly-absent one
    assert total["accuracy_when_present"] == 0.0
    assert total["precision"] == 0.0                  # 0 correct of WRONG + UNEXPECTED
    assert summary["documents_fully_correct"] == 1


def test_error_attribution_separates_ocr_from_extraction(evaluate):
    assert evaluate._attribute("header.total_amount", "441.00", "Total: 441,00") == "EXTRACTION_ERROR"
    assert evaluate._attribute("header.total_amount", "441.00", "Total: 447.00") == "OCR_ERROR"
    assert evaluate._attribute("header.date", "2026-10-17", "Date 17.10.2026") == "EXTRACTION_ERROR"
    assert evaluate._attribute("items.0.quantity", "10", "Box io 15.00") == "OCR_ERROR"


def test_committed_rules_only_results_are_consistent():
    report = json.loads((ROOT / "ai-eval" / "results" / "evaluation_rules_only.json")
                        .read_text(encoding="utf-8"))
    summary = report["summary"]

    assert summary["documents"] == len(report["documents"]) == 21
    assert summary["documents_fully_correct"] == sum(d["fully_correct"] for d in report["documents"])
    assert summary["unflagged_wrong_successes"] == 0


def test_high_confidence_errors_are_counted_against_the_backend_threshold(evaluate, tmp_path):
    summary = evaluate.run(only=["po_01"], results_dir=tmp_path)["summary"]

    assert evaluate.BACKEND_THRESHOLD == 0.80
    assert summary["high_confidence_errors"] == 0
    assert "Wrong values scored >= 0.80" in (tmp_path / "evaluation_rules_only.md").read_text(
        encoding="utf-8")


@pytest.fixture(scope="module")
def stress(evaluate):
    spec = importlib.util.spec_from_file_location(
        "stress_evaluate", ROOT / "ai-eval" / "stress_evaluate.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_stress_copies_are_degraded_deterministically_and_keep_the_original(stress, tmp_path):
    original = ROOT / "ai-eval" / "documents" / "po_01.pdf"
    before = original.read_bytes()

    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    first = stress.write_degraded(original, "noise_jpeg", tmp_path / "a")
    second = stress.write_degraded(original, "noise_jpeg", tmp_path / "b")

    assert first.read_bytes() == second.read_bytes()
    assert original.read_bytes() == before


@pytest.mark.ocr
def test_stress_run_scores_a_degraded_copy_against_the_original_truth(stress, tmp_path):
    report = stress.run(["skew_+2"], only=["po_01"], results_dir=tmp_path)

    assert report["summary"]["documents"] == 1
    assert report["documents"][0]["name"] == "po_01__skew_+2"
    assert report["documents"][0]["text_source"] == "OCR", (
    f"OCR diagnostic: {json.dumps(report['documents'][0], ensure_ascii=True, indent=2)}")
    assert "high_confidence_errors" in report["by_variant"]["skew_+2"]
    assert (tmp_path / "stress_rules_only.md").is_file()
