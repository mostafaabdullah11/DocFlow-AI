# AI-01 Evaluation — Methodology and Results (D0 regression set)

**Owner:** M2 (AI/OCR). **Status:** measured on synthetic fixtures, Rules-only mode, 2026-11-30; follow-up (skew, overconfidence, stress set) 2026-12-01.
Every number below was produced by the commands in [How to reproduce](#how-to-reproduce) and is stored in `ai-eval/results/`. Nothing was edited by hand.

> **Read this first.** The 21 documents are synthetic and were used *while developing* the extractor. The rules were tuned on the 15 PDFs, and the preprocessing default plus three parser fixes were chosen while looking at the 6 new images (see [Preprocessing](#preprocessing-m2-8)). The results show the system works on the layouts it was built for. They are **not** an estimate of accuracy on unseen, real-world invoices. A held-out set of real (approved, anonymized) documents is still needed for that; see [limitations.md](limitations.md). The follow-up's settings (deskew threshold and order, the OCR confidence boundary of 85) were also chosen on the stress set, so its "after" column is optimistic in the same way.

> **AI-02 (contract v2) evaluation.** This page covers the AI-01 Rules-only evaluation on D0 (the 21 documents below), which is still the regression gate: `python ai-eval/d0_gate.py` (or `make ai-gate`) requires 100% header accuracy, row F1 ≥ 94.4% and no confident wrong value, and it passes with the v2 code. The AI-02 evaluation (held-out templates, Arabic and bilingual documents, ablation, calibration, evidence boxes, intelligence features RQ4–RQ11) is in [../research/ai-evaluation-report.md](../research/ai-evaluation-report.md), with its protocol in [../research/methodology.md](../research/methodology.md).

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
| Wrong values scored ≥ 0.80 (high-confidence errors) | **0** | Backend warning threshold |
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

All four are OCR misreads on the two degraded JPGs. Each one is visible in the result. The follow-up checked each one against the raw Tesseract words:

| Document | Field | Expected | Predicted | What Tesseract read | How the result shows it |
|---|---|---|---|---|---|
| invoice_jpg_lowq_13 | items.1.quantity | 2 | `null` | the `2` as the letter `a`, **confidence 96** | `LINE_ITEM_UNREADABLE_CELL:2:quantity`, `MISSING:items.1.quantity`, PARTIAL |
| invoice_jpg_lowq_13 | items.1.description | Cordless Drill Battery Pack | cordless Drill Battery Pack | capital lost (`cordless`, 85) | same row, incomplete. *Before the follow-up the stray `a` was also in the description.* |
| invoice_jpg_lowq_13 | items.2.description | …Kit (50 pcs) | …Kit (50 pes) | `pes)` at 75 | `OCR_WEAK:items.2.description`, score 0.70, review |
| po_jpg_lowq_07 | items.0.description | Food Grade Container 500ml | Food Grade Container 500m1 oo | `500m1` (82), `oo` (0) | `OCR_UNCERTAIN`, score 0.40, review |

What was tried, and what was kept or rejected:

* **Kept:** a lone lower-case letter standing in a missing numeric cell is the unreadable cell, not text (removes the `a`).
* **Rejected:** computing the missing quantity from line total ÷ unit price. It would make the row "correct", but the contract says a value the document does not show is never guessed, and two existing tests pin that. The quantity stays `null` and flagged.
* **Not fixed:** `pes`/`pcs`, `500m1`/`500ml` and the lost capital are character substitutions. A dictionary or unit lexicon would be fitted to these fixtures. They are flagged instead.
* **Preprocessing:** no variant (adaptive threshold, CLAHE, deskew and others) reads these two images better than the default ([Preprocessing](#preprocessing-m2-8)).

`po_jpg_lowq_07` is a `SUCCESS` (every value is present and the amounts add up) with `review_required = true`. `outcome` describes completeness and consistency, not correctness. A misread description cannot be caught by arithmetic.

### Confidence against observed correctness

Heuristic scores, not probabilities (see [extraction-contract.md](extraction-contract.md#confidence)). 366 scored values:

| Score range | Values | Correct | Observed |
|---|---:|---:|---:|
| < 0.50 | 3 | 2 | 66.7% |
| 0.50 – 0.70 | 2 | 2 | 100% |
| 0.70 – 0.80 | 7 | 5 | 71.4% |
| 0.80 – 0.90 | 318 | 318 | 100% |
| ≥ 0.90 | 36 | 36 | 100% |

Every wrong value scored at most 0.70, below the Backend's 0.8 warning threshold. On 21 documents that says little, so the [stress set](#stress-evaluation-and-confidence) below was built to look for overconfidence. Neither is a calibration.

## Stress evaluation and confidence

`ai-eval/stress_evaluate.py` re-scans **every** fixture (all 21, every format) with five seeded degradations and scores each copy against the original ground truth: +2° tilt, −3° tilt, pixel noise with JPEG quality 40, about 120 dpi with blur, and a combination (+1.5°, noise, JPEG 55). That gives 105 documents and about 1,800 scored values. Harder cases are added; none are replaced. Results: `ai-eval/results/stress_rules_only.json` / `.md`. The degradations are synthetic; real scans differ.

The fixtures carry their own 0.8–1.5° tilt, so "+2°" and "−3°" are effectively 1–4.5°.

| | Before follow-up (`ea8219c`) | After |
|---|---:|---:|
| Fully correct documents | 66 / 105 | **90 / 105** |
| Header accuracy | 93.4% (705/755) | **97.5%** (736/755) |
| Row precision / recall | 92.1% / 90.7% | **95.1% / 93.7%** |
| Line-item cell accuracy | 95.7% (1034/1080) | **97.2%** (1050/1080) |
| **Wrong values scored ≥ 0.80** | **20** | **0** |
| **Wrong results returned as SUCCESS without review** | **4** | **0** |
| Correct results flagged for review anyway | 11 of 66 (17%) | 13 of 90 (14%) |

Confidence against correctness on the stress set, after the follow-up:

| Score range | Values | Correct | Observed |
|---|---:|---:|---:|
| < 0.50 | 39 | 31 | 79.5% |
| 0.50 – 0.70 | 12 | 12 | 100% |
| 0.70 – 0.80 | 46 | 40 | 87.0% |
| 0.80 – 0.90 | 1,703 | 1,703 | 100% |

Before the follow-up, 1,668 of the 1,688 values in 0.80–0.90 were correct. The 20 wrong ones are the high-confidence errors.

**The 20 high-confidence errors, investigated one by one, had three causes:**

| Cause | Count | Example | Fix |
|---|---:|---|---|
| OCR collapsed two columns into one line, so the supplier value swallowed the next label | 10 | `Sigma Works Due Date: 03/11/2026` | The rules split a line at a *known* header label that follows a complete `label: value` pair (`rules_extractor._split_inline_labels`). This was an extraction bug and is fixed, not just re-scored. |
| Free text misread with middling OCR confidence but still scored 0.80 | 6 | `PO-LO-007` (word confidence 77), `Deka Lab instruments` (80) | Free-text fields are judged by the engine's confidence **where the value was read**, not by the best copy of each word anywhere on the page. A weakest word below 85 caps the value at 0.70 (`OCR_WEAK`). |
| A wrapped description line OCR could not read was dropped silently, and the shortened description looked complete | 4 | `Food Grade Container` (the line `500m)` was lost) | A table line that is neither a row nor text, but not pure noise, caps both neighbouring descriptions at 0.70 (`LINE_ITEM_UNREAD_NEIGHBOUR`). |

**Why 85.** Measured on the stress set's 512 free-text values (supplier, number, description) read by OCR. When the weakest word, at the place the value was read, scored 70–85, the value was right 13 of 16 times (81%). At 85 and above it was right 474 of 483 times (98%). Below 70 (the existing rule) it was right 6 of 13 times. The boundary sits where the error rate changes; it was not chosen to make a specific case pass. Amounts are not affected, because arithmetic checks them.

**Remaining errors read with high engine confidence:** `(50 pes)` (88–94) and upper/lower-case slips (`cordless`). They are caught only by other evidence (wrapped or incomplete rows) or not at all. `Ball Vaive` (90) was the last wrong value at 0.80 before the final deskew choice; with deskew after upscaling it is no longer misread. No dictionary-based correction is attempted (see [limitations.md](limitations.md#confidence)).

### Independent check: `scan_robustness.py`

The older scan stress test (80 re-renders of the two scanned layouts at −2…+2°, two noise levels) was run on the baseline and on the final code:

| | Fully correct | Wrong & silent | Wrong & flagged | Correct but flagged |
|---|---:|---:|---:|---:|
| Before (`ea8219c`) | 39 / 80 | 1 | 40 | 25 |
| After | 39 / 80 | 1 | 40 | 24 |

No change. These variants are tilted at most 2°, where deskew is not decisive, and their errors are character misreads under heavy noise. The one silent error remains: an OCR misread the engine was confident about.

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
| **gray_300dpi_median_otsu** (default until the follow-up) | gray, upscale ~300 dpi, median 3×3, Otsu | **96.3%** | **100%** | **87.5%** | **7/9** | **83.1** |
| gray_300dpi_clahe_otsu | + CLAHE contrast | 58.8% | 53.1% | 58.3% | 3/9 | 65.3 |
| gray_300dpi_adaptive | + adaptive threshold | 69.4% | 59.4% | 58.3% | 4/9 | 62.7 |
| gray_deskew_300dpi | + deskew (projection profile, ≥ 1.8°), no Otsu | 84.4% | 84.4% | 58.3% | 3/9 | 77.1 |
| gray_deskew_300dpi_median_otsu | deskew, then the previous default | 96.3% | 100% | 87.5% | 7/9 | 83.1 |
| **gray_300dpi_deskew_median_otsu (default since the follow-up)** | upscale ~300 dpi, **deskew**, median, Otsu | **96.3%** | **100%** | **87.5%** | **7/9** | **83.1** |

What the measurements show:

* **Helps:** upscaling to about 300 dpi *combined with* a 3×3 median filter and Otsu. The median filter removes the dust specks that Otsu otherwise turns into characters. Upscaling keeps thin Courier strokes intact. This fixed the two digit misreads on the *clear* images (`5→3`, `90→30`) and the number/total misreads on `invoice_png_lowq_14`. Per document, no document has fewer fully correct header fields than with `legacy`. One row on `invoice_jpg_lowq_13` changed from one OCR misread to another.
* **Hurts:** a median filter **without** upscaling (it erases small glyphs), CLAHE contrast enhancement and adaptive thresholding (both amplify noise and background into false characters).
* **Neutral:** grayscale alone and the "2× if small" rule (no fixture is small enough to trigger it).
* **Cost:** the new default does roughly twice the OCR work of `legacy` (wall-clock times in the JSON are from one Windows machine and are indicative only).
* **Orientation:** 90°/180° page rotation is not corrected (no fixture has it; Tesseract OSD is not used). See limitations.

### Skew (follow-up)

A Docker run (Python 3.12.16, Tesseract 5.5.0) failed `test_ocr_tolerates_mild_skew[2.0]`: on the page tilted 2°, OCR returned `invoice No: INV-SCAN-777`. Locally (Tesseract 5.5.3) the same failure appears at 3°: `invoice No:`, plus the date split by a space (`18/1 0/2026`). So this is a real skew weakness at a version-dependent margin, not just a capitalization quirk.

* The old `deskew` step (one rectangle around all ink) was replaced by a **projection-profile estimate**: it tries angles and keeps the one where text rows line up most sharply. On test pages from −5° to +5° it is accurate to about 0.1° and takes about 150 ms.
* **Threshold measured, not assumed.** Correcting the fixtures' own 0.8–1.5° tilts made them worse (5/9 fully correct at a 1.0° threshold instead of 7/9): re-rotating a noisy scan costs more than Tesseract loses to a small tilt. Pages tilted 1.8° or more are levelled. The nine OCR fixtures are untouched (identical results).
* **Order measured.** Deskewing before the upscale lost three `scan_robustness` variants at exactly 2°. Deskewing after it, when strokes are finer as they are resampled, lost none, and it scored 90/105 on the stress set against 86/105.
* The test now compares **labels case-insensitively and values exactly** (identifier, name, date and amounts, both in the text and as extracted fields) and also covers ±3°. Label case is not an acceptance requirement: every label pattern in the rules is case-insensitive. With the previous default the new test **fails** at ±3°. With deskew it passes at every angle from −5° to +5° locally.

The default is `gray_300dpi_deskew_median_otsu`. `DOCFLOW_OCR_PREPROCESSING=gray_300dpi_median_otsu` turns deskew off, and `legacy` restores the original behavior.

## Hybrid and Gemini-only modes

The mocked Hybrid paths are covered by the test suite, including `ai/tests/test_gemini_end_to_end.py`: the **real** Gemini adapter with a fake SDK through the real pipeline. Every failure (429, 503, timeout, connection reset, invalid JSON, schema violation, empty response, a 400 whose message contains the key, an exhausted call budget) yields `HYBRID_DEGRADED` with the complete Rules result, review required, and no secret in the output. An instruction planted in the document text cannot plant a value, an invented row is rejected, a value taken from the buyer block is rejected, and a Rules/Gemini disagreement is surfaced as `FIELD_CONFLICT`. These tests prove the handling, **not Gemini's accuracy**.

Live Gemini runs were **not repeated** for this remediation or its follow-up: no live API call was authorized, and the repository holds no replay cache of recorded responses. The earlier live comparison on the first 15 PDFs (`ai-eval/reports/*_15*.json`, described in `ai-eval/README.md`) predates these changes and must be re-run before quoting Hybrid numbers:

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
python ai-eval/stress_evaluate.py               # 105 degraded copies, confidence audit -> ai-eval/results/
python ai-eval/scan_robustness.py               # 80 re-rendered scans of the two scanned layouts
python -m pytest -q ai/tests                    # includes dataset and evaluation-tool tests
```

OCR output can differ slightly between Tesseract versions. The scanned PDFs and the clear images are asserted exactly in the tests. The degraded images are measured here and only asserted to be never silently wrong.
