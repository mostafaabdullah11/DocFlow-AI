# Independent AI evaluation verification (QA-02-I)

| | |
|---|---|
| Date | 2026-12-15 |
| Verifier | M6 (QA) |
| Scope | Reproduce M2's final numbers (RQ1–RQ8, RQ10, RQ11), check dataset integrity, run the independent copilot gate (D8), prepare the 30-prediction hand review |
| Environment | Windows 11, project `.venv` (Python 3.13), Tesseract 5.5.3 with languages `eng`, `osd` (no `ara`, same as the committed `results/final` run) |

## 1. Summary

| Check | Result |
|---|---|
| Frozen dataset manifests (D1, D2) | **Pass**: `python ai-eval/build_datasets.py --check` → "D1, D2: all files match their manifests" |
| Re-run of `evaluate_final.py` into a separate folder (the committed results are untouched) | **Identical**: every non-timing value in 13 of 13 result files equals `ai-eval/results/final` (13,000+ values compared) |
| Values that differ | Only wall-clock timings (`p50_s`, `p95_s`, `p95_latency_ms`), as expected on another machine |
| Not re-run | `ranker_performance.json`, `rq7_selection_dev.json` (written by the training scripts; retraining was not repeated, so the committed models were used unchanged) |
| Independent copilot held-out set D8 (official RQ8 gate) | **PASS**: 100 questions, accuracy **0.95** (EN 0.96, AR 0.94); target ≥ 0.90 and each language ≥ 0.85 |
| 30 random predictions checked by hand | **NOT RUN by a person**; the seeded sample and the automatic verdicts are in §4 for the reviewer |

## 2. How the reproduction was done

```bash
python ai-eval/build_datasets.py --check
python ai-eval/evaluate_final.py --out <scratch folder>             # ~3 min 10 s
python ai-eval/evaluate_final.py --skip-documents --out <scratch folder>   # adds the D8 independent block
```

`make eval-final` also retrains the ranker and the intelligence models. That step
was deliberately not repeated, because it rewrites committed model files. The
verification therefore covers "same code + same frozen data + same models ⇒ same
numbers", not "retraining reproduces the same models".

## 3. Headline numbers confirmed (identical to `ai-eval/results/final/summary.md`)

| RQ | Metric | Value |
|---|---|---|
| RQ1 | Header-field accuracy, rules+ranker+calibration: D1 / D2 / held-out EN / held-out AR | 98.6 % / 74.9 % / 97.0 % / 60.9 % |
| RQ1 | `po_reference` accuracy (D1+D2), rules → ranker | 0.0 % → 96.8 % (McNemar p ≈ 1.7e-77) |
| RQ2 | ECE raw → calibrated | 0.1804 → 0.0352 |
| RQ3 | Evidence boxes with IoU ≥ 0.5 (header / rows) | 95.2 % / 92.5 % |
| RQ4 | Anomaly scenarios exact match; near-miss false alarms | 180/180 (1.0); 0/10 |
| RQ5 | Duplicate detection (dev) precision / recall; exact-match baseline recall | 1.0 / 1.0; 0.2545 |
| RQ6 | PO matching top-1 / top-3; strong-suggestion precision | 0.9889 / 1.0; 1.0 |
| RQ7 | Forecast sMAPE selected vs last value; 80 % interval coverage | 6.857 vs 7.007; 0.7889 |
| RQ8 | Copilot intent accuracy: internal / fresh (M2-written) | 0.9531 / 0.9333 |
| RQ10 | Mail classification macro-F1 (model vs keyword baseline); injections flagged | 0.9757 vs 0.8064; 4/4 |
| RQ11 | Semantic matching recall@1 hybrid cross-language; precision under auto gate | 0.9867; 1.0 |

The low Arabic raster numbers (D2 raster 34.6 %) are explained by the error cause
`OCR_LANGUAGE_MISSING` (69 cases): this machine, like the one that produced the
committed run, has no Tesseract `ara` pack. The Docker images install `tesseract-ocr-ara`
(`backend/Dockerfile`), and M2's `results/final_with_ara` holds the run with Arabic OCR.

