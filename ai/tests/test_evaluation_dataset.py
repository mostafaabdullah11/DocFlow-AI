
"""Integrity and end-to-end tests for the synthetic evaluation dataset.

The 15 documents in ai-eval/documents are synthetic evaluation data. These
tests check that the dataset is what it claims to be (counts, schema,
arithmetic, page counts, scans really image-only) and that the real pipeline
reproduces the ground truth. Scanned documents need Tesseract and are skipped
only when it is not installed.
"""

import importlib.util
import json
import os
import re
import shutil
import sys
from decimal import Decimal
from pathlib import Path

import pymupdf
import pytest

from ai.batch_evaluation import evaluate_dataset
from ai.evaluation import load_ground_truth
from ai.pipeline import process_document
from ai.schemas import Outcome
from ai.text_extraction import extract_document_text

ROOT = Path(__file__).resolve().parents[2]
DOCUMENTS = ROOT / "ai-eval" / "documents"
GROUND_TRUTH = ROOT / "ai-eval" / "ground_truth"

ORIGINAL_STEMS = {
    "invoice_with_items_01",
    "invoice_scanned_02",
    "invoice_alt_layout_03",
    "po_01",
    "po_two_column_02",
}
SCANNED_STEMS = {"invoice_scanned_02", "invoice_scanned_rotated_07", "po_scanned_05"}
MULTIPAGE_STEMS = {"invoice_multipage_08": 2, "po_multipage_04": 2}


def tesseract_installed():
    return bool(
        os.getenv("TESSERACT_CMD")
        or shutil.which("tesseract")
        or Path(r"C:\Program Files\Tesseract-OCR\tesseract.exe").is_file()
    )


def needs_ocr(stem):
    return pytest.param(
        stem,
        marks=pytest.mark.skipif(
            stem in SCANNED_STEMS and not tesseract_installed(),
            reason="Tesseract OCR is not installed",
        ),
    )


def load_generator():
    spec = importlib.util.spec_from_file_location(
        "generate_dataset", ROOT / "ai-eval" / "generate_dataset.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["generate_dataset"] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def generator():
    return load_generator()


def document_stems():
    return sorted(
        path.stem for path in DOCUMENTS.glob("*.pdf")
        if (GROUND_TRUTH / f"{path.stem}.json").is_file()
    )


ALL_STEMS = document_stems()


@pytest.fixture(scope="module")
def truth():
    return {stem: load_ground_truth(GROUND_TRUTH / f"{stem}.json") for stem in ALL_STEMS}


@pytest.fixture(scope="module")
def pipeline_results(monkeypatch_module):
    cache = {}

    def get(stem):
        if stem not in cache:
            document_type = json.loads(
                (GROUND_TRUTH / f"{stem}.json").read_text(encoding="utf-8")
            )["document_type"]
            cache[stem] = process_document(DOCUMENTS / f"{stem}.pdf", document_type)
        return cache[stem]

    return get


@pytest.fixture(scope="module")
def monkeypatch_module():
    """Module-scoped environment switch: rules only, no Gemini calls."""

    previous = os.environ.get("DOCFLOW_ENABLE_LLM")
    os.environ["DOCFLOW_ENABLE_LLM"] = "0"
    yield
    if previous is None:
        os.environ.pop("DOCFLOW_ENABLE_LLM", None)
    else:
        os.environ["DOCFLOW_ENABLE_LLM"] = previous


# ----------------------------------------------------------------------
# Dataset composition
# ----------------------------------------------------------------------

def test_dataset_has_fifteen_document_pairs():
    assert len(ALL_STEMS) == 15


def test_original_five_documents_are_still_in_scope():
    assert ORIGINAL_STEMS <= set(ALL_STEMS)


def test_ten_invoices_and_five_purchase_orders(truth):
    types = [data["document_type"] for data in truth.values()]

    assert types.count("INVOICE") == 10
    assert types.count("PO") == 5


def test_every_ground_truth_file_has_a_document():
    for path in GROUND_TRUTH.glob("*.json"):
        if path.stem == "sample_invoice":
            continue  # used by `python -m ai.evaluation` with the root-level sample
        assert (DOCUMENTS / f"{path.stem}.pdf").is_file(), path.name


def test_expected_item_row_totals(truth):
    """Ten new fixtures hold 25 rows; with the original 11 the dataset has 36."""

    rows = {stem: len(data["items"]) for stem, data in truth.items()}

    assert sum(rows[stem] for stem in ORIGINAL_STEMS) == 11
    assert sum(rows[stem] for stem in rows if stem not in ORIGINAL_STEMS) == 25
    assert sum(rows.values()) == 36


# ----------------------------------------------------------------------
# Ground-truth quality
# ----------------------------------------------------------------------

@pytest.mark.parametrize("stem", ALL_STEMS)
def test_ground_truth_arithmetic(truth, stem):
    header = truth[stem]["header"]
    items = truth[stem]["items"]

    for item in items:
        assert Decimal(item["quantity"]) * Decimal(item["unit_price"]) == Decimal(item["line_total"])

    assert [item["line_no"] for item in items] == list(range(1, len(items) + 1))
    assert sum(Decimal(item["line_total"]) for item in items) == Decimal(header["subtotal"])

    expected_total = (
        Decimal(header["subtotal"])
        - Decimal(header["discount_amount"] or "0")
        + Decimal(header["tax_amount"] or "0")
    )

    assert expected_total == Decimal(header["total_amount"])


@pytest.mark.parametrize("stem", ALL_STEMS)
def test_ground_truth_formats(truth, stem):
    header = truth[stem]["header"]

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}", header["date"])
    assert re.fullmatch(r"[A-Z]{3}", header["currency"])

    for field in ("subtotal", "tax_amount", "total_amount"):
        assert re.fullmatch(r"\d+\.\d{2}", header[field])

    if header["discount_amount"] is not None:
        assert re.fullmatch(r"\d+\.\d{2}", header["discount_amount"])


