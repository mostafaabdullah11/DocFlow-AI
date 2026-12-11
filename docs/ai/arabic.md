# Arabic and Bilingual Documents (AI-02-C)

**Owner:** M2. Covers text normalization, reading order, OCR language selection, the Arabic lexicon, Arabic tables, and what is still blocked.

## Pipeline for an Arabic page

1. **Text layer** (text PDFs): PyMuPDF characters are grouped into words by `ai/text_extraction._pdf_word_boxes`. Characters are sorted by x centre and split on gaps wider than 0.15 × font size. Arabic words are ordered right-to-left. This is needed because PyMuPDF's own word split merges adjacent Arabic words and stores some in visual order.
2. **Reading order** (`ai/layout.reading_order`): a page is RTL when it has more Arabic words than Latin ones. On an RTL line the words are read right-to-left, but every run of Latin or number tokens keeps its left-to-right order (bidi runs). So `PO-2026-17` and `1,250.00` are never reversed.
3. **Visual-order repair**: a word stored reversed (`مقر` for `رقم`) is flipped back when only the reversed form is a known label word (`ai/layout._unreverse`). Whole lines are repaired by `normalize.fix_visual_order`.
4. **Normalization** (`ai/intelligence/normalize.py`, shared by every feature):
   * NFKC (presentation forms → base letters), bidi control characters removed, tatweel and diacritics removed;
   * Arabic-Indic `٠–٩` and Eastern Arabic-Indic `۰–۹` digits → ASCII; Arabic decimal `٫` → `.`, thousands `٬` → `,`, Arabic comma `،` → `,`;
   * matching keys only (never displayed values): alef forms → `ا`, `ى` → `ي`, `ة` → `ه`, `ؤ` → `و`, `ئ` → `ي`.
   * The displayed evidence text keeps the digits as printed (`display_text`). A converted value carries the reason `VALUE_NORMALIZED_DIGITS`.
5. **Labels**: `ai/lexicon/ar.json` holds header-field labels (e.g. فاتورة ضريبية، رقم الفاتورة، التاريخ، المورد، الإجمالي الفرعي، ضريبة القيمة المضافة، الخصم، الإجمالي، رقم أمر الشراء), column labels (البيان، الوصف، الكمية، سعر الوحدة، الإجمالي، الوحدة، الكود), distractors (العميل، تاريخ الاستحقاق، الرقم الضريبي) and 20 extended fields. The English lexicon mirrors it.
6. **Values**: Arabic month names (يناير … ديسمبر, the Levantine names, and spelling variants), numeric dates, and currency markers (ج.م، جنيه، ر.س، ريال، د.إ، درهم، دولار، $، €، £ and the ISO codes).
7. **RTL layout**: on an RTL line an Arabic label is usually to the **right** of its value. The ranker computes "label before" in reading order and has an `rtl_line` feature (reason `RTL_LAYOUT`).
8. **Arabic tables** (`ai/table_items.py`): a header row is found by column labels in either language. Rows are cut by the header's column positions, numbers are normalized, rows stop at summary labels (الإجمالي الفرعي، Subtotal), and each row is checked for quantity × price = total.

## OCR language selection

`ai/ocr_engine.ocr_languages_for(text_hint)`: Latin or unknown → `eng`. Arabic → `ara+eng` when the `ara` model is installed, otherwise `eng`, with `missing_ocr_languages = ["ara"]` recorded in `extraction` and in the v2 sample `ar_scan.json`. Nothing fails silently: an Arabic scan without the model is reported as such, its unreadable fields are `MISSING`, and no value is guessed.

## Measured with `ara` installed (2026-12-11, final audit)

`ara.traineddata` (standard `tessdata`) was placed in a local tessdata folder together with `eng` and `osd`, and selected with `TESSDATA_PREFIX`. No code was changed and nothing was re-tuned on the held-out set. `python ai-eval/evaluate_final.py` was re-run once, with output in `ai-eval/results/final_with_ara/`. The committed `ai-eval/results/evaluation_*` files were not overwritten.

| group | without `ara` | with `ara` |
|---|---|---|
| D2_raster header accuracy (n=15) | 34.6% | 56.1% |
| lang_ar (n=30) | — | 82.8% |
| **heldout_ar (n=9), gate ≥ 85%** | 60.9% | **79.7% (95% CI 62.1–97.2%): gate FAIL** |
| heldout_ar_text_pdf (n=5) | — | 100.0% |

The gate is **not met**. Most remaining errors (34 of 53) are `VALUE_NOT_IN_TEXT`: the OCR text of the scan does not contain the correct value, so no ranker change can recover it. The `d2_22` and `d2_02` scans now read the header correctly, which the test `ai/tests/test_extraction_v2.py::test_arabic_scan_with_ara_reads_arabic_header` checks. That test is skipped when `ara` is missing.

