"""Contract v2 extraction (AI-02-A..E, K): layout, Arabic reading order, ranker,
table reader, calibration, profiles, backward compatibility and determinism.

Runs on the frozen D1/D2 text-layer PDFs (no OCR needed) and on hand-built
word boxes. The v1 contract keys are asserted unchanged."""

import json
from pathlib import Path

import numpy as np
import pytest

from ai import calibration, extraction_v2, lexicon, mlcore, ranker, table_items
from ai.layout import Word, display_text, iou, kind_of, locate, locate_row, page_layouts, reading_order, union
from ai.pipeline import process_document
from ai.schemas import CONTRACT_VERSION, REASON_CODES, LineItem
from ai.text_extraction import extract_document_text

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "ai-eval" / "datasets"
EN_PDF = DATA / "D1" / "documents" / "d1_01_invoice_t0.pdf"
AR_PDF = DATA / "D2" / "documents" / "d2_01_ar_invoice_t0.pdf"
BI_PO = DATA / "D2" / "documents" / "d2_32_bi_po_t1.pdf"
V1_KEYS = {"document_type", "header", "items", "field_confidence", "ocr_text", "outcome", "warnings", "extraction"}

needs_data = pytest.mark.skipif(not (EN_PDF.is_file() and AR_PDF.is_file()), reason="D1/D2 not built")


def truth(path: Path) -> dict:
    return json.loads((path.parent.parent / "ground_truth" / f"{path.stem}.json").read_text(encoding="utf-8"))


def word(text, x0, x1, y=0.1, page=1, line=(0, 0, 0)):
    from ai.intelligence.normalize import matching_key, normalize_text
    return Word(page, text, normalize_text(text), matching_key(text), (x0, y, x1, y + 0.01), None, (page, *line))


# --------------------------------------------------------------------------- layout primitives

def test_union_iou_kind_display():
    assert union([]) == (0.0, 0.0, 0.0, 0.0)
    assert union([(0, 0, 1, 1), (0.5, 0.5, 2, 2)]) == (0, 0, 2, 2)
    assert iou((0, 0, 1, 1), (0, 0, 1, 1)) == 1.0
    assert iou((0, 0, 1, 1), (2, 2, 3, 3)) == 0.0
    assert iou((0, 0, 0, 0), (0, 0, 0, 0)) == 0.0
    assert [kind_of(f) for f in ("total_amount", "date", "number", "supplier_name")] == ["money", "date", "number", "text"]
    assert display_text(["INV–001", "‏رقم"]) == "INV-001 رقم"


def test_reading_order_rtl_keeps_latin_runs_left_to_right():
    words = [word("ABC", 0.1, 0.2), word("123", 0.25, 0.3), word("المورد", 0.6, 0.7), word("اسم", 0.75, 0.8)]
    ordered, rtl = reading_order(words, rtl_page=True)
    assert rtl and [w.text for w in ordered] == ["اسم", "المورد", "ABC", "123"]
    ordered, rtl = reading_order(list(reversed(words[:2])), rtl_page=False)
    assert not rtl and [w.text for w in ordered] == ["ABC", "123"]


@needs_data
def test_arabic_pdf_words_and_lines_in_logical_order():
    layouts = page_layouts(extract_document_text(AR_PDF))
    assert layouts and layouts[0].source == "embedded"
    texts = [line.text for line in layouts[0].lines]
    gt = truth(AR_PDF)
    assert any(gt["header"]["supplier_name"] in t for t in texts)
    assert any(gt["header"]["number"] in t for t in texts)
    assert any(line.rtl for line in layouts[0].lines)


