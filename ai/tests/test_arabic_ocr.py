"""AI-02-C: Arabic-page OCR corrections (ai.arabic_ocr) without the real engine.

The dropped-digit fusion, the in-place text substitution, the Arabic pass of
ai.text_extraction with mocked OCR calls, and the numeral-model folder logic.
Real-engine tests are in test_arabic_ocr_real.py.
"""

from pathlib import Path

from PIL import Image

from ai import arabic_ocr
from ai import text_extraction as te
from ai.arabic_ocr import (
    apply_edits,
    fuse_latin_numbers,
    is_arabic_number,
    is_latin_number,
    merge_split_numbers,
    regroup_arabic_amount,
    strip_marks,
)
from ai.ocr_engine import (
    build_confidence_index,
    field_ocr_confidence,
    sequence_ocr_confidence,
)

RLM, LRM = "\u200f", "\u200e"


def box(text, bbox, conf=90.0, line=(1, 1, 1)):
    return {"text": text, "conf": conf, "bbox": bbox, "line": line}


DATE_BOX = (0.70, 0.20, 0.90, 0.23)


def test_strip_marks_and_latin_number():
    assert strip_marks(f"{LRM}2026-06-22{RLM}") == "2026-06-22"
    assert is_latin_number(f"2026-06-2{RLM}")
    assert is_latin_number("INV-2026-1528")
    assert not is_latin_number("INVOICE")                     # no digit
    assert not is_latin_number("٣٦٬٩٩٥٫٢٧")                   # Arabic-Indic: not a Latin number
    assert not is_latin_number("التاريخ:")


def test_dropped_digit_is_restored_from_the_english_reading_of_the_same_box():
    arabic = [box("التاريخ:", (0.1, 0.2, 0.3, 0.23)), box(f"2026-11-9{RLM}", DATE_BOX, conf=91.0)]
    english = [box("lal", (0.1, 0.2, 0.3, 0.23), conf=30.0), box("2026-11-19", DATE_BOX, conf=96.0)]

    assert fuse_latin_numbers(arabic, english) == {1: (f"2026-11-19{RLM}", 96.0, None)}


def test_truncated_reading_with_a_narrower_box_is_still_matched():
    # measured: the Arabic box of '3' covers part of the glyphs of '23' (IoU 0.33)
    arabic = [box("3", (0.41542, 0.23233, 0.42667, 0.24764))]
    english = [box("23", (0.40708, 0.23351, 0.42458, 0.24234), conf=93.0)]
    assert fuse_latin_numbers(arabic, english) == {0: ("23", 93.0, None)}


def test_letters_the_arabic_model_cannot_write_are_taken_from_the_english_reading():
    def fused(arabic_word, english_word):
        return fuse_latin_numbers([box(arabic_word, DATE_BOX)], [box(english_word, DATE_BOX, conf=87.0)])

    assert fused("20-2026-6085", "PO-2026-6085") == {0: ("PO-2026-6085", 87.0, None)}
    assert fused("5001233", "PO01233") == {0: ("PO01233", 87.0, None)}
    assert fused("2026", "2O26") == {}                         # eng misread a zero inside the digits
    assert fused("12-5", "AB-6") == {}                         # digits differ too


def test_one_english_word_never_corrects_two_arabic_words():
    arabic = [box("12", (0.10, 0.2, 0.15, 0.23)), box("34", (0.16, 0.2, 0.21, 0.23))]
    english = [box("1234", (0.10, 0.2, 0.21, 0.23))]
    assert fuse_latin_numbers(arabic, english) == {}


def test_fusion_never_changes_anything_else():
    def fused(arabic_word, english_word, english_box=DATE_BOX):
        return fuse_latin_numbers([box(arabic_word, DATE_BOX)], [box(english_word, english_box)])

    assert fused("2026-06-22", "2026-06-22") == {}            # agreement
    assert fused("18/09/2026", "18/09/2026:") == {}           # eng glued the label colon
    assert fused("2026/9786", "2026/9786.") == {}             # eng glued a full stop
    assert fused("2026-1", "2026-11-19") == {}                 # more than two characters missing
    assert fused("مكتب", "2026") == {}                         # Arabic word
    assert fused("2026-06-2", "lay)") == {}                    # eng reading is not a number
    assert fused("2026-06-2", "2026-06-22", (0.1, 0.5, 0.2, 0.53)) == {}   # other place on the page