def test_new_fixtures_use_the_specified_identifiers(truth):
    expected = {
        "invoice_discount_04": ("INV-DISC-004", "Horizon Office Goods", "2026-10-29", "EUR"),
        "invoice_multiline_05": ("INV-ML-005", "Blue River Trading", "2026-10-16", "USD"),
        "invoice_european_06": ("EU-006", "Euro Parts BV", "2026-10-17", "EUR"),
        "invoice_scanned_rotated_07": ("INV-SCAN-007", "Nile Packaging", "2026-10-18", "EGP"),
        "invoice_multipage_08": ("INV-MP-008", "Metro Supplies", "2026-10-19", "USD"),
        "invoice_noisy_09": ("INV-NOISE-009", "Sigma Works", "2026-10-20", "GBP"),
        "invoice_table_columns_10": ("INV-COLS-010", "Future Labs", "2026-10-21", "USD"),
        "po_discount_03": ("PO-DISC-003", "Apex Industrial", "2026-10-22", "USD"),
        "po_multipage_04": ("PO-MP-004", "Greenfield Systems", "2026-10-23", "EGP"),
        "po_scanned_05": ("PO-SCAN-005", "Al Noor Electronics", "2026-10-24", "AED"),
    }

    for stem, (number, supplier, date, currency) in expected.items():
        header = truth[stem]["header"]

        assert (header["number"], header["supplier_name"], header["date"], header["currency"]) == (
            number, supplier, date, currency,
        )


# ----------------------------------------------------------------------
# PDF properties
# ----------------------------------------------------------------------

@pytest.mark.parametrize("stem", ALL_STEMS)
def test_pdf_opens_and_has_pages(stem):
    with pymupdf.open(DOCUMENTS / f"{stem}.pdf") as document:
        assert document.page_count >= 1
        assert not document.needs_pass


@pytest.mark.parametrize(("stem", "pages"), sorted(MULTIPAGE_STEMS.items()))
def test_multipage_documents_really_have_several_pages(stem, pages):
    with pymupdf.open(DOCUMENTS / f"{stem}.pdf") as document:
        assert document.page_count == pages


@pytest.mark.parametrize("stem", sorted(SCANNED_STEMS))
def test_scanned_documents_contain_no_searchable_text(stem):
    with pymupdf.open(DOCUMENTS / f"{stem}.pdf") as document:
        for page in document:
            assert page.get_text().strip() == ""
            assert page.get_fonts() == []
            assert len(page.get_images()) >= 1