@needs_data
def test_locate_and_locate_row():
    layouts = page_layouts(extract_document_text(EN_PDF))
    gt = truth(EN_PDF)
    ev = locate(gt["header"]["total_amount"], layouts, "total_amount")
    assert ev is not None and ev.page == 1 and 0 <= ev.bbox[0] < ev.bbox[2] <= 1
    assert locate(None, layouts, "number") is None and locate("x", [], "number") is None
    assert locate("NOT-PRINTED-777", layouts, "number") is None
    item = gt["items"][0]
    row = locate_row(LineItem(line_no=1, description=item["description"], quantity=item["quantity"],
                              unit_price=item["unit_price"], line_total=item["line_total"]), layouts)
    assert row is not None and item["line_total"].split(".")[0][:2] in row.text.replace(",", "")
    assert locate_row(LineItem(line_no=1), layouts) is None


# --------------------------------------------------------------------------- table reader

@needs_data
def test_table_reader_reads_arabic_rows():
    layouts = page_layouts(extract_document_text(AR_PDF))
    rows = table_items.extract_rows(layouts)
    gt = truth(AR_PDF)["items"]
    assert len(rows) == len(gt)
    assert [r.line_total for r in rows] == [i["line_total"] for i in gt]
    assert [r.description for r in rows] == [i["description"] for i in gt]
    header = table_items.find_header(layouts[0])
    assert header is not None and {"description", "line_total"} <= set(header[1])


# --------------------------------------------------------------------------- ranker

def test_same_value_and_chunks():
    assert ranker.same_value("total_amount", "1,250.50", "1250.5")
    assert ranker.same_value("number", "inv-001", "INV 001")
    assert not ranker.same_value("date", "2026-01-01", None)
    assert ranker.same_value("supplier_name", "ABC Co.", "abc co")
    line = type("L", (), {"words": [word("Total", 0.1, 0.15), word("500", 0.16, 0.2), word("EGP", 0.6, 0.65)],
                          "rtl": False})()
    assert ranker.chunks(line) == [[0, 1], [2]]


def _page(*lines):
    from ai.layout import Line, PageLayout
    built = [Line(1, words) for words in lines]
    return [PageLayout(1, "embedded", [w for line in built for w in line.words], built)]


def test_identifier_candidates_reject_bare_years_fragments_and_dates():
    # A bare year, a fragment ending in a separator and the pieces of a date are not document numbers.
    assert ranker._value_of("id", [word("2026", 0.1, 0.2)]) is None
    assert ranker._value_of("id", [word("09-", 0.1, 0.2)]) is None
    assert ranker._value_of("id", [word("PO04389", 0.1, 0.2)]) == "PO04389"
    assert ranker._value_of("id", [word("2026/5191", 0.1, 0.2)]) == "2026/5191"
    layouts = _page([word("03-09-2026", 0.1, 0.2, y=0.05)],
                    [word("PO04389", 0.7, 0.8, y=0.1)])
    numbers = [c.value for c in ranker.generate(layouts)["number"]]
    assert numbers == ["PO04389"]


def test_label_words_are_never_supplier_candidates():
    assert ranker.is_label_only([word("رقم", 0.1, 0.2)])
    assert ranker.is_label_only([word("Invoice", 0.1, 0.2), word("No", 0.21, 0.25)])
    assert not ranker.is_label_only([word("Acme", 0.1, 0.2), word("Trading", 0.21, 0.3)])
    layouts = _page([word(":رقم", 0.8, 0.9, y=0.05)], [word("Acme", 0.1, 0.2, y=0.1), word("Trading", 0.21, 0.3, y=0.1)])
    suppliers = [c.value for c in ranker.generate(layouts)["supplier_name"]]
    assert suppliers == ["Acme Trading"]


def test_contradiction_caps_survive_calibration():
    from ai.schemas import Header
    curves = calibration.load_curves()
    if not curves.get("money"):
        pytest.skip("no money calibration curve")
    text_result = type("T", (), {"text": "Total 107.00", "pages": []})()
    state = extraction_v2.V2State(profile="rules+ranker+calibration", document_type="INVOICE")
    header = Header(total_amount="107.00")
    scores = {"header.total_amount": 0.4}
    clean = extraction_v2.describe(text_result, header, [], scores, {}, [], state)["fields"]["total_amount"]
    expected, _ = calibration.calibrate("header.total_amount", 0.4, curves)
    assert clean["confidence"] == expected
    flagged = extraction_v2.describe(text_result, header, [], scores, {}, ["HEADER_TOTAL_MISMATCH"],
                                     state)["fields"]["total_amount"]
    assert "ARITHMETIC_MISMATCH" in flagged["reasons"]
    assert flagged["confidence"] <= flagged["raw_confidence"] == 0.4


