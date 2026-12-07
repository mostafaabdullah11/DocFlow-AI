"""Stress evaluation: every fixture re-scanned under controlled degradations.

The 21-document evaluation has only nine OCR documents, too few to see how
confidence behaves when OCR goes wrong. This tool renders every fixture page
to an image, degrades it in a fixed, seeded way (tilt, noise, JPEG
compression, low resolution), and runs the full pipeline on the degraded copy
against the ORIGINAL ground truth. It adds harder cases; it replaces none.

scan_robustness.py re-renders only the two scanned layouts and reports
document outcomes; this tool covers all 21 fixtures (PDF, PNG, JPG) and keeps
every value's confidence next to its correctness, which is what the
confidence audit needs ("wrong values scored >= 0.80").

Degradations (deterministic):

    skew_+2       rotated +2.0 degrees
    skew_-3       rotated -3.0 degrees
    noise_jpeg    Gaussian pixel noise (sigma 12) + JPEG quality 40
    lowres        rescanned at ~120 dpi (60%) with a slight blur
    combo         +1.5 degrees, noise (sigma 8), JPEG quality 55

Outputs (real predictions; the degraded images are temporary):

    ai-eval/results/stress_rules_only.json
    ai-eval/results/stress_rules_only.md

Run from the project root (Rules only, offline; about two minutes):

    python ai-eval/stress_evaluate.py
    python ai-eval/stress_evaluate.py --only invoice_01 --variants skew_+2
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from collections import defaultdict
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import evaluate  # noqa: E402  (ai-eval/evaluate.py)

RENDER_DPI = 200

VARIANTS: dict[str, dict] = {
    "skew_+2": {"angle": 2.0},
    "skew_-3": {"angle": -3.0},
    "noise_jpeg": {"sigma": 12.0, "quality": 40},
    "lowres": {"scale": 0.6, "blur": 0.6},
    "combo": {"angle": 1.5, "sigma": 8.0, "quality": 55},
}


def page_images(path: Path) -> list[Image.Image]:
    """Every page of a fixture as an RGB image (PDF pages rendered at 200 dpi)."""

    if path.suffix.lower() != ".pdf":
        with Image.open(path) as image:
            return [image.convert("RGB")]

    images = []
    with pymupdf.open(str(path)) as document:
        for page in document:
            pixmap = page.get_pixmap(dpi=RENDER_DPI, colorspace=pymupdf.csRGB, alpha=False)
            images.append(Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples))
    return images


def degrade(image: Image.Image, angle: float = 0.0, sigma: float = 0.0,
            scale: float = 1.0, blur: float = 0.0, seed: int = 11, **_) -> Image.Image:
    if angle:
        image = image.rotate(angle, resample=Image.BICUBIC, expand=False, fillcolor=(255, 255, 255))
    if scale != 1.0:
        image = image.resize((round(image.width * scale), round(image.height * scale)),
                             Image.LANCZOS)
    if blur:
        image = image.filter(ImageFilter.GaussianBlur(blur))
    if sigma:
        pixels = np.asarray(image, dtype=np.float32)
        noise = np.random.default_rng(seed).normal(0.0, sigma, pixels.shape[:2])
        image = Image.fromarray(np.clip(pixels + noise[:, :, None], 0, 255).astype(np.uint8), "RGB")
    return image


def write_degraded(path: Path, variant: str, folder: Path) -> Path:
    """Save the degraded copy: a JPEG for one page, an image-only PDF otherwise."""

    settings = VARIANTS[variant]
    quality = settings.get("quality", 80)
    pages = [degrade(image, **settings) for image in page_images(path)]

    if len(pages) == 1:
        target = folder / f"{path.stem}__{variant}.jpg"
        pages[0].save(target, "JPEG", quality=quality)
        return target

    target = folder / f"{path.stem}__{variant}.pdf"
    with pymupdf.open() as document:
        for index, image in enumerate(pages):
            jpeg = folder / f"page_{index}.jpg"
            image.save(jpeg, "JPEG", quality=quality)
            width = image.width * 72 / (RENDER_DPI * settings.get("scale", 1.0))
            height = image.height * 72 / (RENDER_DPI * settings.get("scale", 1.0))
            page = document.new_page(width=width, height=height)
            page.insert_image(page.rect, filename=str(jpeg))
        document.set_metadata({})   # no creation time: identical bytes on every run
        document.save(target, no_new_id=True)
    return target


def run(variants: list[str], only: list[str] | None = None,
        results_dir: Path = evaluate.RESULTS_DIR) -> dict:
    os.environ["DOCFLOW_ENABLE_LLM"] = "0"
    records = []

    with tempfile.TemporaryDirectory(prefix="docflow-stress-") as tmp:
        folder = Path(tmp)
        for path in evaluate._documents(only):
            for variant in variants:
                degraded = write_degraded(path, variant, folder)
                record, _ = evaluate.evaluate_document(
                    degraded, "rules_only",
                    truth_path=evaluate.GROUND_TRUTH_DIR / f"{path.stem}.json",
                    label=f"{path.stem}__{variant}",
                )
                record["source_format"] = evaluate.FORMATS[path.suffix.lower()]
                record["variant"] = variant
                records.append(record)

    by_variant = defaultdict(list)
    for record in records:
        by_variant[record["variant"]].append(record)

    report = {
        "dataset": "evaluation fixtures re-scanned with seeded degradations (stress set)",
        "mode": "RULES_ONLY",
        "variants": {name: VARIANTS[name] for name in variants},
        "summary": evaluate.summarize(records),
        "by_variant": {key: evaluate.summarize(value) for key, value in by_variant.items()},
        "confidence_vs_correctness": evaluate.confidence_table(records),
        "documents": [{k: v for k, v in record.items() if k != "confidence"} for record in records],
    }

    results_dir.mkdir(parents=True, exist_ok=True)
    (results_dir / "stress_rules_only.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (results_dir / "stress_rules_only.md").write_text(render_markdown(report), encoding="utf-8")
    return report


def render_markdown(report: dict) -> str:
    pct = evaluate._pct
    s = report["summary"]
    lines = [
        "# DocFlow AI stress evaluation - RULES_ONLY",
        "",
        "Generated by `python ai-eval/stress_evaluate.py`: every fixture re-scanned with a",
        "seeded degradation and scored against its original ground truth. Synthetic data;",
        "scores are heuristic, not calibrated probabilities.",
        "",
        "| Metric | Value |",
        "|---|---:|",
        f"| Degraded documents | {s['documents']} |",
        f"| Fully correct | {s['documents_fully_correct']} ({pct(s['complete_document_success_rate'])}) |",
        f"| Header accuracy | {pct(s['header']['accuracy'])} "
        f"({s['header']['correct']}/{s['header']['expected_fields']}) |",
        f"| Row precision / recall / F1 | {pct(s['line_items']['row_precision'])} / "
        f"{pct(s['line_items']['row_recall'])} / {pct(s['line_items']['row_f1'])} |",
        f"| Line-item field accuracy | {pct(s['line_items']['field_accuracy'])} "
        f"({s['line_items']['field_correct']}/{s['line_items']['field_total']}) |",
        f"| Wrong results as unflagged SUCCESS | {s['unflagged_wrong_successes']} |",
        f"| Wrong values scored >= {evaluate.BACKEND_THRESHOLD:.2f} | {s['high_confidence_errors']} |",
        "",
        "## By degradation",
        "",
        "| Variant | Docs | Fully correct | Header accuracy | Row F1 | Cell accuracy "
        "| Unflagged wrong SUCCESS | Wrong values >= 0.80 |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for name, m in report["by_variant"].items():
        lines.append(
            f"| {name} | {m['documents']} | {m['documents_fully_correct']} | "
            f"{pct(m['header']['accuracy'])} | {pct(m['line_items']['row_f1'])} | "
            f"{pct(m['line_items']['field_accuracy'])} | {m['unflagged_wrong_successes']} | "
            f"{m['high_confidence_errors']} |")

    lines += ["", "## Confidence against observed correctness", "",
              "| Score range | Values | Correct | Observed accuracy |", "|---|---:|---:|---:|"]
    for row in report["confidence_vs_correctness"]:
        lines.append(f"| {row['range']} | {row['values']} | {row['correct']} | "
                     f"{pct(row['observed_accuracy'])} |")

    confident = [(record["name"], error) for record in report["documents"]
                 for error in record["high_confidence_errors"]]
    lines += ["", f"## Wrong values scored >= {evaluate.BACKEND_THRESHOLD:.2f}", ""]
    if confident:
        lines += ["| Document | Field | Predicted | Score |", "|---|---|---|---:|"]
        lines += [f"| {name} | {error['field']} | {error['predicted']} | {error['score']:.2f} |"
                  for name, error in confident]
    else:
        lines.append("None.")

    unflagged = [record["name"] for record in report["documents"] if record["unflagged_wrong_success"]]
    lines += ["", "## Wrong results returned as SUCCESS without review", ""]
    lines.append(", ".join(unflagged) if unflagged else "None.")

    lines += ["", "## Every error", "", "| Document | Field | Expected | Predicted | Cause |",
              "|---|---|---|---|---|"]
    for record in report["documents"]:
        for error in record["errors"]:
            lines.append(f"| {record['name']} | {error['field']} | {error['expected']} | "
                         f"{error['predicted']} | {error['cause']} |")

    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--only", nargs="+", metavar="NAME")
    parser.add_argument("--variants", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--results-dir", default=str(evaluate.RESULTS_DIR))
    args = parser.parse_args(argv)

    report = run(args.variants, args.only, Path(args.results_dir))
    s = report["summary"]
    print(f"DocFlow AI stress evaluation (RULES_ONLY): {s['documents']} degraded documents")
    print(f"  fully correct           {s['documents_fully_correct']}/{s['documents']}")
    print(f"  header accuracy         {evaluate._pct(s['header']['accuracy'])}")
    print(f"  rows P/R/F1             {evaluate._pct(s['line_items']['row_precision'])} / "
          f"{evaluate._pct(s['line_items']['row_recall'])} / {evaluate._pct(s['line_items']['row_f1'])}")
    print(f"  item field accuracy     {evaluate._pct(s['line_items']['field_accuracy'])}")
    print(f"  unflagged wrong SUCCESS {s['unflagged_wrong_successes']}")
    print(f"  wrong values >= {evaluate.BACKEND_THRESHOLD:.2f}    {s['high_confidence_errors']}")
    for name, m in report["by_variant"].items():
        print(f"    {name:<11} fully correct {m['documents_fully_correct']}/{m['documents']}"
              f"  cells {evaluate._pct(m['line_items']['field_accuracy'])}"
              f"  hi-conf errors {m['high_confidence_errors']}"
              f"  unflagged {m['unflagged_wrong_successes']}")
    print(f"Results in {args.results_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