def test_fusion_never_raises_the_confidence_of_an_agreeing_reading():
    # measured: both passes read 'INV04353' with confidence 0 (0/O doubt); agreement is not evidence
    arabic = [box(f"INV04353{RLM}", DATE_BOX, conf=0.0)]
    assert fuse_latin_numbers(arabic, [box("INV04353", DATE_BOX, conf=91.0)]) == {}


def _words_and_boxes(*items):
    words = tuple((text, conf) for text, conf, _ in items)
    boxes = tuple(box(text, bbox, conf) for text, conf, bbox in items)
    return words, boxes


def test_edits_are_applied_to_text_words_and_boxes_in_place():
    words, boxes = _words_and_boxes(
        ("فاتورة", 90.0, (0.8, 0.1, 0.9, 0.12)), ("رقم:", 88.0, (0.7, 0.1, 0.78, 0.12)),
        (f"INV-1{RLM}", 95.0, (0.5, 0.1, 0.6, 0.12)), (":", 40.0, (0.45, 0.1, 0.46, 0.12)),
        ("التاريخ:", 90.0, (0.8, 0.2, 0.9, 0.22)), (f"2026-06-2{RLM}", 91.0, DATE_BOX),
        ("2026-06-2", 91.0, (0.1, 0.5, 0.2, 0.52)))
    # the page string lacks the noise ':' (clean_ocr_text) and places the marks differently
    text = f"فاتورة رقم: {LRM}INV-1{RLM}\nالتاريخ: {LRM}2026-06-2{RLM}\n2026-06-2"
    new_text, new_words, new_boxes = apply_edits(text, words, boxes, {5: (f"2026-06-22{RLM}", 96.0, None)})

    assert new_text == f"فاتورة رقم: {LRM}INV-1{RLM}\nالتاريخ: {LRM}2026-06-22{RLM}\n2026-06-2"
    assert new_words[5] == (f"2026-06-22{RLM}", 96.0) and new_words[6] == ("2026-06-2", 91.0)
    assert new_boxes[5]["text"] == f"2026-06-22{RLM}" and new_boxes[5]["bbox"] == DATE_BOX
    assert apply_edits(text, words, boxes, {}) == (text, words, boxes)


def test_unaligned_word_changes_words_but_not_the_string():
    words, boxes = _words_and_boxes(("a1", 90.0, DATE_BOX), ("b2", 90.0, DATE_BOX))
    text, new_words, _ = apply_edits("x9 y8", words, boxes, {0: ("a12", 90.0, None)})
    assert text == "x9 y8" and new_words[0] == ("a12", 90.0)


def test_arabic_number_and_separator_regrouping():
    assert is_arabic_number("٣٦٬٩٩٥٫٢٧") and is_arabic_number(f"{LRM}١٢{RLM}")
    assert not is_arabic_number("١٨/٠٩/٢٠٢٦") and not is_arabic_number("36,995.27") and not is_arabic_number("٫")
    assert regroup_arabic_amount("١٫٨٢٦٫٨٢") == "١٬٨٢٦٫٨٢"          # two decimal separators: only one can be
    assert regroup_arabic_amount("١.٢٣٤,٥٦") == "١٬٢٣٤٫٥٦"          # European grouping, same value
    assert regroup_arabic_amount("١٢٬٣٤٥٬٦٧٨") == "١٢٬٣٤٥٬٦٧٨"      # integer: unchanged
    assert regroup_arabic_amount("١٢٫٥٠") == "١٢٫٥٠"                # one separator: unchanged
    assert regroup_arabic_amount("٢٦٫٬٧٥٣") == "٢٦٫٬٧٥٣"            # empty group: no guess
    assert regroup_arabic_amount("١٢٣٤٫٥٦٫٧٨") == "١٢٣٤٫٥٦٫٧٨"      # first group too long: no guess


