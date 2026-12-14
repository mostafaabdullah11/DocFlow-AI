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

`ai/ocr_engine.ocr_languages_for(script)`: Latin or unknown → `eng`. Arabic (Tesseract OSD) → `ara+eng` when the system Tesseract has the `ara` model, otherwise `eng`, with `missing_ocr_languages = ["ara"]` recorded in `extraction` and in the v2 sample `ar_scan.json`. Nothing fails silently: an Arabic scan without the model is reported as such, its unreadable fields are `MISSING`, and no value is guessed.

When `ara` is available, the Arabic pass (`ai/text_extraction._arabic_pass`, AI-02-C) reads the page with **`ara+eng+arnum`** from a private tessdata folder (`ai/arabic_ocr.arabic_tessdata_dir`, see [`ai/models/tessdata/README.md`](../../ai/models/tessdata/README.md)):

* `ara`: the repository's pinned standard `tessdata` model (`best2int20180322`) in place of the system's variant;
* `eng`: the system model;
* `arnum`: the repository's numeral model for Arabic-Indic and ASCII digits.

The recognized words are then corrected by `ai/arabic_ocr.correct_arabic_page`:

* split Arabic-digit amounts are joined;
* Latin numbers the Arabic models truncated, or whose letters they replaced by digits, are taken from the English pass of the same box.

If the folder cannot be built (temp directory unwritable, or on Windows a temp path containing a space), the page is read with the system's `ara+eng` as before.

## Measured with `ara` installed (2026-12-11, final audit)

*Historical: the single held-out re-run allowed by the protocol (§5), made before the AI-02-C fix. It is not repeated after the fix (see the next section).*

`ara.traineddata` (standard `tessdata`) was placed in a local tessdata folder together with `eng` and `osd`, and selected with `TESSDATA_PREFIX`. No code was changed and nothing was re-tuned on the held-out set. `python ai-eval/evaluate_final.py` was re-run once, with output in `ai-eval/results/final_with_ara/`. The committed `ai-eval/results/evaluation_*` files were not overwritten.

| group | without `ara` | with `ara` |
|---|---|---|
| D2_raster header accuracy (n=15) | 34.6% | 56.1% |
| lang_ar (n=30) | — | 82.8% |
| **heldout_ar (n=9), gate ≥ 85%** | 60.9% | **79.7% (95% CI 62.1–97.2%): gate FAIL** |
| heldout_ar_text_pdf (n=5) | — | 100.0% |

The gate is **not met**. Most remaining errors (34 of 53) are `VALUE_NOT_IN_TEXT`: the OCR text of the scan does not contain the correct value, so no ranker change can recover it. The `d2_22` and `d2_02` scans now read the header correctly, which the test `ai/tests/test_extraction_v2.py::test_arabic_scan_with_ara_reads_arabic_header` checks. That test is skipped when `ara` is missing.

The Docker, worker and CI images still lack `tesseract-ocr-ara` (below).

## AI-02-C final fix (2026-12-12)

Full report: [ARABIC_OCR_AI_02_C_FINAL_FIX_REPORT.md](../ARABIC_OCR_AI_02_C_FINAL_FIX_REPORT.md).

Every diagnosis and every choice was made on the D2 **train/dev** scans and on a separate synthetic development pool of 49 scans. The pool was generated with fresh seeds from the train/dev templates (0–6) only. The D2 test split was never read, and `evaluate_final.py` was not run.

Defects found and fixed:

1. **Arabic-Indic digits.** The official `ara` models (`tessdata_fast`, `tessdata`, and therefore `tessdata_best`, which shares the character set) contain only `٠` and `١` of the ten Arabic-Indic digits. Amounts such as `٣٦٬٩٩٥٫٢٧` could not be read at all. The fix is the numeral model `arnum`, trained on synthetic number lines (`ai-eval/train_arnum.py`).
2. **Split amounts.** Arabic-digit amounts are cut into several words at wide glyph gaps.
3. **Dropped digits and replaced letters in Latin numbers.** `2026-11-19` was read as `2026-11-9`, and `PO-2026-6085` as `20-2026-6085`, often at high confidence.
4. **Bidi marks.** The marks Tesseract attaches to RTL words broke the OCR-confidence lookup, so such values were never capped (`ai/ocr_engine.build_confidence_index`).
5. **Currency marker read as digits beside the total.** The ranker joined `٢٠٠٤ ٧٥٬٣٤٣٫١٥` into 200475343.15. Two number words now form one amount only when the space is a thousands separator (`ai/ranker._SPACED_AMOUNT`).
6. **Arabic model variant.** Standard `tessdata` `ara` scores higher than `tessdata_fast`. The repository now pins it (`ai/models/tessdata/ara.traineddata`).

