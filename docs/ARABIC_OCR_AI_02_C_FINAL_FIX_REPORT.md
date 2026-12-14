# DocFlow AI: Arabic OCR Accuracy Fix (AI-02-C), Final Report

**Date:** 2026-12-12 · **Owner:** M2 (AI) · **Scope:** AI-02-C only (Arabic OCR on scanned and photographed documents).
Nothing in `database/`, `backend/`, `frontend/`, `.github/` or the deployment files was changed.

**Final status: PENDING INDEPENDENT VERIFICATION.** On the Arabic and bilingual scans of the train/dev data, header accuracy rose from 51.1% to 79.6% (train) and from 40.5% to 70.2% (dev). Wrong values reported with confidence ≥ 0.80 fell from 23 to 2. The official held-out gate was not re-measured, because the protocol's single re-run was used before this fix (section E).

---

## A. Original Problem

* **Gate:** Arabic held-out header accuracy (`heldout_ar`: D2 test split, language `ar`) must be **≥ 85%**.
* **Measured** once with the `ara` model installed, under the independent evaluation protocol §5 (`ai-eval/results/final_with_ara/`, 2026-12-11): **79.7%** (95% CI 62.1–97.2%), **FAIL**.
  * The 5 Arabic text PDFs scored 35/35.
  * The 4 Arabic scans scored 16/29.
  * The loss is entirely in OCR of scanned and photographed pages.
* **This fix** worked only on the D2 **train/dev** scans and on a fresh development pool generated from the train/dev templates (section C). No held-out document, label or per-document error was used. Only the aggregate figures above are cited.

Root causes found on train/dev:

1. The official Tesseract `ara` models cannot read Arabic-Indic digits `٢`–`٩` at all. Amounts printed in Arabic-Indic digits were missing from the OCR text.
2. On Arabic pages the `ara` model wins Tesseract's per-word choice for Latin numbers and misreads them:
   * it drops a digit (`2026-11-19` → `2026-11-9`);
   * it replaces letters it does not know with digits (`PO-2026-6085` → `20-2026-6085`).
   These errors were often reported at confidence 1.0.
3. Arabic-digit amounts are split into several words at wide glyph gaps (`١ ١٬٩ ٥٥٫٧٠`), and the extractor took only one piece.
4. The bidi marks Tesseract attaches to right-to-left words made the OCR-confidence lookup fail, so wrong values on Arabic pages were never capped.
5. The currency marker beside a total (`ج.م`, `د.إ`) was read as digits, and the ranker joined it into the amount (`٢٠٠٤ ٧٥٬٣٤٣٫١٥` → 200475343.15).
6. Debian/Ubuntu's `tesseract-ocr-ara` package is the `tessdata_fast` model. The standard `tessdata` model reads these scans better.

## B. Changes Implemented