@pytest.mark.parametrize("stem", sorted(set(ALL_STEMS) - SCANNED_STEMS))
def test_text_documents_contain_searchable_text(stem):
    with pymupdf.open(DOCUMENTS / f"{stem}.pdf") as document:
        assert all(len(page.get_text().split()) > 10 for page in document)


@pytest.mark.parametrize("stem", ALL_STEMS)
def test_text_stays_inside_the_page(stem):
    with pymupdf.open(DOCUMENTS / f"{stem}.pdf") as document:
        for page in document:
            for x0, y0, x1, y1, *_ in page.get_text("blocks"):
                assert x0 >= 0 and y0 >= 0
                assert x1 <= page.rect.width and y1 <= page.rect.height


def test_invoice_with_real_table_columns_is_not_one_text_string():
    """Cells of the column-table fixture are separate positioned text objects."""

    with pymupdf.open(DOCUMENTS / "invoice_table_columns_10.pdf") as document:
        words = document[0].get_text("words")

    x_by_text = {w[4]: w[0] for w in words}
    qty_x = x_by_text["Qty"]
    unit_x = x_by_text["Unit"]
    description_x = x_by_text["Description"]

    assert description_x < qty_x < unit_x


# ----------------------------------------------------------------------
# Text extraction path: OCR only where the PDF has no text
# ----------------------------------------------------------------------

@pytest.mark.parametrize("stem", [needs_ocr(s) for s in ALL_STEMS])
def test_ocr_is_used_exactly_for_scanned_documents(stem):
    result = extract_document_text(DOCUMENTS / f"{stem}.pdf")

    assert result.used_ocr is (stem in SCANNED_STEMS)
    assert all(
        page.source == ("ocr" if stem in SCANNED_STEMS else "embedded")
        for page in result.pages
    )


# ----------------------------------------------------------------------
# End-to-end: real pipeline against ground truth
# ----------------------------------------------------------------------

@pytest.mark.parametrize("stem", [needs_ocr(s) for s in ALL_STEMS])
def test_pipeline_reproduces_ground_truth_header(truth, pipeline_results, stem):
    result = pipeline_results(stem)

    assert result.header.model_dump() == truth[stem]["header"]


@pytest.mark.parametrize("stem", [needs_ocr(s) for s in ALL_STEMS])
def test_pipeline_reproduces_ground_truth_items(truth, pipeline_results, stem):
    result = pipeline_results(stem)

    assert [item.model_dump() for item in result.items] == truth[stem]["items"]


@pytest.mark.parametrize("stem", [needs_ocr(s) for s in ALL_STEMS])
def test_pipeline_outcome_is_success_without_conflicts(pipeline_results, stem):
    result = pipeline_results(stem)

    assert result.outcome == Outcome.SUCCESS
    assert not [
        w for w in result.warnings
        if w.startswith(("FIELD_CONFLICT", "LINE_ITEM_CALCULATION", "ITEMS_SUBTOTAL",
                         "HEADER_TOTAL", "HEADER_VALIDATION"))
    ]


@pytest.mark.skipif(not tesseract_installed(), reason="Tesseract OCR is not installed")
def test_batch_evaluation_over_the_whole_dataset(monkeypatch_module):
    report = evaluate_dataset()
    summary = report["summary"]

    assert summary["documents_evaluated"] == 15
    assert summary["documents_skipped"] == 0
    assert summary["documents_failed"] == 0
    assert summary["documents_by_type"] == {"INVOICE": 10, "PO": 5}
    assert summary["documents_fully_correct"] == 15

    assert summary["line_items"]["expected_rows"] == 36
    assert summary["line_items"]["predicted_rows"] == 36
    assert summary["line_items"]["correct_rows"] == 36
    assert summary["line_items"]["field_accuracy"] == 1.0
    assert summary["header"]["accuracy"] == 1.0
    assert summary["header"]["precision"] == 1.0
    assert summary["header"]["recall"] == 1.0


# ----------------------------------------------------------------------
# The generator and its safety rules
# ----------------------------------------------------------------------