Header-field accuracy, full profile, scans only (D2 train/dev: 10 Arabic and bilingual scans; pool: 49 scans):

| configuration | D2 train (50) | D2 dev (21) | pool train (259) | pool dev (100) | wrong values at confidence ≥ 0.80 (all groups) |
|---|---|---|---|---|---|
| before (system `ara` = Debian `tessdata_fast`) | 58.0% | 38.1% | 49.8% | 41.0% | 23 |
| confidence-lookup fix (4) only | 58.0% | 38.1% | 49.8% | 41.0% | 15 |
| standard `tessdata` `ara` + fix (4) | 62.0% | 42.9% | 51.4% | 43.0% | 12 |
| all fixes with `tessdata_fast` `ara` | 80.0% | 71.4% | 78.4% | 67.0% | 4 |
| **all fixes with pinned standard `ara` (shipped)** | **80.0%** | **81.0%** | **79.5%** | **68.0%** | **2** |

Arabic-only scans: train 81.7% (188/230), dev 72.8% (67/92). Before the fix: 49.6% and 33.7%.

**Model decision (`tessdata` vs `tessdata_fast` vs `tessdata_best`):**

* Standard `tessdata` is used.
* `tessdata_best` was not available from an approved source; it is distributed only through GitHub.
* `tessdata_best` has the same character set as the standard model, which is its integer build (`best2int`), so it cannot read `٢`–`٩` either.
* Persian (`fas`) and Urdu (`urd`) models misread the Arabic-Indic amounts on train-split crops and were not pursued.

**Runtime** (`extract_document_text` on the 10 D2 train/dev scans, 3 runs each, mean of the per-document medians): 2.69 s before, 2.83 s after (+5%); slowest document 3.3 s → 3.6 s.

**Held-out status:** the protocol's single re-run (§5) was used before the fix (79.7%, above). The fixed pipeline's held-out result must come from the independent verification ([protocol §6](../research/independent-evaluation-protocol.md)). Until then the Arabic gate is **pending independent verification**.

## Deployment (M5)

* **Still required:** `tesseract-ocr-ara` in the Docker, worker and CI images (in `backend/Dockerfile`, next to `tesseract-ocr-eng`), or `ara.traineddata` in the Tesseract `tessdata` folder on Windows. It switches Arabic OCR on. Without it, Arabic scans keep `OCR_LANGUAGE_MISSING:ara`, as before. M2 did not edit the Dockerfile; it is owned by M5.
* **Nothing else to install:** `ai/models/tessdata/` ships `ara.traineddata` (pinned standard model, Apache-2.0) and `arnum.traineddata`. At run time they are linked into `<temp>/docflow-tessdata-<hash>/`. On a read-only temp directory the pipeline falls back to the system's `ara+eng`, which loses the numeral model.
* **Check:** `tesseract --list-langs` lists `ara`. A processed Arabic scan reports `extraction.ocr_languages == ["ara+eng+arnum"]`.

## Results on Arabic text PDFs

On the Arabic and bilingual **text** PDFs (no OCR), the full profile reaches 98.3% header-field accuracy, against 8.3% for the v1 rules. The v1 rules are English-only. For per-language numbers and confidence intervals, see the [evaluation report](../research/ai-evaluation-report.md).

## Synthetic Arabic documents: committed OFL font

The dataset renderer no longer needs a system font. The default `v2` render profile uses the committed [Noto Naskh Arabic 2.012](../../ai-eval/fonts/README.md) (SIL OFL 1.1, licence and attribution in `ai-eval/fonts/`). It pre-shapes Arabic to presentation forms (`render.shape_arabic`), so the PDF text layer reads back correctly:

* 178/180 header values on the 30 D2 text PDFs, the same as Arial;
* 0 private-use characters;
* byte-identical PDFs on every run.

Arabic, English and bilingual layouts are unchanged: the same templates, RTL direction and digit styles. The `legacy` profile (system Arial) is kept only to rebuild the frozen D1/D2 sets exactly. Tests: `ai/tests/test_render_v2.py`.

What this does **not** change: Arabic **scans** still need `tesseract-ocr-ara` in the images (see "Deployment (M5)").

**M5 / CI requirements.**

* Nothing to install for the renderer: the font is in the repository and PyMuPDF is already a dependency.
* CI may run `python -m pytest ai/tests/test_render_v2.py`. Its legacy-reproduction test skips automatically where Arial is absent, as on Linux CI.
* For Arabic OCR, add `tesseract-ocr-ara` (see "Deployment (M5)").