The Docker, worker and CI images still lack `tesseract-ocr-ara` (below). The `tessdata` vs `tessdata_best` comparison has still not been run.

## Blocked: Arabic OCR in images and the tessdata comparison

The development machine has **Tesseract 5.5.3 with `eng` and `osd` only**. `ara.traineddata` is not installed (checked with `ai.ocr_engine.installed_languages()`). As a result:

* Arabic **scanned** documents in D2 (13 scanned PDFs and 2 JPG) are read with `eng` only. Their Arabic labels are lost. The final evaluation reports them separately (`D2_raster`), and the error cause `OCR_LANGUAGE_MISSING` accounts for most D2 errors. See the [evaluation report](../research/ai-evaluation-report.md).
* The planned **`tessdata` vs `tessdata_best` comparison** for Arabic (accuracy and time) **could not be run**. The decision is therefore open. The code reads the choice from `DOCFLOW_TESSDATA_MODEL` (recorded in `extraction.ocr_engine.model`, default `tessdata`).
* Real-OCR tests on Arabic scans (testing requirement 3) cannot run here.

**Needed from M5** (status BLOCKED, re-checked 2026-12-06):

* **Docker.** In `backend/Dockerfile`, the `apt-get install` list has `tesseract-ocr` and `tesseract-ocr-eng`. Add one line after them:
  ```dockerfile
          tesseract-ocr-ara \
  ```
  Do the same in the worker and ai-tests images, and in CI if it installs Tesseract. M2 did not edit the Dockerfile: the image could not be built and verified here, and the file is owned by M5.
* **Windows / local.** Put `ara.traineddata` from the official `tesseract-ocr/tessdata` (or `tessdata_best`) repository into the Tesseract `tessdata` folder, for example `C:\Program Files\Tesseract-OCR\tessdata\`. M2 was not allowed to download it from GitHub in this session.
* **Check.** `tesseract --list-langs` lists `ara`, and `python -c "from ai.ocr_engine import installed_languages; print(sorted(installed_languages()))"` includes `'ara'`.
* **No code change is needed.** `ocr_languages_for` switches to `ara+eng` automatically, and the `OCR_LANGUAGE_MISSING:ara` flag disappears.
* **Then** rerun `python ai-eval/evaluate_final.py` once and report `heldout_ar` against the ≥ 85% gate without re-tuning (protocol: [independent-evaluation-protocol.md §5](../research/independent-evaluation-protocol.md)). To compare both models:

```bash
TESSDATA_PREFIX=/path/to/tessdata      DOCFLOW_TESSDATA_MODEL=tessdata      python ai-eval/evaluate_final.py
TESSDATA_PREFIX=/path/to/tessdata_best DOCFLOW_TESSDATA_MODEL=tessdata_best python ai-eval/evaluate_final.py
```

Compare the `D2_raster` rows of `rq1_extraction.json` and the `read_scan` times in `performance.json`, then record the decision here.

## Results on Arabic text PDFs

On the Arabic and bilingual **text** PDFs (no OCR), the full profile reaches 98.3% header-field accuracy, against 8.3% for the v1 rules. The v1 rules are English-only. For per-language numbers and confidence intervals, see the [evaluation report](../research/ai-evaluation-report.md).

## Synthetic Arabic documents: committed OFL font

The dataset renderer no longer needs a system font. The default `v2` render profile uses the committed [Noto Naskh Arabic 2.012](../../ai-eval/fonts/README.md) (SIL OFL 1.1, licence and attribution in `ai-eval/fonts/`). It pre-shapes Arabic to presentation forms (`render.shape_arabic`), so the PDF text layer reads back correctly:

* 178/180 header values on the 30 D2 text PDFs, the same as Arial;
* 0 private-use characters;
* byte-identical PDFs on every run.

Arabic, English and bilingual layouts are unchanged: the same templates, RTL direction and digit styles. The `legacy` profile (system Arial) is kept only to rebuild the frozen D1/D2 sets exactly. Tests: `ai/tests/test_render_v2.py`.

What this does **not** change: the Tesseract `ara` model is still not installed, so Arabic **scans** remain blocked on M5 as described above. No `ara` result has been produced or estimated.

**M5 / CI requirements.**

* Nothing to install for the renderer: the font is in the repository and PyMuPDF is already a dependency.
* CI may run `python -m pytest ai/tests/test_render_v2.py`. Its legacy-reproduction test skips automatically where Arial is absent, as on Linux CI.
* For Arabic OCR, add `tesseract-ocr-ara` (see "Needed from M5").