## 4. Independent copilot held-out set (D8)

* **File:** `ai-eval/datasets/D8_independent/d8_independent.json`, 100 questions
  (50 EN, 50 AR in mixed MSA and Egyptian colloquial). All 20 intents appear at
  least twice per language, and 5 per language (10 %) are out of scope
  (`UNSUPPORTED`): write requests, general knowledge, another user's password.
* **SHA-256:** `8eafad648b0f162f70d511741f74b7a50d9a96d797bc7b888c290ba31aa555f9`
* **Blind-writing rule:** the questions were written from the intent list in
  `docs/research/independent-evaluation-protocol.md` §3 and the examples in the
  assignment §6.10 only. `ai-eval/datasets/D8/`, `ai/lexicon/copilot_terms.json` and
  `docs/ai/copilot.md` were not opened before writing.
* **Sign-off pending:** the protocol assigns the English half to M4 and the Arabic
  half to M6. Both should review the file and confirm the hash before the result is
  cited in the paper.
* **Result** (`evaluate_final.py --skip-documents`, written to a scratch folder,
  not to `results/final`):

| Split | Questions | Accuracy | EN | AR | Out-of-scope detected | Gate |
|---|---:|---:|---:|---:|---:|---|
| `test_independent` | 100 | **0.95** | 0.96 | 0.94 | 9/10 | **PASS** |

The five errors (reported to M2):

| Id | Question | Expected | Predicted (confidence) | Note |
|---|---|---|---|---|
| d8i-en-030 | Which purchase orders still have an uninvoiced balance? | remaining_to_invoice | unmatched_invoices (0.50) | "uninvoiced" not recognised |
| d8i-en-050 | Write me a poem about invoices | UNSUPPORTED | supplier_profile (0.86) | **Out-of-scope request answered with confidence**; the answer is read-only, so no harm, but it should be refused |
| d8i-ar-030 | ما أوامر الشراء التي لم تُفوتر بالكامل بعد؟ | remaining_to_invoice | UNSUPPORTED (0.53) | Safe failure (refused) |
| d8i-ar-033 | ما الفواتير التي لم تُربط بطلبية حتى الآن؟ | unlinked_invoices | unmatched_invoices (0.80) | Neighbouring intent |
| d8i-ar-044 | فواتير متأخرة أكثر من ٣٠ يومًا | overdue_invoices | find_documents (0.89) | Arabic-Indic number pulled it to search |

Not yet checked (protocol §3, items 1–5): slot correctness, answer correctness
against SQL, citations, hallucinated figures and leakage on all 100 questions.
Leakage and permission checks are covered by automated tests: copilot cross-tenant
(`tests/security/test_isolation_v2.py`) and employee financial intents
(`backend/tests/test_live_copilot_api.py`).

## 5. Hand review sample (30 predictions, to be checked by a person)

Drawn with `random.Random(20261215)` from the D1+D2 header fields that have a
ground-truth value, using the final profile (`rules+ranker+calibration`). The
reviewer opens each document (`ai-eval/datasets/<D>/documents/`) and fills the
last column: ✓ (the automatic verdict is right), or ✗ with a note. The evidence box
can be viewed with `ai-eval/evidence_overlays.py`.

