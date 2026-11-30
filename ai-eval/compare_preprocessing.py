"""Measure OCR image preprocessing variants on the evaluation fixtures (AI-01 M2-8).

For every document that needs OCR (image-only PDFs, PNG, JPG) and every
variant in ai.preprocessing.VARIANTS, this runs the REAL OCR path
(ai.text_extraction with DOCFLOW_OCR_PREPROCESSING set) and the real
Rules-only extraction on that text, then records:

* gt_values_in_text  share of ground-truth values (header + row cells) that
                     can be read from the OCR text at all (OCR quality);
* header / rows      extraction accuracy against ground truth;
* mean_word_conf     Tesseract's own mean word confidence (0-100);
* seconds            OCR time.

Original files are only read. Gemini is never called.

    python ai-eval/compare_preprocessing.py
    python ai-eval/compare_preprocessing.py --variants legacy none gray_300dpi
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

os.environ["DOCFLOW_ENABLE_LLM"] = "0"   # never contact Gemini from this script

import pymupdf  # noqa: E402

from ai.evaluation import evaluate_header, load_ground_truth, value_in_text  # noqa: E402
from ai.line_items_evaluation import ITEM_FIELDS, evaluate_line_items  # noqa: E402
from ai.pipeline import process_extracted_text  # noqa: E402
from ai.preprocessing import DEFAULT_VARIANT, VARIANTS  # noqa: E402
from ai.schemas import Header, LineItem  # noqa: E402
from ai.text_extraction import extract_document_text  # noqa: E402

DOCUMENTS_DIR = PROJECT_ROOT / "ai-eval" / "documents"
GROUND_TRUTH_DIR = PROJECT_ROOT / "ai-eval" / "ground_truth"
RESULTS = PROJECT_ROOT / "ai-eval" / "results" / "preprocessing_comparison.json"


def ocr_documents() -> list[Path]:
    """Evaluation documents whose text comes from OCR."""

    found = []

    for path in sorted(DOCUMENTS_DIR.iterdir()):
        if not (GROUND_TRUTH_DIR / f"{path.stem}.json").is_file():
            continue
        if path.suffix.lower() in {".png", ".jpg", ".jpeg"}:
            found.append(path)
        elif path.suffix.lower() == ".pdf":
            with pymupdf.open(str(path)) as document:
                if not "".join(page.get_text() for page in document).strip():
                    found.append(path)

    return found


def truth_values(truth: dict) -> list[tuple[str, str]]:
    values = [(f"header.{k}", v) for k, v in truth["header"].items() if v is not None]
    for index, item in enumerate(truth["items"]):
        values.extend(
            (f"items.{index}.{name}", item[name])
            for name in ITEM_FIELDS if item[name] is not None
        )
    return values


def measure(path: Path, truth: dict) -> dict:
    started = time.perf_counter()
    text_result = extract_document_text(path)
    seconds = time.perf_counter() - started
    text = text_result.text
    values = truth_values(truth)
    found = sum(value_in_text(key, value, text) for key, value in values)
    words = [score for page in text_result.pages for _, score in page.words]

    result = process_extracted_text(text_result, truth["document_type"], mode="rules_only")
    header = evaluate_header(result.header, Header.model_validate(truth["header"]))
    rows = evaluate_line_items(
        result.items, [LineItem.model_validate(item) for item in truth["items"]]
    )

    return {
        "gt_values": len(values),
        "gt_values_in_text": found,
        "mean_word_conf": round(statistics.fmean(words), 1) if words else None,
        "header_correct": header["correct"],
        "header_expected": header["correct"] + header["wrong"] + header["missing"],
        "rows_correct": rows["correct_rows"],
        "rows_expected": rows["expected_rows"],
        "fully_correct": (
            header["wrong"] == header["missing"] == header["unexpected"] == 0
            and rows["correct_rows"] == rows["expected_rows"] == rows["predicted_rows"]
        ),
        "outcome": result.outcome.value,
        "seconds": round(seconds, 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--variants", nargs="+", choices=sorted(VARIANTS),
                        default=list(VARIANTS))
    parser.add_argument("--output", default=str(RESULTS))
    args = parser.parse_args(argv)

    documents = ocr_documents()
    truths = {path.stem: load_ground_truth(GROUND_TRUTH_DIR / f"{path.stem}.json")
              for path in documents}
    report: dict = {
        "default_variant": DEFAULT_VARIANT,
        "documents": [path.name for path in documents],
        "variants": {},
    }

    for variant in args.variants:
        os.environ["DOCFLOW_OCR_PREPROCESSING"] = variant
        per_document = {path.stem: measure(path, truths[path.stem]) for path in documents}

        def total(key):
            return sum(row[key] for row in per_document.values())

        confs = [row["mean_word_conf"] for row in per_document.values() if row["mean_word_conf"]]
        summary = {
            "steps": list(VARIANTS[variant]),
            "gt_value_recall_in_text": round(total("gt_values_in_text") / total("gt_values"), 4),
            "header_accuracy": round(total("header_correct") / total("header_expected"), 4),
            "row_recall": round(total("rows_correct") / total("rows_expected"), 4),
            "documents_fully_correct": sum(row["fully_correct"] for row in per_document.values()),
            "mean_word_conf": round(statistics.fmean(confs), 1) if confs else None,
            "ocr_seconds": round(total("seconds"), 1),
        }
        report["variants"][variant] = {"summary": summary, "documents": per_document}
        print(f"{variant:26s} text-recall {summary['gt_value_recall_in_text']:.3f}  "
              f"header {summary['header_accuracy']:.3f}  rows {summary['row_recall']:.3f}  "
              f"full {summary['documents_fully_correct']}/{len(documents)}  "
              f"conf {summary['mean_word_conf']}  {summary['ocr_seconds']}s")

    os.environ.pop("DOCFLOW_OCR_PREPROCESSING", None)
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"\n{len(documents)} OCR documents; report written to {output}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
