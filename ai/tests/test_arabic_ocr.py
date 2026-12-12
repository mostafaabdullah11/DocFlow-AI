"""AI-02-C: Arabic-page OCR corrections (ai.arabic_ocr) without the real engine.

The dropped-digit fusion, the in-place text substitution, the Arabic pass of
ai.text_extraction with mocked OCR calls, and the numeral-model folder logic.
Real-engine tests are in test_arabic_ocr_real.py.
"""

from pathlib import Path

from PIL import Image

from ai import arabic_ocr
from ai import text_extraction as te
from ai.arabic_ocr import apply_replacements, fuse_latin_numbers, is_latin_number, strip_marks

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

    assert fuse_latin_numbers(arabic, english) == {1: (f"2026-11-19{RLM}", 96.0)}


def test_fusion_never_changes_anything_else():
    def fused(arabic_word, english_word, english_box=DATE_BOX):
        return fuse_latin_numbers([box(arabic_word, DATE_BOX)], [box(english_word, english_box)])

    assert fused("2026-06-22", "2026-06-22") == {}            # agreement
    assert fused("18/09/2026", "18/09/2026:") == {}           # eng glued the label colon
    assert fused("2026/9786", "2026/9786.") == {}             # eng glued a full stop
    assert fused("5001233", "PO01233") == {}                   # different reading, not a dropped digit
    assert fused("2026-1", "2026-11-19") == {}                 # more than two characters missing
    assert fused("مكتب", "2026") == {}                         # Arabic word
    assert fused("2026-06-2", "lay)") == {}                    # eng reading is not a number
    assert fused("2026-06-2", "2026-06-22", (0.1, 0.5, 0.2, 0.53)) == {}   # other place on the page


def test_replacement_is_substituted_in_the_page_text_in_place():
    words = [("فاتورة", 90.0), ("رقم:", 88.0), (f"INV-1{RLM}", 95.0), (":", 40.0),
             ("التاريخ:", 90.0), (f"2026-06-2{RLM}", 91.0), ("2026-06-2", 91.0)]
    # the page string lacks the noise ':' (clean_ocr_text) and places the marks differently
    text = f"فاتورة رقم: {LRM}INV-1{RLM}\nالتاريخ: {LRM}2026-06-2{RLM}\n2026-06-2"
    out = apply_replacements(text, words, {5: (f"2026-06-22{RLM}", 96.0)})

    assert out == f"فاتورة رقم: {LRM}INV-1{RLM}\nالتاريخ: {LRM}2026-06-22{RLM}\n2026-06-2"
    assert apply_replacements(text, words, {}) == text


def test_unaligned_word_is_left_unchanged():
    words = [("a1", 90.0), ("b2", 90.0)]
    assert apply_replacements("x9 y8", words, {0: ("a12", 90.0)}) == "x9 y8"


def _mock_arabic_page(monkeypatch, arabic_text, arabic_words, arabic_boxes):
    monkeypatch.setattr(te, "_arabic_retry", lambda image, words: ("ara+eng", None))
    monkeypatch.setattr(te.arabic_ocr, "numeral_tessdata_dir", lambda cmd, languages: None)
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
    monkeypatch.setattr(te.arabic_ocr, "numeral_tessdata_dir", lambda cmd, languages: "/tmp/docflow-tessdata-x")
    monkeypatch.setattr(te, "extract_text_from_image", fake_text)
    monkeypatch.setattr(te, "_ocr_words", lambda image, language=None, tessdata_dir="": ((), ()))
    _, language, *_ = te._arabic_pass(Image.new("RGB", (10, 10)), "e", (("e", 10.0),), (box("e", DATE_BOX),))

    assert language == "ara+eng+arnum"
    assert seen == {"language": "ara+eng+arnum", "options": {"tessdata_dir": "/tmp/docflow-tessdata-x"}}

    monkeypatch.setattr(te, "USE_NUMERAL_MODEL", False)
    _, language, *_ = te._arabic_pass(Image.new("RGB", (10, 10)), "e", (("e", 10.0),), (box("e", DATE_BOX),))
    assert language == "ara+eng" and seen["options"] == {}


def test_numeral_folder(tmp_path, monkeypatch):
    system = tmp_path / "tessdata"
    system.mkdir()
    for name in ("ara", "eng"):
        (system / f"{name}.traineddata").write_bytes(name.encode() * 10)
    model = tmp_path / "arnum.traineddata"
    model.write_bytes(b"numeral-model")
    monkeypatch.setenv("TESSDATA_PREFIX", str(system))
    monkeypatch.setattr(arabic_ocr, "NUMERAL_MODEL", model)
    monkeypatch.setattr(arabic_ocr.tempfile, "gettempdir", lambda: str(tmp_path / "tmp"))
    arabic_ocr._TESSDATA_CACHE.clear()

    folder = arabic_ocr.numeral_tessdata_dir("tesseract", ("ara", "eng"))
    assert folder and Path(folder).parent == tmp_path / "tmp"
    assert sorted(p.name for p in Path(folder).iterdir()) == ["ara.traineddata", "arnum.traineddata", "eng.traineddata"]
    assert (Path(folder) / "arnum.traineddata").read_bytes() == b"numeral-model"

    assert arabic_ocr.numeral_tessdata_dir("tesseract", ("ara", "fas")) is None   # language not installed

    (system / "arnum.traineddata").write_bytes(b"numeral-model")                   # installed next to the system models
    arabic_ocr._TESSDATA_CACHE.clear()
    assert arabic_ocr.numeral_tessdata_dir("tesseract", ("ara", "eng")) == ""

    monkeypatch.setattr(arabic_ocr, "NUMERAL_MODEL", tmp_path / "missing.traineddata")
    assert arabic_ocr.numeral_tessdata_dir("tesseract", ("ara", "eng")) is None
    arabic_ocr._TESSDATA_CACHE.clear()


def test_tessdata_option():
    assert arabic_ocr.tessdata_config("") == ""
    assert arabic_ocr.tessdata_config(r"C:\Temp\docflow-tessdata-1", windows=True) == "--tessdata-dir C:/Temp/docflow-tessdata-1"
    assert arabic_ocr.tessdata_config("/tmp/docflow tessdata", windows=False) == "--tessdata-dir '/tmp/docflow tessdata'"