def test_split_amount_is_joined_left_to_right():
    # measured: '١١٬٩٥٥٫٧٠' segmented as three words; gaps 0.0-0.9 line heights
    words, boxes = _words_and_boxes(
        ("الضريبة:", 90.0, (0.50, 0.40, 0.60, 0.42)),
        (f"{LRM}١", 70.0, (0.100, 0.40, 0.106, 0.42)),
        ("١٬٩", 60.0, (0.114, 0.40, 0.130, 0.42)),
        (f"٥٥٫٧٠{RLM}", 80.0, (0.138, 0.40, 0.160, 0.42)))
    edits = merge_split_numbers(boxes)

    assert edits == {1: (f"{LRM}١١٬٩٥٥٫٧٠", 60.0, (0.100, 0.40, 0.160, 0.42)),
                     2: ("", 70.0, None), 3: ("", 70.0, None)}
    text, new_words, new_boxes = apply_edits(f"الضريبة: {LRM}١ ١٬٩ ٥٥٫٧٠{RLM}", words, boxes, edits)
    assert text == f"الضريبة: {LRM}١١٬٩٥٥٫٧٠"
    assert [w for w, _ in new_words] == ["الضريبة:", f"{LRM}١١٬٩٥٥٫٧٠"]
    assert new_boxes[1]["bbox"] == (0.100, 0.40, 0.160, 0.42)


def test_separate_numbers_stay_separate():
    # a table row: quantity and unit price are far apart (>= 1.5 line heights measured)
    _, boxes = _words_and_boxes(("٢٠", 90.0, (0.40, 0.5, 0.42, 0.52)), ("١٬٦١٤٫٦٧", 90.0, (0.20, 0.5, 0.30, 0.52)))
    assert merge_split_numbers(boxes) == {}
    # the same gap on another line
    _, boxes = _words_and_boxes(("١", 90.0, (0.10, 0.40, 0.11, 0.42)), ("٢٣", 90.0, (0.115, 0.43, 0.13, 0.45)))
    boxes = (boxes[0], {**boxes[1], "line": (1, 1, 2)})
    assert merge_split_numbers(boxes) == {}


def test_confidence_lookup_ignores_bidi_marks_and_reads_arabic_digits():
    index = build_confidence_index([(f"INVO6316{RLM}", 57.0), ("٣٦٬٩٩٥٫٢٧", 30.0), ("١٨/٠٩/٢٠٢٦", 41.0)])
    assert field_ocr_confidence("INVO6316", index) == 57.0
    assert field_ocr_confidence("36995.27", index) == 30.0
    assert field_ocr_confidence("2026-09-18", index) == 41.0
    assert sequence_ocr_confidence("INVO6316", [(f"{LRM}INVO6316{RLM}", 57.0)]) == 57.0
    # English words are indexed exactly as before
    assert build_confidence_index([("Total:", 90.0), ("1,250.00", 80.0)]) == {
        "Total:": 90.0, "1,250.00": 80.0, "1250.00": 80.0}


def _mock_arabic_page(monkeypatch, arabic_text, arabic_words, arabic_boxes):
    monkeypatch.setattr(te, "_arabic_retry", lambda image, words: ("ara+eng", None))
    monkeypatch.setattr(te.arabic_ocr, "arabic_tessdata_dir", lambda cmd, languages, numeral=True: None)
    monkeypatch.setattr(te, "extract_text_from_image", lambda image, language="eng", **kw: arabic_text)
    monkeypatch.setattr(te, "_ocr_words", lambda image, language=None, tessdata_dir="": (arabic_words, arabic_boxes))


