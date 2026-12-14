"""AI-02-C: the Arabic OCR pass with the REAL Tesseract engine.

Every test is marked ``ocr`` and is skipped, with the reason shown, when
Tesseract or a needed language pack is missing. Only D2 *train*-split
documents are used (never the test split, which is reserved for the
independent held-out evaluation). Nothing here calls Gemini.
"""

import hashlib
import json
from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from ai import arabic_ocr, ocr_engine
from ai.pipeline import process_document
from ai.text_extraction import extract_document_text

ROOT = Path(__file__).resolve().parents[2]
D2 = ROOT / "ai-eval" / "datasets" / "D2"
NUMERAL_MODEL_SHA256 = "144a85dc3a6debd4535779fd11b99c20ecad0d47050528259e79dfb59fc356d8"
# standard tessdata 'ara' 4.00.00alpha:ara:best2int20180322 (docs/ai/arabic.md)
ARABIC_MODEL_SHA256 = "2005976778bbc14fc56a4ea8d43c6080847aeee72fcc2201488f240daca15c5b"


def _languages() -> frozenset:
    try:
        ocr_engine._configure_tesseract()
        return ocr_engine.installed_languages()
    except Exception:   # noqa: BLE001 - any failure means "not installed": the tests skip
        return frozenset()


LANGUAGES = _languages()
needs_ara = pytest.mark.skipif(not {"eng", "ara", "osd"} <= LANGUAGES,
                               reason="needs Tesseract with the eng, ara and osd language packs (docs/ai/arabic.md)")
needs_eng = pytest.mark.skipif("eng" not in LANGUAGES, reason="needs Tesseract with the eng language pack")
pytestmark = pytest.mark.ocr


def train_document(stem: str) -> tuple[Path, dict]:
    if not (D2 / "manifest.json").is_file():
        pytest.skip("D2 is not built (python ai-eval/build_datasets.py)")
    entry = next(e for e in json.loads((D2 / "manifest.json").read_text(encoding="utf-8"))["entries"] if e["id"] == stem)
    assert entry["split"] == "train", "real-engine tests must never read the held-out split"
    truth = json.loads((D2 / entry["ground_truth"]).read_text(encoding="utf-8"))
    return D2 / entry["document"], truth


def read(path: Path, document_type: str) -> dict:
    return process_document(path, document_type).model_dump(mode="json")


def assert_fields(payload: dict, truth: dict, names) -> None:
    meta = payload["extraction"]
    for name in names:
        assert payload["header"][name] == truth["header"][name], name
        assert meta["fields"][name]["method"].startswith("OCR_"), name
        assert meta["fields"][name]["evidence"], name


def test_repository_models_are_shipped_and_pinned():
    model = arabic_ocr.NUMERAL_MODEL
    assert model.is_file(), f"{model} is missing (python ai-eval/train_arnum.py --install)"
    assert hashlib.sha256(model.read_bytes()).hexdigest() == NUMERAL_MODEL_SHA256
    assert model.read_bytes().endswith(b"docflow-arnum:1.0")      # version component (last in the container)
    arabic = arabic_ocr.ARABIC_MODEL
    assert arabic.is_file(), f"{arabic} is missing (ai/models/tessdata/README.md)"
    assert hashlib.sha256(arabic.read_bytes()).hexdigest() == ARABIC_MODEL_SHA256


@needs_ara
def test_scanned_arabic_pdf_reads_arabic_indic_amounts():
    # d2_25 prints every amount in Arabic-Indic digits; without the numeral model
    # none of them was read (subtotal, tax and total were MISSING)
    path, truth = train_document("d2_25_ar_invoice_t4")
    payload = read(path, truth["document_type"])
    assert payload["extraction"]["ocr_languages"][0] == "ara+eng+arnum"
    assert "٣٦٬٩٩٥٫٢٧" in payload["ocr_text"]
    assert_fields(payload, truth, ("number", "subtotal", "tax_amount", "total_amount"))
    assert not any(w.startswith("OCR_LANGUAGE_MISSING") for w in payload["warnings"])


@needs_ara
def test_arabic_jpg_and_png_read_the_same_amounts(tmp_path):
    path, truth = train_document("d2_02_ar_invoice_t1")
    png = tmp_path / "d2_02.png"
    with Image.open(path) as image:
        image.convert("RGB").save(png)           # same pixels, lossless container
    for source in (path, png):
        payload = read(source, truth["document_type"])
        assert payload["extraction"]["ocr_languages"][0] == "ara+eng+arnum", source.suffix
        assert_fields(payload, truth, ("supplier_name", "date", "subtotal", "tax_amount"))


@needs_ara
def test_bilingual_scan_reads_amounts_and_restores_the_dropped_date_digit():
    # d2_34: the ara model read the date as 2026-04-2 (first digit of the last group dropped)
    path, truth = train_document("d2_34_bi_invoice_t3")
    payload = read(path, truth["document_type"])
    assert_fields(payload, truth, ("number", "date", "subtotal", "tax_amount", "total_amount"))

    path, truth = train_document("d2_31_bi_invoice_t0")
    payload = read(path, truth["document_type"])
    assert_fields(payload, truth, ("date", "subtotal", "tax_amount", "discount_amount", "total_amount"))


@needs_ara
def test_without_the_numeral_model_arabic_pages_are_read_with_ara_eng(monkeypatch):
    monkeypatch.setattr(arabic_ocr, "NUMERAL_MODEL", ROOT / "no-such-dir" / "arnum.traineddata")
    monkeypatch.setattr(arabic_ocr, "_TESSDATA_CACHE", {})
    path, _ = train_document("d2_25_ar_invoice_t4")
    page = extract_document_text(path).pages[0]
    assert page.ocr_language == "ara+eng"
    assert page.missing_language is None
    assert any("؀" <= ch <= "ۿ" for ch in page.text)


@needs_ara
def test_missing_ara_model_is_still_reported_and_never_guessed(monkeypatch):
    monkeypatch.setattr(ocr_engine, "installed_languages", lambda: frozenset({"eng", "osd"}))
    path, truth = train_document("d2_25_ar_invoice_t4")
    payload = read(path, truth["document_type"])
    assert "OCR_LANGUAGE_MISSING:ara" in payload["warnings"]
    assert payload["extraction"]["missing_ocr_languages"] == ["ara"]
    assert payload["outcome"] != "SUCCESS"
    assert payload["header"]["supplier_name"] is None


@needs_eng
def test_english_scan_is_never_read_with_the_arabic_models(tmp_path):
    pdf = pymupdf.open()
    page = pdf.new_page()
    for row, line in enumerate(["INVOICE", "Invoice No: INV-AR-7731", "Date: 2026-03-14",
                                "Supplier: Harbor Paper Co", "Subtotal: 1,250.00", "Total: 1,425.00"]):
        page.insert_text((72, 90 + 28 * row), line, fontsize=14)
    png = tmp_path / "english.png"
    page.get_pixmap(dpi=200).save(str(png))
    result = extract_document_text(png).pages[0]
    assert result.ocr_language == "eng"
    assert "INV-AR-7731" in result.text
