# Committed fonts for the synthetic-document renderer

| File | Font | Version | Licence | SHA-256 |
|---|---|---|---|---|
| `NotoNaskhArabic-Regular.ttf` | Noto Naskh Arabic Regular | 2.012 | SIL Open Font License 1.1 (`OFL.txt`) | `21d2fa0dc32187333d3a0861361cd8c6e8c0563c8d880ebee2cbd1b8f79a553c` |

**Attribution.** Noto Naskh Arabic, Copyright 2019-2021 Google LLC. Licensed under the SIL Open Font
License, Version 1.1. The full licence text, with that copyright line, is in [`OFL.txt`](OFL.txt).
The font is redistributed unmodified and under its original name, bundled with software, as OFL
§1–2 permit.

**Source.** The bytes are the Noto Naskh Arabic font that ships inside PyMuPDF (MuPDF 1.28.5),
written out unchanged with `pymupdf.Font(script=6).buffer`. The font's own `name` table carries the
copyright, version and OFL licence string above. No system font and no network download is involved.

## Why this font

`ai-eval/render.py` uses it in the default **`v2`** render profile (`DOCFLOW_RENDER_PROFILE=v2`), so
rendering no longer depends on `C:\Windows\Fonts\arial.ttf`, which cannot be redistributed and does
not exist on Linux CI. Before drawing, the renderer converts Arabic to its presentation forms
(`shape_arabic`). This gives a PDF text layer that maps back to the right letters.

Fonts tried and rejected (text-layer quality on the 30 D2 text PDFs, header accuracy):

| Candidate | Result | Reason rejected |
|---|---|---|
| Arial (legacy, not redistributable) | 178/180 | licence; Windows-only |
| FiraGO (OFL) | about 75% | its `cmap` maps alternates to U+08EF and Arabic digits to the wrong code points |
| Noto Sans Arabic, subsets merged with fontTools | garbled | the merged `cmap` lost the presentation forms |
| Noto Naskh Arabic without pre-shaping | 50.6% | MuPDF's text layer stores unshaped glyph IDs |
| **Noto Naskh Arabic + `shape_arabic` (v2)** | **178/180** | chosen: same accuracy as Arial; 0 private-use characters |

Row descriptions on the same 30 PDFs are 78/88 under both the legacy and v2 profiles, with the same
failures.

## Profiles

- `v2` (default): committed font, pre-shaped Arabic, deterministic PDF `/ID` (`stable_pdf_id`).
  Rendering is byte-identical across runs.
- `legacy`: system Arial as before. It exists only to rebuild the frozen D1/D2 sets and the ranker
  pool exactly. `build_datasets.py` and `train_ranker.py` pin it. The frozen PDFs are reproduced
  apart from MuPDF's random trailer `/ID`; compare them with `render.without_pdf_id`.