def test_arabic_pass_applies_the_fusion_to_text_words_and_boxes(monkeypatch):
    english_words = (("2026-06-22", 96.0),)
    english_boxes = (box("2026-06-22", DATE_BOX, conf=96.0),)
    arabic_words = (("التاريخ:", 90.0), (f"2026-06-2{RLM}", 91.0))
    arabic_boxes = (box("التاريخ:", (0.1, 0.2, 0.3, 0.23)), box(f"2026-06-2{RLM}", DATE_BOX, conf=91.0))
    _mock_arabic_page(monkeypatch, f"التاريخ: {LRM}2026-06-2{RLM}", arabic_words, arabic_boxes)
    image = Image.new("RGB", (10, 10), "white")

    text, language, words, boxes, missing = te._arabic_pass(image, "lal 2026-06-22", english_words, english_boxes)

    assert text == f"التاريخ: {LRM}2026-06-22{RLM}"
    assert language == "ara+eng" and missing is None
    assert words[1] == (f"2026-06-22{RLM}", 96.0)
    assert boxes[1]["text"] == f"2026-06-22{RLM}" and boxes[1]["conf"] == 96.0
    assert boxes[1]["bbox"] == DATE_BOX                       # evidence location unchanged

    monkeypatch.setattr(te, "FUSE_LATIN_NUMBERS", False)
    monkeypatch.setattr(te, "MERGE_SPLIT_NUMBERS", False)
    text, *_ = te._arabic_pass(image, "lal 2026-06-22", english_words, english_boxes)
    assert text == f"التاريخ: {LRM}2026-06-2{RLM}"


def test_arabic_pass_keeps_the_english_pass_for_latin_pages(monkeypatch):
    monkeypatch.setattr(te, "_arabic_retry", lambda image, words: (None, None))
    words, boxes = (("Total", 95.0),), (box("Total", DATE_BOX),)
    out = te._arabic_pass(Image.new("RGB", (10, 10)), "Total", words, boxes)
    assert out == ("Total", "eng", words, boxes, None)


def test_arabic_pass_adds_the_numeral_model_when_available(monkeypatch):
    seen = {}

    def fake_text(image, language="eng", **kw):
        seen["language"], seen["options"] = language, kw
        return "x"

    monkeypatch.setattr(te, "_arabic_retry", lambda image, words: ("ara+eng", None))
    monkeypatch.setattr(te.arabic_ocr, "arabic_tessdata_dir",
                        lambda cmd, languages, numeral=True: ("/tmp/docflow-tessdata-x", numeral))
    monkeypatch.setattr(te, "extract_text_from_image", fake_text)
    monkeypatch.setattr(te, "_ocr_words", lambda image, language=None, tessdata_dir="": ((), ()))
    _, language, *_ = te._arabic_pass(Image.new("RGB", (10, 10)), "e", (("e", 10.0),), (box("e", DATE_BOX),))

    assert language == "ara+eng+arnum"
    assert seen == {"language": "ara+eng+arnum", "options": {"tessdata_dir": "/tmp/docflow-tessdata-x"}}

    # without the numeral model the pinned Arabic model is still read from the folder
    monkeypatch.setattr(te, "USE_NUMERAL_MODEL", False)
    _, language, *_ = te._arabic_pass(Image.new("RGB", (10, 10)), "e", (("e", 10.0),), (box("e", DATE_BOX),))
    assert language == "ara+eng" and seen["options"] == {"tessdata_dir": "/tmp/docflow-tessdata-x"}

    # no repository model applies: system models, no option
    monkeypatch.setattr(te.arabic_ocr, "arabic_tessdata_dir", lambda cmd, languages, numeral=True: None)
    _, language, *_ = te._arabic_pass(Image.new("RGB", (10, 10)), "e", (("e", 10.0),), (box("e", DATE_BOX),))
    assert language == "ara+eng" and seen["options"] == {}