@needs_data
def test_ranker_ranks_ground_truth_on_test_template():
    path = DATA / "D2" / "documents" / "d2_03_ar_invoice_t2.pdf"
    layouts = page_layouts(extract_document_text(path))
    ranked = ranker.rank(layouts, {}, None, "INVOICE")
    gt = truth(path)["header"]
    for name in ("number", "date", "total_amount", "currency"):
        assert ranker.same_value(name, ranked[name].value, gt[name]), name
        assert 0.0 <= ranked[name].probability <= 1.0
    reasons = ranker.reasons_from(ranked["total_amount"])
    assert reasons and all(r.isupper() for r in reasons)
    assert set(ranker.model_metadata()) >= {"margin"}
    assert len(ranker.load_models()) == len(ranker.FIELDS)


# --------------------------------------------------------------------------- calibration

def test_calibration_families_and_monotonic():
    assert calibration.family_of("header.total_amount") == "money"
    assert calibration.family_of("items.3.quantity") == "quantity"
    assert calibration.family_of("po_reference") == "identifier"
    assert calibration.family_of("whatever") == "text"
    assert calibration.calibrate("header.date", 0.7, curves={}) == (0.7, False)
    values = [calibration.calibrate("header.total_amount", r)[0] for r in (0.1, 0.5, 0.8, 0.95)]
    assert values == sorted(values) and all(0 <= v <= 1 for v in values)
    assert calibration.calibrate("header.total_amount", 0.8)[1] is True


def test_mlcore_models_roundtrip(tmp_path):
    rng = np.random.default_rng(0)
    X = rng.normal(size=(200, 2))
    y = (X[:, 0] + 0.5 * X[:, 1] > 0).astype(float)
    m = mlcore.LogisticModel(["a", "b"]).fit(X, y)
    acc = ((m.predict_proba(X) >= 0.5) == y).mean()
    assert acc > 0.9 and len(m.contributions(X[0])) == 2
    mlcore.save_json(m.to_dict(), tmp_path / "m.json")
    again = mlcore.LogisticModel.from_dict(mlcore.load_json(tmp_path / "m.json"))
    assert np.allclose(again.predict_proba(X), m.predict_proba(X), atol=1e-4)
    sm = mlcore.SoftmaxModel(["pay", "inv"], mlcore.HashingTfidf(dim=256, ngram_min=2, ngram_max=3))
    sm.fit(["payment sent", "we paid", "invoice attached", "our invoice"] * 3, ["pay", "pay", "inv", "inv"] * 3,
           iterations=200)
    assert sm.predict_proba(["paid"]).argmax() == 0
    assert mlcore.SoftmaxModel.from_dict(sm.to_dict()).predict_proba(["invoice"]).argmax() == 1
    with pytest.raises(ValueError):
        mlcore.SoftmaxModel.from_dict({"schema_version": 99})
    assert mlcore.stable_hash("x") == mlcore.stable_hash("x")


def test_mlcore_metrics():
    curve = mlcore.isotonic_fit([0.1, 0.4, 0.6, 0.9], [0, 0, 1, 1])
    assert mlcore.isotonic_apply(curve, 0.05) <= mlcore.isotonic_apply(curve, 0.95)
    assert mlcore.expected_calibration_error([1.0, 0.0], [1, 0]) == 0.0
    bins = mlcore.reliability_bins([0.05, 0.95], [0, 1], bins=2)
    assert [b["count"] for b in bins] == [1, 1] and bins[1]["mean_score"] == 0.95
    lo, hi = mlcore.bootstrap_ci([1, 0, 1, 1])
    assert 0 <= lo <= hi <= 1
    assert mlcore.mcnemar([1, 0, 1], [1, 1, 1])["b_only"] == 1
    f1 = mlcore.macro_f1(["a", "b"], ["a", "a"], ["a", "b"])
    assert 0 < f1["macro_f1"] < 1
    assert mlcore.confusion(["a", "b"], ["a", "a"], ["a", "b"]) == [[1, 0], [1, 0]]


