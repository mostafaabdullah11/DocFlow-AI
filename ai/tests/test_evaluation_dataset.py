
"""Integrity and end-to-end tests for the synthetic evaluation dataset.

The 21 documents in ai-eval/documents are synthetic evaluation data: 15 PDFs
(searchable and image-only) and 6 standalone PNG/JPG images (3 clear, 3
deliberately degraded). These tests check that the dataset is what it claims
to be (counts, formats, schema, arithmetic, page counts, scans really
image-only) and that the real pipeline reproduces the ground truth where that
is a stable expectation (PDFs and clear images). Degraded images are measured
by the evaluation, not asserted to be perfect; for EVERY document the tests
assert that a wrong result is never an unflagged SUCCESS. OCR documents need
Tesseract and are skipped only when it is not installed.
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
CLEAR_IMAGE_STEMS = {"invoice_png_clear_11", "invoice_jpg_clear_12", "po_png_clear_06"}
DEGRADED_IMAGE_STEMS = {"invoice_jpg_lowq_13", "invoice_png_lowq_14", "po_jpg_lowq_07"}
IMAGE_STEMS = CLEAR_IMAGE_STEMS | DEGRADED_IMAGE_STEMS
OCR_STEMS = SCANNED_STEMS | IMAGE_STEMS
SUPPORTED = {".pdf", ".png", ".jpg", ".jpeg"}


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
            stem in OCR_STEMS and not tesseract_installed(),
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


def document_paths():
    return {
        path.stem: path for path in sorted(DOCUMENTS.iterdir())
        if path.suffix.lower() in SUPPORTED
        and (GROUND_TRUTH / f"{path.stem}.json").is_file()
    }


PATHS = document_paths()
ALL_STEMS = sorted(PATHS)
PDF_STEMS = sorted(stem for stem, path in PATHS.items() if path.suffix == ".pdf")
# Stems whose exact ground truth the pipeline is expected to reproduce.
EXACT_STEMS = sorted(set(PDF_STEMS) | CLEAR_IMAGE_STEMS)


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
            cache[stem] = process_document(PATHS[stem], document_type)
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

def test_dataset_has_twenty_one_document_pairs():
    assert len(ALL_STEMS) == 21
    assert len(ALL_STEMS) >= 15          # AI-01 minimum


def test_original_five_documents_are_still_in_scope():
    assert ORIGINAL_STEMS <= set(ALL_STEMS)


def test_ten_invoices_and_five_purchase_orders(truth):
    types = [data["document_type"] for data in truth.values()]

    assert types.count("INVOICE") == 14      # AI-01 minimum: 10
    assert types.count("PO") == 7            # AI-01 minimum: 5


def test_format_and_quality_coverage(truth):
    """AI-01: searchable and scanned PDFs, JPG and PNG, clear and degraded."""

    suffixes = [PATHS[stem].suffix for stem in ALL_STEMS]

    assert suffixes.count(".pdf") == 15
    assert suffixes.count(".png") == 3
    assert suffixes.count(".jpg") == 3
    assert SCANNED_STEMS < set(PDF_STEMS)
    assert len(set(PDF_STEMS) - SCANNED_STEMS) == 12

    for suffix in (".png", ".jpg"):
        stems = {stem for stem in IMAGE_STEMS if PATHS[stem].suffix == suffix}
        assert stems & CLEAR_IMAGE_STEMS and stems & DEGRADED_IMAGE_STEMS

    image_types = {truth[stem]["document_type"] for stem in IMAGE_STEMS}
    assert image_types == {"INVOICE", "PO"}
    assert all(len(truth[stem]["items"]) >= 2 for stem in IMAGE_STEMS)


def test_at_least_four_distinct_layouts(generator):
    layouts = {fixture.layout for fixture in generator.FIXTURES}
    orders = {fixture.column_order for fixture in generator.FIXTURES}
    wrapped = [fixture.stem for fixture in generator.FIXTURES if fixture.wrap]

    assert layouts == {"text", "stacked", "columns", "dense"}
    assert len(orders) == 3              # description-first, qty-first, price-before-qty
    assert len(wrapped) == 2


def test_every_ground_truth_file_has_a_document():
    for path in GROUND_TRUTH.glob("*.json"):
        if path.stem == "sample_invoice":
            continue  # used by `python -m ai.evaluation` with the root-level sample
        assert path.stem in PATHS, path.name


def test_expected_item_row_totals(truth):
    """The generated fixtures hold 43 rows (25 PDF + 18 image); with the
    original 11 the dataset has 54."""

    rows = {stem: len(data["items"]) for stem, data in truth.items()}

    assert sum(rows[stem] for stem in ORIGINAL_STEMS) == 11
    assert sum(rows[stem] for stem in IMAGE_STEMS) == 18
    assert sum(rows[stem] for stem in rows if stem not in ORIGINAL_STEMS) == 43
    assert sum(rows.values()) == 54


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
        "invoice_png_clear_11": ("INV-PNG-011", "Lotus Office Mart", "2026-11-02", "SAR"),
        "invoice_jpg_clear_12": ("INV-JPG-012", "Harbor Print Studio", "2026-11-03", "GBP"),
        "invoice_jpg_lowq_13": ("INV-LQ-013", "Cedar Hardware Supply", "2026-11-04", "USD"),
        "invoice_png_lowq_14": ("INV-LQ-014", "Delta Lab Instruments", "2026-11-05", "EUR"),
        "po_png_clear_06": ("PO-PNG-006", "Summit Industrial Parts", "2026-11-06", "AED"),
        "po_jpg_lowq_07": ("PO-LQ-007", "Riverside Food Packaging", "2026-11-07", "EGP"),
    }

    for stem, (number, supplier, date, currency) in expected.items():
        header = truth[stem]["header"]

        assert (header["number"], header["supplier_name"], header["date"], header["currency"]) == (
            number, supplier, date, currency,
        )


# ----------------------------------------------------------------------
# PDF properties
# ----------------------------------------------------------------------

@pytest.mark.parametrize("stem", PDF_STEMS)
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


@pytest.mark.parametrize("stem", sorted(set(PDF_STEMS) - SCANNED_STEMS))
def test_text_documents_contain_searchable_text(stem):
    with pymupdf.open(DOCUMENTS / f"{stem}.pdf") as document:
        assert all(len(page.get_text().split()) > 10 for page in document)


@pytest.mark.parametrize("stem", PDF_STEMS)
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
def test_ocr_is_used_exactly_for_scanned_documents_and_images(stem):
    result = extract_document_text(PATHS[stem])

    assert result.used_ocr is (stem in OCR_STEMS)
    assert all(
        page.source == ("ocr" if stem in OCR_STEMS else "embedded")
        for page in result.pages
    )
    expected_format = {".pdf": "PDF", ".png": "PNG", ".jpg": "JPEG"}[PATHS[stem].suffix]
    assert result.format == expected_format


# ----------------------------------------------------------------------
# End-to-end: real pipeline against ground truth
# ----------------------------------------------------------------------

@pytest.mark.parametrize("stem", [needs_ocr(s) for s in EXACT_STEMS])
def test_pipeline_reproduces_ground_truth_header(truth, pipeline_results, stem):
    result = pipeline_results(stem)

    assert result.header.model_dump() == truth[stem]["header"]


@pytest.mark.parametrize("stem", [needs_ocr(s) for s in EXACT_STEMS])
def test_pipeline_reproduces_ground_truth_items(truth, pipeline_results, stem):
    result = pipeline_results(stem)

    assert [item.model_dump() for item in result.items] == truth[stem]["items"]


@pytest.mark.parametrize("stem", [needs_ocr(s) for s in EXACT_STEMS])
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

    assert summary["documents_evaluated"] == 21
    assert summary["documents_skipped"] == 0
    assert summary["documents_failed"] == 0
    assert summary["documents_by_type"] == {"INVOICE": 14, "PO": 7}
    assert summary["line_items"]["expected_rows"] == 54

    fully_correct = {
        record["name"] for record in report["documents"]
        if record["status"] == "EVALUATED"
        and record["header"]["wrong"] == record["header"]["missing"] == 0
        and record["header"]["unexpected"] == 0
        and record["items"]["correct_rows"] == record["items"]["expected_rows"]
        == record["items"]["predicted_rows"]
    }

    assert set(EXACT_STEMS) <= fully_correct
    assert summary["documents_fully_correct"] == len(fully_correct)


@pytest.mark.parametrize("stem", [needs_ocr(s) for s in ALL_STEMS])
def test_a_wrong_result_is_never_an_unflagged_success(truth, pipeline_results, stem):
    """Safety invariant on every document, degraded images included: if any
    header value or row differs from ground truth, the result is not a
    SUCCESS without a review flag."""

    result = pipeline_results(stem)
    exact = (
        result.header.model_dump() == truth[stem]["header"]
        and [item.model_dump() for item in result.items] == truth[stem]["items"]
    )

    if not exact:
        assert result.outcome != Outcome.SUCCESS or result.extraction.review_required


# ----------------------------------------------------------------------
# The generator and its safety rules
# ----------------------------------------------------------------------

def test_existing_fixtures_still_match_the_independent_specification(generator):
    for fixture in generator.FIXTURES:
        pdf_path, json_path = generator._paths(fixture)

        assert generator.validate_spec(fixture) == [], fixture.stem
        assert generator.verify_files(fixture, pdf_path, json_path) == [], fixture.stem


def test_generator_covers_exactly_the_sixteen_generated_documents(generator):
    stems = {fixture.stem for fixture in generator.FIXTURES}

    assert len(generator.FIXTURES) == 16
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