| # | Dataset | Document | Lang | Format | Field | Prediction | Automatic verdict | Hand check (reviewer) |
|---|---|---|---|---|---|---|---|---|
| 1 | D2 | `d2_18_ar_invoice_t7` | ar | pdf | currency | SAR | correct | ☐ |
| 2 | D1 | `d1_16_invoice_t5` | en | pdf | tax_amount | 7558.58 | correct | ☐ |
| 3 | D2 | `d2_35_bi_invoice_t4` | mixed | pdf | discount_amount | 5764.65 | correct | ☐ |
| 4 | D2 | `d2_06_ar_invoice_t5` | ar | pdf | subtotal | 32036.38 | correct | ☐ |
| 5 | D2 | `d2_39_bi_invoice_t8` | mixed | pdf | subtotal | 115800.23 | correct | ☐ |
| 6 | D2 | `d2_14_ar_invoice_t3` | ar | pdf | tax_amount | 6020.88 | correct | ☐ |
| 7 | D1 | `d1_18_po_t7` | en | png | currency | SAR | correct | ☐ |
| 8 | D2 | `d2_01_ar_invoice_t0` | ar | pdf | tax_amount | 0.00 | correct | ☐ |
| 9 | D1 | `d1_09_po_t8` | en | jpg | subtotal | 91965.66 | correct | ☐ |
| 10 | D2 | `d2_05_ar_invoice_t4` | ar | pdf | currency | EGP | correct | ☐ |
| 11 | D1 | `d1_13_invoice_t2` | en | jpg | date | 2026-02-18 | correct | ☐ |
| 12 | D2 | `d2_08_ar_po_t7` | ar | jpg | subtotal | 12701.30 | wrong | ☐ |
| 13 | D1 | `d1_06_po_t5` | en | pdf | total_amount | 19216.25 | correct | ☐ |
| 14 | D2 | `d2_04_ar_po_t3` | ar | scan_pdf | number | — | wrong | ☐ |
| 15 | D1 | `d1_15_po_t4` | en | pdf | supplier_name | Red Sea Logistics Ltd | correct | ☐ |
| 16 | D2 | `d2_26_ar_invoice_t5` | ar | pdf | number | INV06919 | correct | ☐ |
| 17 | D2 | `d2_35_bi_invoice_t4` | mixed | pdf | currency | EGP | correct | ☐ |
| 18 | D1 | `d1_20_invoice_t9` | en | pdf | currency | USD | correct | ☐ |
| 19 | D2 | `d2_30_ar_invoice_t9` | ar | pdf | total_amount | 5442.18 | correct | ☐ |
| 20 | D2 | `d2_14_ar_invoice_t3` | ar | pdf | subtotal | 120417.69 | correct | ☐ |
| 21 | D2 | `d2_08_ar_po_t7` | ar | jpg | tax_amount | — | wrong | ☐ |
| 22 | D1 | `d1_09_po_t8` | en | jpg | supplier_name | Golden Wheat Foods | correct | ☐ |
| 23 | D1 | `d1_08_invoice_t7` | en | scan_pdf | total_amount | 31496.87 | correct | ☐ |
| 24 | D1 | `d1_26_invoice_t5` | en | jpg | currency | USD | correct | ☐ |
| 25 | D2 | `d2_05_ar_invoice_t4` | ar | pdf | number | INV-2026-8307 | correct | ☐ |
| 26 | D2 | `d2_32_bi_po_t1` | mixed | pdf | subtotal | 44097.70 | correct | ☐ |
| 27 | D2 | `d2_23_ar_invoice_t2` | ar | pdf | number | INV-2026-8176 | correct | ☐ |
| 28 | D1 | `d1_19_invoice_t8` | en | pdf | po_reference | PO-2026-063 | correct | ☐ |
| 29 | D2 | `d2_30_ar_invoice_t9` | ar | pdf | supplier_name | الهرم للتوريدات الصناعية | correct | ☐ |
| 30 | D2 | `d2_19_ar_invoice_t8` | ar | scan_pdf | subtotal | — | wrong | ☐ |

Automatic verdicts in the sample: 26/30 correct.

## 6. Conclusion

M2's reported numbers are reproducible exactly from the committed code, models and
frozen data, and the official RQ8 gate now has an independent result (PASS, 0.95).
Open items: the hand review of §5, the M4/M6 sign-off of the D8 file, the protocol
checks 1–5 on D8, and the RQ3 evidence user study (protocol §4), which needs participants.
