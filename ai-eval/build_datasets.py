"""Build the frozen AI-02 document datasets (AI-02-A).

    python ai-eval/build_datasets.py            # D1 + D2 (documents + ground truth + manifests)
    python ai-eval/build_datasets.py --check    # verify the frozen manifests (SHA-256)

* D1 - 30 English documents (invoices and purchase orders), all ten layout
  templates, text PDFs plus scanned PDFs and phone-style photos.
* D2 - 40 documents: 30 Arabic + 10 bilingual (Arabic/English); 15 of them
  scanned or photographed.

Every document is synthetic (``meta.synthetic = true``) and drawn from a
fixed seed by ``render.make_spec``; ground truth comes from the specification,
never from an extraction run. The split is by layout template (templates
0-4 train, 5-6 dev, 7-9 test) and is recorded per document, so a template
never appears in two splits.

Training and calibration pools (``pool_specs``) use the same generator with
other seeds and only train / dev templates; they are rendered on the fly by
the training scripts and never written here.

D3 (real documents written by team members) cannot be generated: see
docs/ai/datasets.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from render import SUFFIX, make_spec, render_document  # noqa: E402

DATASETS = HERE / "datasets"
GENERATOR_VERSION = "render-1"
# D1/D2 and the ranker pools were frozen with the legacy (system Arial) render profile;
# builders pin it so a rebuild reproduces them. New datasets use the default v2 profile.
FROZEN_RENDER_PROFILE = "legacy"


def d1_plan() -> list[tuple[dict, str]]:
    plan = []
    formats = ["pdf"] * 18 + ["scan_pdf"] * 6 + ["jpg"] * 3 + ["png"] * 3
    for i in range(30):
        template = i % 10
        document_type = "PO" if i % 3 == 2 else "INVOICE"
        spec = make_spec(10_000 + i, "en", template, document_type, stem=f"d1_{i + 1:02d}_{document_type.lower()}_t{template}")
        plan.append((spec, formats[(i * 7) % 30]))
    return plan


def d2_plan() -> list[tuple[dict, str]]:
    plan = []
    raster = {3, 6, 9, 12, 15, 18, 21, 24, 27, 30, 33, 36, 39, 1, 7}   # 15 scanned / photographed
    raster_formats = ["scan_pdf", "jpg", "png"]
    for i in range(40):
        language = "ar" if i < 30 else "bi"
        template = i % 10
        document_type = "PO" if i % 4 == 3 else "INVOICE"
        fmt = raster_formats[i % 3] if i in raster else "pdf"
        spec = make_spec(20_000 + i, language, template, document_type,
                         stem=f"d2_{i + 1:02d}_{language}_{document_type.lower()}_t{template}")
        plan.append((spec, fmt))
    return plan


def pool_specs(kind: str, count: int, seed0: int) -> list[tuple[dict, str]]:
    """Training ('train', templates 0-4) or calibration ('dev', templates 5-6) pool."""

    templates = [0, 1, 2, 3, 4] if kind == "train" else [5, 6]
    out = []
    for i in range(count):
        language = ("en", "en", "ar", "bi")[i % 4]
        template = templates[i % len(templates)]
        document_type = "PO" if i % 3 == 2 else "INVOICE"
        fmt = "png" if language == "en" and i % 6 == 0 else "pdf"
        out.append((make_spec(seed0 + i, language, template, document_type,
                              stem=f"{kind}_{i:04d}_{language}_t{template}"), fmt))
    return out


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(name: str, plan: list[tuple[dict, str]], description: str) -> dict:
    root = DATASETS / name
    (root / "documents").mkdir(parents=True, exist_ok=True)
    (root / "ground_truth").mkdir(parents=True, exist_ok=True)
    entries = []
    for spec, fmt in plan:
        data, truth = render_document(spec, fmt)
        doc_path = root / "documents" / f"{spec['stem']}{SUFFIX[fmt]}"
        doc_path.write_bytes(data)
        truth["document"] = doc_path.name
        truth["split"] = spec["split"]
        gt_path = root / "ground_truth" / f"{spec['stem']}.json"
        gt_path.write_text(json.dumps(truth, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        entries.append({
            "id": spec["stem"], "document": f"documents/{doc_path.name}",
            "ground_truth": f"ground_truth/{gt_path.name}", "format": fmt,
            "language": truth["language"], "document_type": truth["document_type"],
            "template": spec["template"], "split": spec["split"],
            "sha256": sha256(doc_path), "ground_truth_sha256": sha256(gt_path),
        })
    manifest = {
        "dataset": name, "description": description, "generator": GENERATOR_VERSION,
        "synthetic": True, "documents": len(entries),
        "splits": {s: sum(e["split"] == s for e in entries) for s in ("train", "dev", "test")},
        "entries": entries,
    }
    (root / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return manifest


def check(name: str) -> list[str]:
    root = DATASETS / name
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    problems = []
    for entry in manifest["entries"]:
        for key, digest in (("document", "sha256"), ("ground_truth", "ground_truth_sha256")):
            path = root / entry[key]
            if not path.is_file():
                problems.append(f"{name}: missing {entry[key]}")
            elif sha256(path) != entry[digest]:
                problems.append(f"{name}: changed {entry[key]}")
    return problems


def load_dataset(name: str) -> list[dict]:
    """Manifest entries with absolute paths and parsed ground truth."""

    root = DATASETS / name
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    out = []
    for entry in manifest["entries"]:
        truth = json.loads((root / entry["ground_truth"]).read_text(encoding="utf-8"))
        out.append({**entry, "path": root / entry["document"], "truth": truth})
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="verify frozen manifests instead of building")
    args = parser.parse_args()
    if args.check:
        problems = check("D1") + check("D2")
        print("\n".join(problems) or "D1, D2: all files match their manifests")
        return 1 if problems else 0
    os.environ["DOCFLOW_RENDER_PROFILE"] = FROZEN_RENDER_PROFILE
    for name, plan, description in (
        ("D1", d1_plan(), "30 English synthetic invoices/POs, 10 templates, text + scanned + photo"),
        ("D2", d2_plan(), "30 Arabic + 10 bilingual synthetic invoices/POs; 15 scanned or photographed"),
    ):
        manifest = build(name, plan, description)
        print(f"{name}: {manifest['documents']} documents, splits {manifest['splits']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