def test_existing_fixtures_still_match_the_independent_specification(generator):
    for fixture in generator.FIXTURES:
        pdf_path, json_path = generator._paths(fixture)

        assert generator.validate_spec(fixture) == [], fixture.stem
        assert generator.verify_files(fixture, pdf_path, json_path) == [], fixture.stem


def test_generator_covers_exactly_the_ten_new_documents(generator):
    stems = {fixture.stem for fixture in generator.FIXTURES}

    assert len(generator.FIXTURES) == 10
    assert stems == set(ALL_STEMS) - ORIGINAL_STEMS
    assert stems.isdisjoint(generator.PROTECTED_STEMS)
    assert generator.PROTECTED_STEMS == ORIGINAL_STEMS


def test_generator_refuses_a_fixture_that_collides_with_an_original(generator):
    import dataclasses

    clash = dataclasses.replace(generator.FIXTURES[0], stem="po_01")

    assert any("protected" in problem for problem in generator.validate_spec(clash))


def test_generator_detects_inconsistent_arithmetic(generator):
    import dataclasses

    fixture = generator.FIXTURES[0]
    bad_header = {**fixture.header, "total_amount": "999.00"}
    broken = dataclasses.replace(fixture, header=bad_header)

    assert any("total" in problem for problem in generator.validate_spec(broken))


def test_generator_does_not_overwrite_existing_files_without_force(
    generator, monkeypatch, tmp_path
):
    fixture = generator.FIXTURES[0]
    monkeypatch.setattr(generator, "FIXTURES", (fixture,))
    monkeypatch.setattr(generator, "DOCUMENTS_DIR", tmp_path / "documents")
    monkeypatch.setattr(generator, "GROUND_TRUTH_DIR", tmp_path / "ground_truth")
    (tmp_path / "documents").mkdir()
    (tmp_path / "ground_truth").mkdir()
    sentinel = tmp_path / "documents" / f"{fixture.stem}.pdf"
    sentinel.write_bytes(b"verified document")

    generator.main([])

    assert sentinel.read_bytes() == b"verified document"

    generator.main(["--force"])

    assert sentinel.read_bytes() != b"verified document"
    assert generator.main(["--check"]) == 0


def test_scan_generation_is_deterministic(generator):
    fixture = next(f for f in generator.FIXTURES if f.stem == "invoice_scanned_rotated_07")

    def image_bytes():
        document = generator.render(fixture)
        try:
            xref = document[0].get_images()[0][0]
            return document.extract_image(xref)["image"]
        finally:
            document.close()

    assert image_bytes() == image_bytes()


def test_scanned_fixtures_are_tilted_and_noisy_not_clean(generator):
    """A scan that stayed pixel-perfect would not test preprocessing."""

    for stem, minimum_angle in (("invoice_scanned_rotated_07", 1.0), ("po_scanned_05", 0.5)):
        profile = next(f for f in generator.FIXTURES if f.stem == stem).scan

        assert abs(profile.angle) >= minimum_angle
        assert profile.noise_sigma > 0
        assert profile.seed


# ----------------------------------------------------------------------
# Production code never sees the ground truth
# ----------------------------------------------------------------------

def test_extraction_modules_do_not_reference_ground_truth_or_the_dataset():
    allowed = {"evaluation.py", "batch_evaluation.py", "line_items_evaluation.py"}

    for path in (ROOT / "ai").glob("*.py"):
        if path.name in allowed:
            continue

        source = path.read_text(encoding="utf-8")

        assert "ground_truth" not in source, path.name
        assert "ai-eval" not in source, path.name


def test_extraction_modules_contain_no_dataset_identifiers(truth):
    identifiers = {
        data["header"][key]
        for data in truth.values()
        for key in ("number", "supplier_name")
    }
    modules = [
        "rules_extractor.py", "line_items_extractor.py", "text_extraction.py",
        "pdf_reader.py", "preprocessing.py", "ocr_engine.py", "pipeline.py",
        "hybrid_extractor.py", "hybrid_merge.py", "confidence.py", "arithmetic.py",
        "llm_extractor.py", "llm_cache.py",
    ]

    for name in modules:
        source = (ROOT / "ai" / name).read_text(encoding="utf-8")

        for identifier in identifiers:
            assert identifier not in source, f"{name} mentions {identifier}"
