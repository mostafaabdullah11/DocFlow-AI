# AI-01 Evaluation — Methodology and Results

**Owner:** M2 (AI/OCR). **Status:** measured on synthetic fixtures, Rules-only mode, 2026-11-30.
Every number below was produced by the commands in [How to reproduce](#how-to-reproduce) and is stored in `ai-eval/results/`. Nothing was edited by hand.

> **Read this first.** The 21 documents are synthetic and were used *while developing* the extractor. The rules were tuned on the 15 PDFs, and the preprocessing default plus three parser fixes were chosen while looking at the 6 new images (see [Preprocessing](#preprocessing-m2-8)). The results show the system works on the layouts it was built for. They are **not** an estimate of accuracy on unseen, real-world invoices. A held-out set of real (approved, anonymized) documents is still needed for that; see [limitations.md](limitations.md).

## Dataset

21 document/ground-truth pairs in `ai-eval/documents` and `ai-eval/ground_truth`.

| | Count | Documents |
|---|---:|---|
| Invoices | 14 | 10 PDF, 2 PNG, 2 JPG |
| Purchase orders | 7 | 5 PDF, 1 PNG, 1 JPG |
| Searchable PDFs | 12 | including 2 two-page documents |
| Scanned (image-only) PDFs | 3 | tilt, noise, specks, uneven contrast |
| PNG images | 3 | 2 clear, 1 degraded |
| JPG images | 3 | 1 clear, 2 degraded |
| Line-item rows | 54 | 2–4 rows per document |

**Layouts:** plain text table, stacked labels (label and value on separate lines), real column coordinates, dense two-column header with distractors; tables with description-first, **quantity-first** and **price-before-quantity** columns; **wrapped descriptions** (two lines per cell); European number format; discounts; due-date / delivery-date / customer-reference distractors.

**Degraded images** (`*_lowq_*`): 120–150 dpi instead of 200, Gaussian blur, pixel noise, dust specks, 0.9–1.2° tilt, reduced contrast, uneven illumination, JPEG quality 50–55. They were made hard on purpose and kept that way.

**Ground truth** is never derived from predictions:

* The 5 original documents have hand-written ground truth.
* Documents 6–21 are rendered by `ai-eval/generate_dataset.py` from a hand-written specification. `validate_spec` checks each specification independently: schema, quantity × price = line total for every row, rows sum to the subtotal, subtotal − discount + tax = total, and that the printed date decodes to the ground-truth date. `verify_files` checks that every ground-truth value is printed in the document (for images, in the clean layout they were rasterized from).
* `ai/tests/test_evaluation_dataset.py` re-checks arithmetic, formats, counts, format coverage and that the extraction modules never reference the ground truth or the dataset.

## Metric definitions

For each header field and each document, a prediction is one of:

| Status | Ground truth | Prediction |
|---|---|---|
| CORRECT | value | the same value |
| WRONG | value | a different value |
| MISSING | value | `null` |
| UNEXPECTED | `null` | a value (invented or misplaced) |
| BOTH_ABSENT | `null` | `null` (an optional field correctly left empty) |

* **Accuracy (all documents)** = (CORRECT + BOTH_ABSENT) / documents. Leaving an absent optional field empty counts as correct; an UNEXPECTED value counts as an error.
* **Accuracy when present** = **recall** = CORRECT / (CORRECT + WRONG + MISSING).
* **Precision** = CORRECT / (CORRECT + WRONG + UNEXPECTED).
* **Header accuracy / precision / recall** (aggregate) use the same formulas summed over all 8 header fields. Absent optional fields are excluded from the aggregate.
* **Rows** are matched by `line_no`. A row is correct only if all four cells match exactly. **Row precision** = correct rows / predicted rows; **row recall** = correct rows / expected rows; **row F1** is their harmonic mean.
* **Line-item field accuracy** = matching cells / expected non-null cells. **Per item-field accuracy** = rows whose cell matches / expected rows.
* **Complete-document success** = a document with no WRONG, MISSING or UNEXPECTED header field, every expected row correct, and no extra rows.
* **Unflagged wrong SUCCESS** (safety) = documents that are not fully correct but were returned as `SUCCESS` without `review_required`. Target: 0.
* **Error cause.** For each wrong or missing value, if the true value cannot be found anywhere in the recognized text, it is an **OCR_ERROR** (the text was lost or misread). Otherwise it is an **EXTRACTION_ERROR** (the text had it, the parser did not pick it). Amounts and dates are compared in canonical form. This is a heuristic: a value that happens to appear elsewhere in the text counts as present.

## Results (Rules only, offline)

Source: `ai-eval/results/evaluation_rules_only.json` / `.md`; predictions in `ai-eval/results/predictions/rules_only/`.

| Metric | Value | Sample |
|---|---:|---|
| Complete-document success rate | **90.5%** | 19 / 21 documents |
| Header accuracy (= recall) | **100.0%** | 151 / 151 expected fields |
| Header precision | **100.0%** | 151 / 151 predicted fields |
| Row precision | **94.4%** | 51 / 54 predicted rows |
| Row recall | **94.4%** | 51 / 54 expected rows |
| Row F1 | **94.4%** | |
| Line-item field accuracy | **98.2%** | 212 / 216 cells |
| Unflagged wrong SUCCESS | **0** | of 21 documents |
| Error causes | **4 × OCR_ERROR, 0 × EXTRACTION_ERROR** | |

### Per field (21 documents each)

| Field | Accuracy (all docs) | Accuracy when present | Precision | Present in ground truth |
|---|---:|---:|---:|---:|
| number | 100% | 100% | 100% | 21 |
| supplier_name | 100% | 100% | 100% | 21 |
| date | 100% | 100% | 100% | 21 |
| currency | 100% | 100% | 100% | 21 |
| subtotal | 100% | 100% | 100% | 21 |
| tax_amount | 100% | 100% | 100% | 21 |
| discount_amount | 100% | 100% | 100% | 4 (17 correctly left empty) |
| total_amount | 100% | 100% | 100% | 21 |
| items.description | 94.4% | | | 54 rows |
| items.quantity | 98.2% | | | 54 rows |
| items.unit_price | 100% | | | 54 rows |
| items.line_total | 100% | | | 54 rows |

### By format and type

| Group | Docs | Fully correct | Header accuracy | Row recall |
|---|---:|---:|---:|---:|
| PDF (12 searchable + 3 scanned) | 15 | 15 | 100% | 100% |
| PNG (2 clear + 1 degraded) | 3 | 3 | 100% | 100% |
| JPG (1 clear + 2 degraded) | 3 | 1 | 100% | 66.7% |
| Invoices | 14 | 13 | 100% | |
| Purchase orders | 7 | 6 | 100% | |

### The remaining errors

All four are OCR misreads on the two degraded JPGs. Each one is visible in the result.

| Document | Field | Expected | Predicted | How the result shows it |
|---|---|---|---|---|
| invoice_jpg_lowq_13 | items.1.quantity | 2 | `null` | `LINE_ITEM_INCOMPLETE:2`, `MISSING:items.1.quantity`, outcome PARTIAL |
| invoice_jpg_lowq_13 | items.1.description | Cordless Drill Battery Pack | cordless Drill Battery a Pack | same row, flagged incomplete and wrapped |
| invoice_jpg_lowq_13 | items.2.description | …Kit (50 pcs) | …Kit (50 pes) | `LINE_ITEM_WRAPPED_DESCRIPTION:3`, score 0.70 |
| po_jpg_lowq_07 | items.0.description | Food Grade Container 500ml | Food Grade Container 500m1 oo | wrapped (0.70), `OCR_UNCERTAIN`, review required |

`po_jpg_lowq_07` is a `SUCCESS` (every value is present and the amounts add up) with `review_required = true`. `outcome` describes completeness and consistency, not correctness. A misread description cannot be caught by arithmetic.

### Confidence against observed correctness

Heuristic scores, not probabilities (see [extraction-contract.md](extraction-contract.md#confidence)). 366 scored values:

| Score range | Values | Correct | Observed |
|---|---:|---:|---:|
| < 0.50 | 3 | 2 | 66.7% |
| 0.50 – 0.70 | 2 | 2 | 100% |
| 0.70 – 0.80 | 6 | 4 | 66.7% |
| 0.80 – 0.90 | 319 | 319 | 100% |
| ≥ 0.90 | 36 | 36 | 100% |

Every wrong value scored at most 0.70, below the Backend's 0.8 warning threshold. The samples are small and in-distribution, so this supports the *ranking*. It is not a calibration.

## Preprocessing (M2-8)

`ai-eval/compare_preprocessing.py` runs the real OCR path and the real Rules extraction on the 9 OCR documents (3 scanned PDFs + 6 images) for each variant. Original files are only read. Result: `ai-eval/results/preprocessing_comparison.json`.

| Variant | Steps | GT values in OCR text | Header acc. | Row recall | Fully correct | Mean word conf. |
|---|---|---:|---:|---:|---:|---:|
| none | Tesseract on the raw image | 86.9% | 82.8% | 66.7% | 4/9 | 76.3 |
| grayscale | gray | 86.9% | 82.8% | 66.7% | 4/9 | 76.3 |
| gray_upscale | gray, 2× if < 1200 px | 86.9% | 82.8% | 66.7% | 4/9 | 76.3 |
| legacy (previous default) | gray, 2× if small, Gaussian 3×3, Otsu | 93.8% | 95.3% | 79.2% | 4/9 | 78.5 |
| gray_median_otsu | gray, 2× if small, median 3×3, Otsu | 63.1% | 82.8% | 20.8% | 1/9 | 75.0 |
| gray_300dpi | gray, upscale to ~300 dpi | 84.4% | 84.4% | 58.3% | 3/9 | 77.1 |
| gray_300dpi_otsu | + Otsu | 86.9% | 87.5% | 79.2% | 4/9 | 77.0 |
| gray_300dpi_gaussian_otsu | + Gaussian + Otsu | 88.1% | 90.6% | 79.2% | 6/9 | 78.2 |
| **gray_300dpi_median_otsu (new default)** | gray, upscale ~300 dpi, median 3×3, Otsu | **96.3%** | **100%** | **87.5%** | **7/9** | **83.1** |
| gray_300dpi_clahe_otsu | + CLAHE contrast | 58.8% | 53.1% | 58.3% | 3/9 | 65.3 |
| gray_300dpi_adaptive | + adaptive threshold | 69.4% | 59.4% | 58.3% | 4/9 | 62.7 |
| gray_deskew_300dpi | + deskew (minAreaRect) | 84.4% | 84.4% | 58.3% | 3/9 | 77.1 |

What the measurements show:

* **Helps:** upscaling to about 300 dpi *combined with* a 3×3 median filter and Otsu. The median filter removes the dust specks that Otsu otherwise turns into characters. Upscaling keeps thin Courier strokes intact. This fixed the two digit misreads on the *clear* images (`5→3`, `90→30`) and the number/total misreads on `invoice_png_lowq_14`. Per document, no document has fewer fully correct header fields than with `legacy`. One row on `invoice_jpg_lowq_13` changed from one OCR misread to another.
* **Hurts:** a median filter **without** upscaling (it erases small glyphs), CLAHE contrast enhancement and adaptive thresholding (both amplify noise and background into false characters).
* **Neutral:** grayscale alone and the "2× if small" rule (no fixture is small enough to trigger it). Deskew made no difference: Tesseract already handles the 0.8–1.5° tilts in the set, and larger rotations are not represented.
* **Cost:** the new default does roughly twice the OCR work of `legacy` (wall-clock times in the JSON are from one Windows machine and are indicative only).
* **Orientation:** 90°/180° page rotation is not corrected (no fixture has it; Tesseract OSD is not used). See limitations.

The default is `gray_300dpi_median_otsu`. `DOCFLOW_OCR_PREPROCESSING=legacy` restores the previous behavior.

## Hybrid and Gemini-only modes

The mocked Hybrid paths are covered by the test suite. Live Gemini runs were **not repeated** for this remediation: no live API call was authorized for it. The earlier live comparison on the first 15 PDFs (`ai-eval/reports/*_15*.json`, described in `ai-eval/README.md`) predates these changes and must be re-run before quoting Hybrid numbers:

```powershell
python ai-eval/evaluate.py --mode hybrid --cache ai-eval/reports/gemini_cache.json
```

## How to reproduce

From the project root, offline, deterministic (Tesseract 5.x must be installed for the 9 OCR documents):

```powershell
python ai-eval/generate_dataset.py --check      # dataset integrity: 16 generated fixtures, 0 problems
python ai-eval/evaluate.py                      # full metrics -> ai-eval/results/evaluation_rules_only.*
python -m ai.batch_evaluation                   # the original summary report (same pipeline)
python ai-eval/compare_preprocessing.py         # preprocessing variants -> ai-eval/results/
python -m pytest -q ai/tests                    # includes dataset and evaluation-tool tests
```

OCR output can differ slightly between Tesseract versions. The scanned PDFs and the clear images are asserted exactly in the tests. The degraded images are measured here and only asserted to be never silently wrong.