| Issue | Original Behavior | Root Cause | Implemented Fix | Files Changed |
|---|---|---|---|---|
| Arabic-Indic digits unreadable | Subtotal, tax and total MISSING on scans printed in Arabic-Indic digits (e.g. D2 train `d2_25`) | Character set of every official `ara` model (`tessdata_fast`, `tessdata`, `tessdata_best`) holds only `٠` and `١` | New LSTM numeral model `arnum`: 29 characters (ASCII and Arabic-Indic digits, `, . / - ٫ ٬`), trained only on synthetic number lines. Tesseract reads Arabic pages with `ara+eng+arnum` and keeps the best model per word | `ai/models/tessdata/arnum.traineddata`, `ai-eval/train_arnum.py`, `ai/arabic_ocr.py`, `ai/text_extraction.py`, `ai/ocr_engine.py` (`tessdata_dir` option) |
| Amount split into several words | `١ ١٬٩ ٥٥٫٧٠` → extractor reads `٥٥٫٧٠` | Word segmentation cuts at the wide side bearings of Arabic-Indic digits | `merge_split_numbers`: Arabic-digit words on one line closer than 1.0 line height are joined left to right, with the union box and the lowest confidence. Measured gaps: split pieces 0.0–0.9, separate numbers ≥ 1.5. Unambiguous groupings are re-punctuated (`١٫٨٢٦٫٨٢` → `١٬٨٢٦٫٨٢`) | `ai/arabic_ocr.py` |
| Digit dropped from Latin numbers | `2026-11-19` → `2026-11-9` at confidence ~91 (wrong dates at confidence 1.0) | The `ara` model wins Tesseract's per-word model choice for Latin numbers and drops the first digit of the last group | `fuse_latin_numbers`: take the English pass's reading of the same box when the Arabic reading is that reading minus 1–2 digits (subsequence). Same line, ≥ 0.6 overlap of the narrower box, one English word per correction | `ai/arabic_ocr.py` |
| Latin letters replaced by digits | `PO-2026-6085` → `20-2026-6085`, `PO01233` → `5001233` | `ara` knows 2 Latin letters and `arnum` none | Same fusion: the English reading is taken when the only differences are digits where the English reading has its leading letter prefix | `ai/arabic_ocr.py` |
| Confidence lookup failed on Arabic pages | Values read on RTL lines had no OCR confidence, so no cap applied (23 wrong values at confidence ≥ 0.80 on train/dev + pool) | Bidi marks (LRM/RLM) attached to words; Arabic-digit words not indexed under their normalized value | `build_confidence_index` strips the marks and also indexes Arabic-digit words under their canonical amount and date. English indexing is unchanged | `ai/ocr_engine.py` |
| Currency marker joined into the total | `٢٠٠٤ ٧٥٬٣٤٣٫١٥` → 200475343.15; `3 301,746.38` → 3301746.38 | The ranker forms two-word amount candidates, and `parse_amount` drops every space | Two number words form one amount only when the space is a thousands separator (`1 234.56`, `12 345`). Otherwise the candidate is dropped. `parse_amount` itself is unchanged | `ai/ranker.py` |
| Arabic model variant | Results depended on the installed `ara`; Debian/Ubuntu install `tessdata_fast` | Model variant not controlled | The standard `tessdata` `ara` (`4.00.00alpha:ara:best2int20180322`, Apache-2.0, unmodified) is shipped and used in place of the system's `ara` on Arabic pages. Arabic OCR is still switched on only by a system `ara`, so `OCR_LANGUAGE_MISSING:ara` behaves exactly as before | `ai/models/tessdata/ara.traineddata`, `ai/models/tessdata/README.md`, `ai/models/tessdata/LICENSE-Apache-2.0.txt`, `ai/arabic_ocr.py` (`arabic_tessdata_dir`) |
| Tests and tooling | — | — | 19 unit tests, 7 real-engine tests (D2 train-split documents only), and a train/dev evaluation tool that refuses test-split documents | `ai/tests/test_arabic_ocr.py`, `ai/tests/test_arabic_ocr_real.py`, `ai-eval/arabic_ocr_dev.py` |
| Documentation | — | — | Pipeline, measurements, model decision, deployment notes | `docs/ai/arabic.md`, `docs/ai/limitations.md`, this report |

How the pieces fit at run time (`ai/text_extraction._arabic_pass`):

1. The English pass reads the page, as before.
2. Pages read poorly in English are checked with Tesseract OSD. An Arabic page with the system `ara` installed is re-read with `ara+eng+arnum` from a private tessdata folder: `<temp>/docflow-tessdata-<hash>`, built from hard links (or copies) of the system `eng` and the two repository models.
3. `correct_arabic_page` applies the merge and the fusion to the text, the words and the boxes together, so evidence bounding boxes stay consistent.
4. If the folder cannot be built, the page is read with the system `ara+eng` exactly as before.

Rejected, not shipped, after measurement (section C):

* **Agreement confidence.** Raise a word's confidence when both passes agree. No accuracy change; it would also make ambiguous `0`/`O` readings (`INVO7225`) look certain.
* **Zero confidence for mixed-digit words.** Words like `٧02390`. No measured effect.