def test_lexicon_bilingual_and_extended():
    assert {lang for _, lang in lexicon.field_labels("total_amount")} == {"en", "ar"}
    assert {lang for _, lang in lexicon.column_labels("description")} == {"en", "ar"}
    assert lexicon.title_labels("INVOICE")
    assert "llc" in lexicon.legal_suffixes() or "ltd" in lexicon.legal_suffixes()
    assert lexicon.distractor_labels()
    for language in lexicon.LANGUAGES:
        data = lexicon.load(language)
        assert {"po_number", "invoice_number", "payment_terms"} <= set(data["extended_fields"])


# --------------------------------------------------------------------------- pipeline / contract v2

@needs_data
def test_contract_v2_backward_compatible_and_flat_view():
    result = process_document(EN_PDF, "INVOICE")
    payload = result.model_dump(mode="json")
    assert set(payload) == V1_KEYS                                  # v1 top level frozen
    meta = payload["extraction"]
    assert meta["contract_version"] == CONTRACT_VERSION == 2
    assert meta["language"] == "en" and meta["extraction_profile"] == extraction_v2.DEFAULT_PROFILE
    gt = truth(EN_PDF)["header"]
    for name, value in gt.items():
        detail = meta["fields"][name]
        assert ranker.same_value(name, detail["value"], value) or (value is None and detail["value"] is None), name
        if detail["value"] is not None:
            assert detail["evidence"] and detail["reasons"] and 0 <= detail["confidence"] <= 1
            assert detail["method"].startswith(("PDF_TEXT", "OCR", "LLM"))
        else:
            assert detail["reasons"] == ["MISSING"]
    for name, score in payload["field_confidence"].items():
        assert 0 <= score <= 1
    flat = extraction_v2.to_contract_v2(result)
    assert flat["contract_version"] == 2 and flat["fields"] == meta["fields"]
    assert len(flat["line_items"]) == len(payload["items"]) and "evidence" in flat["line_items"][0]


@needs_data
def test_po_document_never_reports_its_own_number_as_po_reference():
    meta = process_document(BI_PO, "PO").model_dump(mode="json")["extraction"]
    assert meta["fields"]["po_reference"]["value"] is None


@needs_data
@pytest.mark.parametrize("profile", extraction_v2.PROFILES)
def test_profiles(monkeypatch, profile):
    monkeypatch.setenv("DOCFLOW_EXTRACTION_PROFILE", profile)
    assert extraction_v2.active_profile() == profile
    payload = process_document(AR_PDF, "INVOICE").model_dump(mode="json")
    assert set(payload) == V1_KEYS
    assert payload["extraction"]["extraction_profile"] == profile
    gt = truth(AR_PDF)
    if profile == "rules":
        assert "LINE_ITEMS_FROM_TABLE_LAYOUT" not in payload["warnings"]
    else:
        assert len(payload["items"]) == len(gt["items"])
    if profile.startswith("rules+ranker"):
        assert ranker.same_value("total_amount", payload["header"]["total_amount"], gt["header"]["total_amount"])


def test_unknown_profile_falls_back(monkeypatch):
    monkeypatch.setenv("DOCFLOW_EXTRACTION_PROFILE", "magic")
    assert extraction_v2.active_profile() == extraction_v2.DEFAULT_PROFILE


@needs_data
def test_extraction_is_deterministic():
    def run():
        payload = process_document(AR_PDF, "INVOICE").model_dump(mode="json")
        for source in ("rules", "gemini"):                     # wall-clock timing is the only variable part
            payload["extraction"].get(source, {}).pop("latency_ms", None)
        return payload

    assert run() == run()


