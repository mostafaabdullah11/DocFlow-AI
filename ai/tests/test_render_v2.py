"""Synthetic-document renderer: committed OFL Arabic font, Arabic pre-shaping, and
reproducibility of the v2 and legacy render profiles (ai-eval/render.py)."""

import hashlib
import json
import sys
import unicodedata
from pathlib import Path

import pymupdf
import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "ai-eval"))

import render  # noqa: E402

FONT_SHA256 = "21d2fa0dc32187333d3a0861361cd8c6e8c0563c8d880ebee2cbd1b8f79a553c"
ARIAL = Path(render.LEGACY_FONTS[0])


def _text(data: bytes) -> str:
    with pymupdf.open(stream=data, filetype="pdf") as doc:
        return unicodedata.normalize("NFKC", "".join(page.get_text() for page in doc))


def test_committed_font_is_the_documented_ofl_font():
    assert hashlib.sha256(render.COMMITTED_FONT.read_bytes()).hexdigest() == FONT_SHA256
    licence = (render.FONT_DIR / "OFL.txt").read_text(encoding="utf-8")
    assert "SIL Open Font License, Version 1.1" in licence and "Google LLC" in licence
    assert FONT_SHA256 in (render.FONT_DIR / "README.md").read_text(encoding="utf-8")
    font = pymupdf.Font(fontfile=str(render.COMMITTED_FONT))
    assert "Naskh" in font.name


def test_render_profile_default_and_validation(monkeypatch):
    monkeypatch.delenv("DOCFLOW_RENDER_PROFILE", raising=False)
    monkeypatch.delenv("DOCFLOW_AR_FONT", raising=False)
    assert render.render_profile() == "v2"
    css, _, font_name = render._arabic_font()
    assert "NotoNaskhArabic-Regular.ttf" in css and font_name.startswith("NotoNaskhArabic")
    monkeypatch.setenv("DOCFLOW_RENDER_PROFILE", "fancy")
    with pytest.raises(ValueError):
        render.render_profile()


@pytest.mark.parametrize("text, expected", [
    ("باب", "ﺑﺎﺏ"),                  # initial, final, isolated
    ("لا", "ﻻ"),                                # mandatory lam-alef ligature, isolated
    ("سلام", "ﺳﻼﻡ"),                  # lam-alef after a joining letter: final form
    ("مـكتب", "ﻣـﻜﺘﺐ"),     # tatweel joins on both sides
    ("A4 ورق", "A4 ﻭﺭﻕ"),             # non-joining waw and reh; Latin untouched
    ("Invoice 2026/15", "Invoice 2026/15"),
])
def test_shape_arabic_contextual_forms(text, expected):
    assert render.shape_arabic(text) == expected


def test_shape_arabic_round_trips_every_renderer_string():
    strings = []

    def walk(value):
        if isinstance(value, str):
            strings.append(value)
        elif isinstance(value, dict):
            for item in value.values():
                walk(item)
        elif isinstance(value, (list, tuple)):
            for item in value:
                walk(item)

    for name in dir(render):
        if name.isupper():
            walk(getattr(render, name))
    arabic = [s for s in strings if any("؀" <= ch <= "ۿ" for ch in s)]
    assert len(arabic) > 50
    for s in arabic:
        assert unicodedata.normalize("NFKC", render.shape_arabic(s)) == unicodedata.normalize("NFKC", s)


@pytest.mark.parametrize("language, template", [("ar", 0), ("bi", 7), ("en", 3)])
def test_v2_render_is_byte_deterministic_with_a_clean_text_layer(monkeypatch, language, template):
    monkeypatch.setenv("DOCFLOW_RENDER_PROFILE", "v2")
    monkeypatch.delenv("DOCFLOW_AR_FONT", raising=False)
    spec = render.make_spec(90_000 + template, language, template, "INVOICE", stem=f"t_{language}_{template}")
    first, truth = render.render_document(spec, "pdf")
    second, _ = render.render_document(render.make_spec(90_000 + template, language, template, "INVOICE",
                                                        stem=f"t_{language}_{template}"), "pdf")
    assert first == second
    assert truth["meta"]["render_profile"] == "v2"
    text = _text(first)
    assert not any(0xE000 <= ord(ch) <= 0xF8FF for ch in text)          # no private-use glyph codes
    assert " ".join(truth["header"]["supplier_name"].split()) in " ".join(text.split())
    if language != "en":
        assert truth["meta"]["font"].startswith("NotoNaskhArabic")


def test_stable_pdf_id_replaces_only_the_trailer_id():
    hex_id = b"trailer<</Size 3/ID[<0A1B><2C3D>]>>"
    literal = b"trailer<</Size 3/ID[(a\\)b)(c)]>>"
    for raw in (hex_id, literal):
        stable = render.stable_pdf_id(raw)
        assert stable.startswith(b"trailer<</Size 3/ID[<") and stable.endswith(b">]>>")
        assert render.without_pdf_id(stable) == render.without_pdf_id(raw) == b"trailer<</Size 3/ID[]>>"
    assert render.stable_pdf_id(b"no id here") == b"no id here"


@pytest.mark.skipif(not ARIAL.is_file(), reason="legacy profile needs the system Arial font")
def test_legacy_profile_reproduces_frozen_d2_document_and_ground_truth(monkeypatch):
    monkeypatch.setenv("DOCFLOW_RENDER_PROFILE", "legacy")
    monkeypatch.delenv("DOCFLOW_AR_FONT", raising=False)
    from build_datasets import DATASETS, d2_plan

    spec, fmt = d2_plan()[0]
    assert fmt == "pdf"
    manifest = json.loads((DATASETS / "D2" / "manifest.json").read_text(encoding="utf-8"))
    entry = next(e for e in manifest["entries"] if e["id"] == spec["stem"])
    data, truth = render.render_document(spec, fmt)
    frozen = (DATASETS / "D2" / entry["document"]).read_bytes()
    assert render.without_pdf_id(data) == render.without_pdf_id(frozen)
    truth["document"] = Path(entry["document"]).name
    truth["split"] = spec["split"]
    text = json.dumps(truth, ensure_ascii=False, indent=2) + "\n"
    assert entry["ground_truth_sha256"] in {hashlib.sha256(text.replace("\n", nl).encode("utf-8")).hexdigest()
                                            for nl in ("\n", "\r\n")}