**Calibration** (`ai/models/calibration_v1.json`), the **ranker model** (`ai/models/ranker_v1.json`), **contract v1/v2** and the **thresholds** were not changed.

## C. Experimental Results

**Data** (all train/dev, never the D2 test split):

* **D2 train/dev scans:** 10 documents, 71 header fields (train 7 documents, 50 fields; dev 3 documents, 21 fields; Arabic and bilingual).
* **Development pool:** 49 fresh scans made with the repository's renderer from the train/dev templates only. Templates 0–4 → *pool train*: 35 documents, 259 fields. Templates 5–6 → *pool dev*: 14 documents, 100 fields. Seeds 700000+, Arabic:bilingual 3:1, scanned PDF/JPG/PNG. Rebuilt by `python ai-eval/arabic_ocr_dev.py build-pool --out <folder>`; the rebuild has pixel-identical page images.

The ranker was trained on templates 0–4, so the dev templates (5–6) are the closest proxy for unseen layouts.

**Metric:** header-field accuracy with the full profile (`rules+ranker+calibration`, no LLM), scored with `ranker.same_value` as in `evaluate_final.py`.

* **Train Accuracy** = D2 train + pool train (309 fields).
* **Dev Accuracy** = D2 dev + pool dev (121 fields).
* Rows marked *D2 only* were early screens on the D2 train/dev scans (50 / 21 fields).
* **Runtime** is wall time per document, extraction included, from the same runs. The machine load varied between runs; the controlled before/after timing is given below the table.

| Model / Configuration | Train Accuracy | Dev Accuracy | Runtime | Decision |
|---|---|---|---|---|
| **Baseline**: system `ara` = `tessdata_fast` (`synth20170629`), `ara+eng`, PSM 6 | 158/309 (51.1%) | 49/121 (40.5%) | 4.2 s | Reference. 58 wrong values, 23 at confidence ≥ 0.80 |
| `ara` alone, PSM 6 *(D2 only)* | 7/50 (14.0%) | 7/21 (33.3%) | 2.9 s | Rejected |
| `eng+ara`, PSM 6 *(D2 only)* | 29/50 (58.0%) | 9/21 (42.9%) | 2.8 s | Rejected: no train gain |
| `ara+eng`, PSM 4 *(D2 only)* | 29/50 (58.0%) | 8/21 (38.1%) | 3.8 s | Rejected |
| `ara+eng`, PSM 3 *(D2 only)* | 29/50 (58.0%) | 8/21 (38.1%) | 4.3 s | Rejected |
| `ara+eng`, PSM 11 *(D2 only)* | 29/50 (58.0%) | 9/21 (42.9%) | 4.8 s | Rejected |
| `ara`, PSM 4 *(D2 only)* | 7/50 (14.0%) | 6/21 (28.6%) | 4.2 s | Rejected |
| Persian `fas` / Urdu `urd` models | — | — | — | Rejected: misread the Arabic-Indic amounts on train-split crops (character probe only) |
| `tessdata_best` `ara` | — | — | — | Not tested: available only through GitHub (not an approved source). Same character set as standard `tessdata` (its integer build), so it cannot read `٢`–`٩` either |
| Confidence-lookup fix only (`tessdata_fast`) | 158/309 (51.1%) | 49/121 (40.5%) | 2.8 s | Kept: wrong values at ≥ 0.80 23 → 15 |
| Standard `tessdata` `ara` (`best2int20180322`) + confidence-lookup fix | 164/309 (53.1%) | 52/121 (43.0%) | 2.9 s | Kept: better than `tessdata_fast` on train and dev |
| Fusion of Latin numbers (dropped digits) | 165/309 (53.4%) | 51/121 (42.1%) | 6.2 s | Kept |
| + `arnum` early snapshot (~20k iterations) | 205/309 (66.3%) | 65/121 (53.7%) | 5.3 s | Superseded by longer training |
| + `arnum` 30k iterations | 206/309 (66.7%) | 64/121 (52.9%) | 4.2 s | Superseded |
| + `arnum` 60k, split-amount merge off | 225/309 (72.8%) | 76/121 (62.8%) | 3.0 s | Superseded |
| + `arnum` 60k + split-amount merge | 227/309 (73.5%) | 77/121 (63.6%) | 3.0 s | Kept (merge) |
| + letter-prefix fusion + confidence-lookup fix (60k) | 229/309 (74.1%) | 78/121 (64.5%) | 2.8 s | Kept. Wrong values at ≥ 0.80: 2 |
| + `arnum` 100k iterations | 241/309 (78.0%) | 80/121 (66.1%) | 2.9 s | Kept (shipped model, eval character error 5.9%) |
| + agreement confidence | 241/309 (78.0%) | 80/121 (66.1%) | 2.8 s | Rejected: no change, overconfidence risk |
| + two-number ranker rule (`tessdata_fast`) | 243/309 (78.6%) | 82/121 (67.8%) | 2.9 s | Kept: 4 totals fixed, 0 broken |
| + zero confidence for mixed-digit words | 243/309 (78.6%) | 82/121 (67.8%) | 3.1 s | Rejected: no effect |
| **Final: all kept fixes + pinned standard `ara`** | **246/309 (79.6%)** | **85/121 (70.2%)** | **3.0 s** | **Accepted (shipped)**. 39 wrong values, 2 at confidence ≥ 0.80 |