def test_arabic_tessdata_folder(tmp_path, monkeypatch):
    system = tmp_path / "tessdata"
    system.mkdir()
    for name in ("ara", "eng"):
        (system / f"{name}.traineddata").write_bytes(f"system-{name}".encode())
    repo = tmp_path / "repo"
    repo.mkdir()
    (repo / "ara.traineddata").write_bytes(b"pinned-ara")
    (repo / "arnum.traineddata").write_bytes(b"numeral-model")
    monkeypatch.setenv("TESSDATA_PREFIX", str(system))
    monkeypatch.setattr(arabic_ocr, "ARABIC_MODEL", repo / "ara.traineddata")
    monkeypatch.setattr(arabic_ocr, "NUMERAL_MODEL", repo / "arnum.traineddata")
    monkeypatch.setattr(arabic_ocr.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    monkeypatch.setattr(arabic_ocr, "_TESSDATA_CACHE", {})

    def contents(choice):
        return {p.name: p.read_bytes() for p in Path(choice[0]).iterdir()}

    choice = arabic_ocr.arabic_tessdata_dir("tesseract", ("ara", "eng"))
    assert choice[1] is True and Path(choice[0]).parent == tmp_path / "tmp"
    assert contents(choice) == {"ara.traineddata": b"pinned-ara", "eng.traineddata": b"system-eng",
                                "arnum.traineddata": b"numeral-model"}            # system ara replaced

    choice = arabic_ocr.arabic_tessdata_dir("tesseract", ("ara", "eng"), numeral=False)
    assert choice[1] is False and contents(choice) == {"ara.traineddata": b"pinned-ara", "eng.traineddata": b"system-eng"}

    # Arabic OCR stays unavailable when the system lacks a language (OCR_LANGUAGE_MISSING path unchanged)
    assert arabic_ocr.arabic_tessdata_dir("tesseract", ("ara", "fas")) is None
    (system / "ara.traineddata").unlink()
    arabic_ocr._TESSDATA_CACHE.clear()
    assert arabic_ocr.arabic_tessdata_dir("tesseract", ("ara", "eng")) is None

    # identical copies already in the system folder: no option needed
    (system / "ara.traineddata").write_bytes(b"pinned-ara")
    (system / "arnum.traineddata").write_bytes(b"numeral-model")
    arabic_ocr._TESSDATA_CACHE.clear()
    assert arabic_ocr.arabic_tessdata_dir("tesseract", ("ara", "eng")) == ("", True)

    # no repository model: the system models are used as they are
    monkeypatch.setattr(arabic_ocr, "ARABIC_MODEL", tmp_path / "missing-ara.traineddata")
    monkeypatch.setattr(arabic_ocr, "NUMERAL_MODEL", tmp_path / "missing-arnum.traineddata")
    arabic_ocr._TESSDATA_CACHE.clear()
    assert arabic_ocr.arabic_tessdata_dir("tesseract", ("ara", "eng")) is None


def test_tessdata_option():
    assert arabic_ocr.tessdata_config("") == ""
    assert arabic_ocr.tessdata_config(r"C:\Temp\docflow-tessdata-1", windows=True) == "--tessdata-dir C:/Temp/docflow-tessdata-1"
    assert arabic_ocr.tessdata_config("/tmp/docflow tessdata", windows=False) == "--tessdata-dir '/tmp/docflow tessdata'"


def test_two_numbers_side_by_side_are_not_one_amount():
    # measured on train/dev: the currency marker beside an Arabic total read as digits
    from ai import ranker
    from ai.intelligence.normalize import matching_key, normalize_text
    from ai.layout import Word

    def money(*texts):
        words = [Word(1, t, normalize_text(t), matching_key(t), (0.1 + 0.2 * i, 0.1, 0.25 + 0.2 * i, 0.12), 90.0,
                      (1, 0, 0, 0)) for i, t in enumerate(texts)]
        return ranker._value_of("money", words)

    assert money("٢٠٠٤", "٧٥٬٣٤٣٫١٥") is None                 # not 200475343.15
    assert money("3", "301,746.38") is None                     # space and comma grouping mixed
    assert money("75,343.15", "2004") is None
    assert money("٧٥٬٣٤٣٫١٥") == "75343.15"
    assert money("1", "234.56") == "1234.56"                    # space as thousands separator
    assert money("12", "345") == "12345.00"
    assert money("EGP", "1,234.00") == "1234.00"                # currency code beside the amount
    assert money("1,", "234.56") == "1234.56"                   # OCR split after a separator