def test_ocr_worker_bounds(monkeypatch):
    from ai import text_extraction as te
    monkeypatch.delenv("DOCFLOW_OCR_WORKERS", raising=False)
    assert te._ocr_workers(10) == te.OCR_WORKERS_DEFAULT
    assert te._ocr_workers(1) == 1
    monkeypatch.setenv("DOCFLOW_OCR_WORKERS", "64")
    assert te._ocr_workers(100) == 8
    monkeypatch.setenv("DOCFLOW_OCR_WORKERS", "nonsense")
    assert te._ocr_workers(10) == te.OCR_WORKERS_DEFAULT


@needs_data
def test_every_reason_is_in_the_closed_list():
    docs = sorted((DATA / "D1" / "documents").glob("*.pdf"))[:6] + sorted((DATA / "D2" / "documents").glob("*.pdf"))[:6]
    seen = set()
    for path in docs:
        kind = "PO" if "_po_" in path.name else "INVOICE"
        meta = process_document(path, kind).model_dump(mode="json")["extraction"]
        for detail in meta["fields"].values():
            seen.update(detail["reasons"])
            for ev in detail["evidence"]:
                assert 0 <= ev["bbox"][0] <= ev["bbox"][2] <= 1 and 0 <= ev["bbox"][1] <= ev["bbox"][3] <= 1
        for line in meta["line_evidence"]:
            seen.update(line["reasons"])
    assert seen and seen <= set(REASON_CODES), seen - set(REASON_CODES)


AR_SCAN = DATA / "D2" / "documents" / "d2_22_ar_invoice_t1.pdf"


def _ocr_state():
    from ai import ocr_engine
    try:
        ocr_engine._configure_tesseract()
        return ocr_engine.installed_languages()
    except Exception:
        return frozenset()


@pytest.mark.ocr
@pytest.mark.skipif(not AR_SCAN.is_file() or "eng" not in _ocr_state() or "ara" in _ocr_state(),
                    reason="needs Tesseract with eng and WITHOUT ara (the missing-model path)")
def test_arabic_scan_without_ara_reports_missing_language_and_never_guesses_text():
    payload = process_document(AR_SCAN, "INVOICE").model_dump(mode="json")
    assert "OCR_LANGUAGE_MISSING:ara" in payload["warnings"]
    assert payload["outcome"] != "SUCCESS"
    assert payload["extraction"]["missing_ocr_languages"] == ["ara"]
    assert payload["header"]["supplier_name"] is None
    assert payload["extraction"]["fields"]["supplier_name"]["reasons"] == ["MISSING"]
    assert "INCOMPLETE_TEXT" in payload["extraction"]["review_reasons"]


@pytest.mark.ocr
@pytest.mark.skipif(not AR_SCAN.is_file() or not {"eng", "ara"} <= _ocr_state(),
                    reason="needs Tesseract with the eng and ara language packs (docs/ai/arabic.md)")
def test_arabic_scan_with_ara_reads_arabic_header():
    # Positive path of the missing-model test above: with 'ara' installed the same
    # scanned page is read as Arabic and the header matches its ground truth.
    payload = process_document(AR_SCAN, "INVOICE").model_dump(mode="json")
    meta = payload["extraction"]
    truth = json.loads((DATA / "D2" / "ground_truth" / f"{AR_SCAN.stem}.json").read_text(encoding="utf-8"))["header"]
    assert meta["missing_ocr_languages"] == []
    assert not any(w.startswith("OCR_LANGUAGE_MISSING") for w in payload["warnings"])
    assert meta["ocr_languages"] and "ara" in meta["ocr_languages"][0].split("+")
    assert meta["language"] == "ar"
    assert any("؀" <= ch <= "ۿ" for ch in payload["ocr_text"])
    for name in ("number", "supplier_name", "date", "total_amount"):
        assert payload["header"][name] == truth[name], name
        assert meta["fields"][name]["method"].startswith("OCR_")
        assert meta["fields"][name]["evidence"], name