Also tried during diagnosis: page preprocessing and DPI variants. None raised the share of correct values present in the OCR text, and their figures were not kept.

Final configuration by split and language (the gate concerns Arabic documents):

| Group | Baseline | Final |
|---|---|---|
| D2 train scans (50) | 29 (58.0%) | 40 (80.0%) |
| D2 dev scans (21) | 8 (38.1%) | 17 (81.0%) |
| Pool train (259) | 129 (49.8%) | 206 (79.5%) |
| Pool dev (100) | 41 (41.0%) | 68 (68.0%) |
| Arabic-only scans, train (230) | 114 (49.6%) | 188 (81.7%) |
| Arabic-only scans, dev (92) | 31 (33.7%) | 67 (72.8%) |
| Bilingual scans, train (79) / dev (29) | 44 / 18 | 58 / 18 |

**Controlled runtime** (`extract_document_text`, the 10 D2 train/dev scans, 3 runs each after a warm-up, nothing else running, mean of per-document medians):

* before: 2.69 s per document, slowest 3.3 s;
* after: 2.83 s per document (+5%), slowest 3.6 s.

The pinned model was confirmed equivalent: with the system holding Debian's `tessdata_fast` `ara`, the final pipeline reproduced the standard-model run field for field (0 fixed, 0 broken).

## D. Regression Tests

Environments:

* **no `ara`:** Tesseract 5.5.3 with `eng` and `osd` only (the machine's default);
* **`ara`:** the same plus `ara` (`tessdata_fast`, `synth20170629`), selected with `TESSDATA_PREFIX`.

All runs offline, with no Gemini call. Every test run printed `outbound network attempts blocked during unit tests: 0`.

| Test / command | Environment | Executed | Passed | Failed | Skipped |
|---|---|---|---|---|---|
| `pytest ai/tests/test_arabic_ocr.py`: merge, fusion, edits, confidence lookup, Arabic pass (mocked), tessdata folder, two-number rule | any | 19 | 19 | 0 | 0 |
| `pytest ai/tests/test_arabic_ocr_real.py`: real engine. Scanned PDF `d2_25` (Arabic-Indic amounts); JPG + PNG `d2_02`; bilingual `d2_31`, `d2_34` (restored date digit); no numeral model; `ara` missing (simulated); English scan never read with Arabic models; models pinned by SHA-256 | `ara` | 7 | 7 | 0 | 0 |
| same | no `ara` | 7 | 2 | 0 | 5 (need `eng`+`ara`+`osd`) |
| `pytest ai/tests` (full suite) | no `ara` | 1203 | 1193 | 0 | 10 |
| `pytest ai/tests` (full suite) | `ara` | 1203 | 1198 | 0 | 5 |
| `python ai-eval/d0_gate.py` (English D0 gate) | no `ara` | 1 | PASS: header 100.0%, row F1 94.4%, 0 wrong values ≥ 0.80 | 0 | — |
| `python ai-eval/d0_gate.py` | `ara` | 1 | PASS (same figures) | 0 | — |
| `python ai-eval/build_datasets.py --check` (frozen D1/D2 unchanged) | — | 1 | "D1, D2: all files match their manifests" | 0 | — |
| Ranker rule A/B: full profile on every non-test D1/D2 document, rule on vs off | `ara` | 49 docs | 1 value changed (`d2_07` total, wrong → right). English D1 scans 56/57, D1 PDFs 95/95, D2 Arabic PDFs 102/102 and bilingual PDFs 27/29 all unchanged | 0 | — |
| Train/dev before/after: `python ai-eval/arabic_ocr_dev.py evaluate --pool <pool>` | `ara` | 59 docs | Section C | — | — |
| `ruff check` on the new and changed files | — | — | clean (findings in unchanged lines of `ai/text_extraction.py` and `ai/ranker.py` were already there) | — | — |

**Skipped tests and why:**

* No `ara` (10):
  * 5 real Arabic OCR tests and `test_extraction_v2::test_arabic_scan_with_ara_reads_arabic_header`: they need `ara`;
  * 3 live Gemini tests: need `DOCFLOW_LIVE_TESTS=1`, never run here;
  * `test_document_failures` blank-PDF case: by design.
* With `ara` (5):
  * `test_extraction_v2::test_arabic_scan_without_ara_reports_missing_language_and_never_guesses_text`: needs a machine *without* `ara`. It passed in the no-`ara` run;
  * the 3 live Gemini tests;
  * the blank-PDF case.

**Missing-language and failure paths.**

* `OCR_LANGUAGE_MISSING:ara` is checked twice:
  * without `ara`, by the existing real test, which passed;
  * with `ara`, by the new test that hides it.
* OCR failures (missing executable, timeout, corrupt image, empty pages) are covered by `test_real_ocr.py`, `test_ocr_edge_cases.py` and `test_document_failures.py` in the full suite. All passed.

**One failure during the work.** The first no-`ara` full run had 1 failure: `test_evaluation_dataset::test_extraction_modules_do_not_reference_ground_truth_or_the_dataset`. A docstring in `ai/arabic_ocr.py` named the training script's path, which contains `ai-eval`. The docstring was changed and the guard test was left as it is. The re-run in the table above is clean.

## E. Final Acceptance

| Item | Result |
|---|---|
| Train accuracy after the fix (Arabic + bilingual scans) | **79.6%** (246/309); Arabic-only scans 81.7% |
| Dev accuracy after the fix (Arabic + bilingual scans) | **70.2%** (85/121); Arabic-only scans 72.8% |
| Wrong values at confidence ≥ 0.80 (train + dev) | 2 (was 23) |
| Official held-out `heldout_ar` after the fix | **Not measured** (see below) |
| Required | ≥ 85% (unchanged) |
| D0 gate | **PASS** (100.0% header, 94.4% row F1, 0 confident errors), with and without `ara` |
| **Final status** | **PENDING INDEPENDENT VERIFICATION** |

**Why held-out was not run.** The protocol (`docs/research/independent-evaluation-protocol.md` §5) allows one held-out re-run after `ara` is installed, with no code change in between. That run was made on 2026-12-11 (79.7%). A second run by M2 after changing the code would break the protocol. The fixed pipeline must be measured by the independent verification (§6, M6): fresh clone, `python ai-eval/evaluate_final.py`, with `ara` installed.

**Development projection (not a measurement).**

* The held-out set has 35 text-PDF fields (100% before and after; the text-layer path was not changed) and 29 scan fields. The gate needs at least 20 of the 29 scan fields (69%).
* The Arabic-only scan accuracy is 72.8% on the dev templates and 81.7% on the train templates. Applied to the held-out mix, that projects to about 88–92%.
* This rests on only 4 held-out scans of three unseen templates (7–9). A pass is likely but not assured.

## F. Remaining Issues

1. **The held-out result is not yet known** (section E). The dev-template Arabic scan accuracy (72.8%) is only a few points above the 69% the gate needs on the held-out scans.
2. **Currency markers.** Small dotted abbreviations (`ج.م`, `د.إ`, `ر.س`) are often unreadable, or read as digits. The currency is then MISSING (14 of 44 Arabic scans in train/dev + pool). No default currency is guessed.
3. **`0` vs `O` in document numbers** (`INVO7225`). Both passes read the same and Tesseract reports confidence near 0, so the value is left for review instead of being reported confidently. Together with label-matching misses, this keeps the document number the weakest Arabic field (11 wrong and 8 missing of 44 Arabic scans).
4. **Numeral-model misreadings.** On some pages `arnum` reads table rules or a Latin prefix as digits (`٠-٤-٤٤٤٤٤٤`, `١١٩ ٧02390`). Words that mix the two digit sets appeared 23 times in train/dev + pool. One such reading still gives a wrong number at confidence 1.0 (`pool_008`).
5. **Dates.** Short Arabic-Indic day numbers in written dates (`٢٥ أكتوبر`) are sometimes misread as Latin look-alikes. One dropped-digit date is not caught by the fusion because the English pass misreads it too (`pool_014`, at confidence 1.0).
6. **Bilingual pages classified as Latin by OSD** are read with `eng` only (7 of 13 bilingual pool scans, and D2 dev `d2_37`). This does not affect the Arabic gate (language `ar`), but it limits bilingual scan accuracy (pool dev bilingual 54.5%).
7. **Deployment (M5).**
   * The images still need `tesseract-ocr-ara`; it switches Arabic OCR on. The pinned `ara` and `arnum` ship in the repository, and nothing else is needed.
   * If the temp directory is not writable, or on Windows its path contains a space, the pipeline falls back to the system's `ara+eng`. That loses the numeral model and lowers Arabic scan accuracy.
   * Old `docflow-tessdata-<hash>` temp folders (hard links) are not deleted after a model change.
8. **Model reproducibility.**
   * `ai-eval/train_arnum.py` regenerates the exact training lines.
   * The shipped model was trained in segments (6k, 30k, 60k, 100k iterations), so a fresh run gives an equivalent, not byte-identical, model. The shipped file is pinned by SHA-256 in a test.
9. **`tessdata_best` was not measured** (no approved source). It cannot fix the digit problem, which is a character-set limit.
10. **Synthetic data only.** All train/dev and pool documents are generated. Accuracy on real Arabic scans is unknown until D3 exists.
11. **Pool reproduction.** Rebuilding the development pool needs Arial for its `legacy`-profile documents (Windows), as the frozen D2 rebuild does.

---

### Reproduction (train/dev only)

```bash
# Tesseract with eng, ara and osd (any ara variant: the pinned model replaces it on Arabic pages)
python -m pytest -q ai/tests/test_arabic_ocr.py ai/tests/test_arabic_ocr_real.py
python -m pytest -q ai/tests
python ai-eval/d0_gate.py
python ai-eval/build_datasets.py --check
python ai-eval/arabic_ocr_dev.py build-pool --out /tmp/arabic_pool
python ai-eval/arabic_ocr_dev.py evaluate --pool /tmp/arabic_pool                 # final configuration
python ai-eval/arabic_ocr_dev.py evaluate --pool /tmp/arabic_pool --without numeral --without merge \
       --without fusion --without pinned-ara --without two-number-rule              # parts switched off
```

The last command switches off every AI-02-C part except the confidence-lookup fix, which has no switch. It therefore corresponds to the "confidence-lookup fix only" row, not to the original baseline.
