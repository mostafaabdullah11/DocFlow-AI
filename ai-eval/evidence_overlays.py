"""Evidence-box overlays for the manual visual check (AI-02 testing requirement, manual part).

Draws the v2 evidence boxes of every extracted header field and row onto page 1 of
20 randomly chosen D1/D2 documents (fixed seed), so a reviewer can check that each
box sits on the value it claims. Offline; reads the frozen datasets only.

    python ai-eval/evidence_overlays.py          # -> ai-eval/results/final/evidence_overlays/*.png
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent))

import fitz  # noqa: E402  (PyMuPDF)
from PIL import Image, ImageDraw  # noqa: E402

from build_datasets import load_dataset  # noqa: E402

OUT = HERE / "results" / "final" / "evidence_overlays"
SEED, COUNT = 2026, 20


def page_image(path: Path) -> Image.Image:
    if path.suffix.lower() == ".pdf":
        with fitz.open(path) as doc:
            pix = doc[0].get_pixmap(dpi=110)
            return Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return Image.open(path).convert("RGB")


def main() -> int:
    from ai.pipeline import process_document

    docs = load_dataset("D1") + load_dataset("D2")
    chosen = random.Random(SEED).sample(docs, COUNT)
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for entry in chosen:
        kind = entry["truth"]["document_type"]
        result = json.loads(process_document(file_path=entry["path"], document_type=kind).model_dump_json())
        ext = result.get("extraction") or {}
        image = page_image(Path(entry["path"]))
        draw = ImageDraw.Draw(image)
        w, h = image.size
        boxes = 0
        for name, detail in (ext.get("fields") or {}).items():
            for ev in detail.get("evidence") or []:
                if ev.get("page") == 1 and ev.get("bbox"):
                    x0, y0, x1, y1 = ev["bbox"]
                    draw.rectangle([x0 * w, y0 * h, x1 * w, y1 * h], outline=(220, 30, 30), width=2)
                    draw.text((x0 * w, max(0, y0 * h - 11)), name, fill=(220, 30, 30))
                    boxes += 1
        for row in ext.get("line_evidence") or []:
            for ev in row.get("evidence") or []:
                if ev.get("page") == 1 and ev.get("bbox"):
                    x0, y0, x1, y1 = ev["bbox"]
                    draw.rectangle([x0 * w, y0 * h, x1 * w, y1 * h], outline=(30, 90, 220), width=1)
                    boxes += 1
        name = f"{entry['id']}.png"
        image.save(OUT / name)
        index.append({"document": entry["id"], "format": entry["format"], "outcome": result.get("outcome"),
                      "boxes_drawn": boxes, "file": name, "reviewer_ok": None})
    (OUT / "index.json").write_text(json.dumps({"seed": SEED, "documents": index,
                                                "how_to_review": "set reviewer_ok to true/false per document"},
                                               indent=1) + "\n", encoding="utf-8")
    print(f"{len(index)} overlays in {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
