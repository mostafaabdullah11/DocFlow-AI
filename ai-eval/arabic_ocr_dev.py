"""Train/dev evaluation of the Arabic OCR pass (AI-02-C). Never reads the D2 test split.

    python ai-eval/arabic_ocr_dev.py build-pool --out <folder>             # 49 fresh scans, templates 0-6
    python ai-eval/arabic_ocr_dev.py evaluate [--pool <folder>] [--without <part> ...]

``evaluate`` reads the D2 train/dev scans (10 documents), plus the development
pool when ``--pool`` is given, with the full extraction profile
(rules+ranker+calibration, no LLM), and prints, per split, header-field
accuracy (same scoring as ``evaluate_final.py``: ``ranker.same_value``), the
number of wrong values and the number of wrong values reported with confidence
>= 0.80. ``--without`` switches one AI-02-C part off to measure it:
``numeral``, ``merge``, ``fusion``, ``pinned-ara`` or ``two-number-rule``.

The development pool is generated with the dataset renderer from the
train/dev templates only (0-4 -> ``pool_train``, 5-6 -> ``pool_dev``), seeds
700000+, Arabic:bilingual 3:1, scanned PDF / JPG / PNG, the ``legacy`` render
profile for two documents in three (needs Arial, as the frozen D2 rebuild
does) and ``v2`` for the rest. It is written to ``--out``, never into
``ai-eval/datasets``; templates 7-9 (held-out) are never used.

Arabic OCR needs Tesseract with ``eng``, ``ara`` and ``osd`` (see
docs/ai/arabic.md); without ``ara`` the scans are reported as
``OCR_LANGUAGE_MISSING`` and the numbers mean nothing.
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

HEADER = ("number", "supplier_name", "date", "currency", "subtotal", "tax_amount", "discount_amount", "total_amount")
POOL_SEED = 700_000
POOL_TEMPLATES = 7          # 0-6: train (0-4) and dev (5-6) templates only
PARTS = ("numeral", "merge", "fusion", "pinned-ara", "two-number-rule")


def build_pool(out: Path, count: int) -> None:
    from render import SUFFIX, make_spec, render_document

    if (ROOT / "ai-eval" / "datasets").resolve() in out.resolve().parents:
        raise SystemExit("the development pool must not be written into ai-eval/datasets")
    (out / "documents").mkdir(parents=True, exist_ok=True)
    (out / "ground_truth").mkdir(exist_ok=True)
    entries = []
    for i in range(count):
        language = ("ar", "ar", "ar", "bi")[i % 4]
        template = i % POOL_TEMPLATES
        document_type = "PO" if i % 4 == 2 else "INVOICE"
        fmt = ("scan_pdf", "jpg", "png")[i % 3]
        os.environ["DOCFLOW_RENDER_PROFILE"] = "v2" if i % 3 == 1 else "legacy"
        spec = make_spec(POOL_SEED + i, language, template, document_type, stem=f"pool_{i:03d}_{language}_t{template}")
        data, truth = render_document(spec, fmt)
        document = out / "documents" / f"{spec['stem']}{SUFFIX[fmt]}"
        document.write_bytes(data)
        truth_file = out / "ground_truth" / f"{spec['stem']}.json"
        truth_file.write_text(json.dumps(truth, ensure_ascii=False, indent=2), encoding="utf-8")
        entries.append({"id": spec["stem"], "document": f"documents/{document.name}",
                        "ground_truth": f"ground_truth/{truth_file.name}", "format": fmt, "template": template,
                        "profile": os.environ["DOCFLOW_RENDER_PROFILE"],
                        "split": "pool_train" if template <= 4 else "pool_dev"})
    (out / "manifest.json").write_text(json.dumps({"entries": entries}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{count} documents written to {out}:", dict(collections.Counter(e["split"] for e in entries)))


def documents(pool: Path | None) -> list[tuple[str, str, Path, dict]]:
    out = []
    d2 = ROOT / "ai-eval" / "datasets" / "D2"
    for entry in json.loads((d2 / "manifest.json").read_text(encoding="utf-8"))["entries"]:
        if entry["split"] == "test" or entry["format"] == "pdf":       # held-out split; text PDFs need no OCR
            continue
        out.append((entry["id"], entry["split"], d2 / entry["document"],
                    json.loads((d2 / entry["ground_truth"]).read_text(encoding="utf-8"))))
    if pool is not None:
        for entry in json.loads((pool / "manifest.json").read_text(encoding="utf-8"))["entries"]:
            if entry["split"] not in ("pool_train", "pool_dev") or entry["template"] >= POOL_TEMPLATES:
                raise SystemExit(f"{entry['id']}: not a train/dev-template pool document")
            out.append((entry["id"], entry["split"], pool / entry["document"],
                        json.loads((pool / entry["ground_truth"]).read_text(encoding="utf-8"))))
    return out


def evaluate(pool: Path | None, without: list[str]) -> int:
    os.environ["DOCFLOW_ENABLE_LLM"] = "0"
    os.environ["DOCFLOW_EXTRACTION_PROFILE"] = "rules+ranker+calibration"
    from ai import arabic_ocr, ranker
    from ai import text_extraction as te
    from ai.pipeline import process_extracted_text

    te.USE_NUMERAL_MODEL = "numeral" not in without
    te.MERGE_SPLIT_NUMBERS = "merge" not in without
    te.FUSE_LATIN_NUMBERS = "fusion" not in without
    if "pinned-ara" in without:
        arabic_ocr.ARABIC_MODEL = ROOT / "no-such-model" / "ara.traineddata"
    if "two-number-rule" in without:
        ranker._SPACED_AMOUNT = re.compile(r"(?s).*")

    totals: dict[str, list[int]] = {}
    started = time.perf_counter()
    docs = documents(pool)
    for _, split, path, truth in docs:
        result = process_extracted_text(te.extract_document_text(path), truth["document_type"])
        fields = result.extraction.fields if result.extraction else {}
        row = totals.setdefault(split, [0, 0, 0, 0])      # correct, expected, wrong values, wrong at >= 0.80
        for name in HEADER:
            expected, predicted = truth["header"].get(name), getattr(result.header, name)
            confidence = fields[name].confidence if name in fields and fields[name].value is not None else None
            if expected is not None:
                row[1] += 1
                row[0] += predicted is not None and ranker.same_value(name, str(predicted), str(expected))
            wrong = predicted is not None and (expected is None
                                               or not ranker.same_value(name, str(predicted), str(expected)))
            row[2] += wrong
            row[3] += wrong and (confidence or 0.0) >= 0.80
    seconds = time.perf_counter() - started
    print(f"without: {', '.join(without) or '-'}   {len(docs)} documents, {seconds / len(docs):.2f} s per document")
    for split, (correct, expected, wrong, silent) in sorted(totals.items()):
        print(f"  {split:10s} {correct}/{expected} = {correct / expected:.1%}   wrong values {wrong}"
              f"   wrong at confidence >= 0.80: {silent}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build-pool", help="generate the development pool")
    build.add_argument("--out", required=True, type=Path)
    build.add_argument("--count", type=int, default=49)
    run = commands.add_parser("evaluate", help="score the D2 train/dev scans (and the pool)")
    run.add_argument("--pool", type=Path)
    run.add_argument("--without", action="append", choices=PARTS, default=[])
    args = parser.parse_args(argv)
    if args.command == "build-pool":
        build_pool(args.out, args.count)
        return 0
    return evaluate(args.pool, args.without)


if __name__ == "__main__":
    sys.exit(main())