def test_label_above_across_columns_only_for_pure_label_rows():
    # Bilingual forms put the Arabic label at the right and the value on the next line at the left
    # (d2_35). Accepted only when the row above is nothing but labels and the value stands alone.
    def label_above(top, bottom):
        layouts = _page(top, bottom)
        cands = ranker.generate(layouts)
        ctx = ranker._context(layouts, {}, None, "INVOICE", cands)
        return [(c.value, ranker.featurize(c, ctx)["label_above"]) for c in cands["date"]]

    label = [word("تاريخ", 0.8, 0.85, y=0.05), word("الفاتورة", 0.86, 0.95, y=0.05)]
    value = [word("2026-12-20", 0.1, 0.2, y=0.07)]
    assert label_above(label, value) == [("2026-12-20", 1.0)]
    assert label_above([word("Acme", 0.3, 0.4, y=0.05)] + label, value) == [("2026-12-20", 0.0)]
    assert label_above(label, value + [word("Cairo", 0.5, 0.6, y=0.07)]) == [("2026-12-20", 0.0)]
    assert label_above(label, [word("2026-12-20", 0.8, 0.9, y=0.07)]) == [("2026-12-20", 1.0)]   # same column
    hits = ranker.label_hits(_page(label)[0].lines[0])
    assert ranker._label_only(_page(label)[0].lines[0], hits)


def test_text_layer_values_report_text_layer_not_ocr_confidence():
    # values read from a PDF text layer must not be explained by OCR word confidence
    layouts = _page([word("Invoice", 0.1, 0.2, y=0.05), word("No", 0.21, 0.25, y=0.05), word("INV-77", 0.3, 0.4, y=0.05)],
                    [word("Total", 0.1, 0.2, y=0.08), word("1,500.00", 0.3, 0.4, y=0.08)])
    ranked = ranker.rank(layouts, {}, None, "INVOICE")
    assert ranked
    for field_ranked in ranked.values():
        assert field_ranked.features.get("text_layer")
        assert "OCR_WORD_CONF_HIGH" not in ranker.reasons_from(field_ranked)
    assert any("TEXT_LAYER" in ranker.reasons_from(r) for r in ranked.values())   # the path is exercised


def test_table_reader_rank_assigns_numbers_when_header_and_cells_align_differently():
    """Left-aligned 'Qty' / 'Price' headers over right-aligned cells: the quantity is nearer the
    Price header. One number per numeric column -> assigned left to right (the D2 template-7 case,
    rebuilt here with made-up positions and values)."""

    header = [word("Description", 0.10, 0.20, y=0.30), word("Qty", 0.48, 0.51, y=0.30),
              word("Price", 0.58, 0.61, y=0.30), word("Total", 0.86, 0.90, y=0.30)]
    row = [word("Desk", 0.10, 0.15, y=0.33), word("lamp", 0.16, 0.21, y=0.33), word("3", 0.555, 0.565, y=0.33),
           word("120.00", 0.68, 0.73, y=0.33), word("360.00", 0.86, 0.90, y=0.33)]
    rows = table_items.extract_rows(_page(header, row))
    assert len(rows) == 1
    assert (rows[0].description, rows[0].quantity, rows[0].unit_price, rows[0].line_total) == (
        "Desk lamp", "3", "120.00", "360.00")


def test_table_reader_keeps_nearest_centre_without_collision():
    header = [word("Description", 0.10, 0.20, y=0.30), word("Qty", 0.48, 0.51, y=0.30),
              word("Total", 0.86, 0.90, y=0.30)]
    row = [word("Desk", 0.10, 0.15, y=0.33), word("2", 0.49, 0.50, y=0.33), word("80.00", 0.86, 0.90, y=0.33)]
    rows = table_items.extract_rows(_page(header, row))
    assert (rows[0].quantity, rows[0].unit_price, rows[0].line_total) == ("2", None, "80.00")
