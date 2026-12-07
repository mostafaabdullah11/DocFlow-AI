# ai-eval

Owned by M2: synthetic/authorized samples, ground truth and evaluation results.

> **All documents here are synthetic evaluation data.** They were generated for
> this project. Scores on them measure regression and behaviour on these layouts
> only; they are not evidence of real-world accuracy.

## What is here

```text
ai-eval/
├── documents/          21 evaluation documents: 15 PDF, 3 PNG, 3 JPG
├── ground_truth/       one JSON per document (+ sample_invoice.json, see below)
├── results/            CURRENT results (AI-01 remediation, 2026-11-30)
│   ├── evaluation_rules_only.json / .md   full metrics, per field, error causes
│   ├── predictions/rules_only/            every ExtractionResult, as returned
│   └── preprocessing_comparison.json      measured OCR preprocessing variants
├── reports/            earlier results on the first 15 PDFs (historical)
│   ├── baseline_15.json   all 15 documents, before the extraction fixes
│   └── final_15.json      all 15 documents, after the fixes
├── generate_dataset.py     reproducible generator for documents 6-21
├── evaluate.py             comprehensive evaluation (AI-01 deliverable)
├── compare_preprocessing.py  preprocessing measurement (AI-01 M2-8)
├── stress_evaluate.py      all 21 fixtures re-scanned with seeded degradations;
│                           confidence vs correctness (docs/ai/evaluation.md)
├── make_samples.py         Backend handoff samples in docs/ai/samples/
└── scan_robustness.py      stress test with scans that are not in the dataset
```

`ground_truth/sample_invoice.json` belongs to the root-level `sample_invoice.pdf`
used by `python -m ai.evaluation`; it has no document in `documents/` and is not
part of the dataset.

Methodology, metric definitions and current numbers: [docs/ai/evaluation.md](../docs/ai/evaluation.md).

## The 21 documents

14 invoices, 7 purchase orders, 54 item rows (original 11 + generated 43).
Formats: 12 searchable PDFs, 3 scanned PDFs, 3 PNG, 3 JPG (clear and degraded).

| # | File | Type | Scenario |
|---|---|---|---|
| 1 | `invoice_with_items_01` | INVOICE | Baseline text invoice, three items |
| 2 | `invoice_scanned_02` | INVOICE | **Scanned** (image-only), OCR |
| 3 | `invoice_alt_layout_03` | INVOICE | Vendor / Invoice Reference / Issued On labels |
| 4 | `po_01` | PO | Baseline purchase order |
| 5 | `po_two_column_02` | PO | Two-column header; Delivery Date next to Order Date |
| 6 | `invoice_discount_04` | INVOICE | Discount + VAT; Issue Date vs Due Date; `29 Oct 2026` |
| 7 | `invoice_multiline_05` | INVOICE | Labels with the value on the next line |
| 8 | `invoice_european_06` | INVOICE | **European numbers** (`1.234,50`, `250,00`), `17.10.2026` |
| 9 | `invoice_scanned_rotated_07` | INVOICE | **Scanned**, 1.5° tilt, pixel noise and dust |
| 10 | `invoice_multipage_08` | INVOICE | **Two pages**, repeated heading and table heading |
| 11 | `invoice_noisy_09` | INVOICE | Distractors: customer, other references, due date, `Total Quantity` |
| 12 | `invoice_table_columns_10` | INVOICE | Item table drawn with real column coordinates |
| 13 | `po_discount_03` | PO | Discount + tax; Order Date vs Delivery Date |
| 14 | `po_multipage_04` | PO | **Two pages**, repeated heading, table continues |
| 15 | `po_scanned_05` | PO | **Scanned**, grayscale, blur, low contrast, uneven light, dust |
| 16 | `invoice_png_clear_11.png` | INVOICE | **PNG**, clear, `VAT (15%)` label |
| 17 | `invoice_jpg_clear_12.jpg` | INVOICE | **JPG**, clear, **quantity-first** table, `3 Nov 2026` |
| 18 | `invoice_jpg_lowq_13.jpg` | INVOICE | **JPG, degraded** (140 dpi, blur, noise, tilt, q=55), **wrapped descriptions**, discount |
| 19 | `invoice_png_lowq_14.png` | INVOICE | **PNG, degraded** (120 dpi, noise, low contrast), **price-before-quantity**, European amounts |
| 20 | `po_png_clear_06.png` | PO | **PNG**, clear, four rows, delivery-date distractor |
| 21 | `po_jpg_lowq_07.jpg` | PO | **JPG, degraded** (150 dpi, blur, noise, q=50), wrapped descriptions |

* Scanned (image-only, no embedded text, OCR required): 2, 9, 15; images: 16-21.
* Multipage: 10, 14.
* Unusual number formatting: 8 (European); 6, 11, 13 contain discounts.

The dataset contains 25 new item rows, so the total is 36. (An earlier brief
quoted 26 / 37; the specified fixtures add up to 25 / 36, which the tests assert.)

## Regenerating documents 6-21

```powershell
python ai-eval/generate_dataset.py            # create missing fixtures only
python ai-eval/generate_dataset.py --check    # verify existing files, write nothing
python ai-eval/generate_dataset.py --force    # regenerate the generated fixtures
```

* The specification (header values, items, layouts, scan parameters) is written
  by hand in `FIXTURES` and is independent of the extraction pipeline. Ground
  truth is derived from it, never from predictions.
* Only the generated fixtures are ever written. The five original documents are
  protected, existing files are left alone unless `--force` is given, and scan
  noise uses fixed seeds, so reruns give identical pixels.
* The generator checks the specification itself: row arithmetic, row sum =
  subtotal, subtotal - discount + tax = total, printed date = ground-truth date,
  schema validity, page counts, scans really image-only.

## Running the evaluation

```powershell
python ai-eval/evaluate.py                 # all metrics, writes ai-eval/results/
python ai-eval/compare_preprocessing.py    # OCR preprocessing variants
python ai-eval/stress_evaluate.py          # 105 degraded copies, confidence audit
python -m ai.batch_evaluation              # the original summary report (below)
```

The default is Rules Only: it is deterministic and makes no Gemini calls, and it
never reads `.env`. Live modes read `<project>/.env` (or `--env-file`) only after
`--mode hybrid` / `--mode gemini_only` was given. OCR needs Tesseract. `--mode gemini_only`
and `--mode hybrid` use the live Gemini API; see
[docs/ai/hybrid-extraction.md](../docs/ai/hybrid-extraction.md) for configuration
and cost notes.

```powershell
python -m ai.batch_evaluation                                   # rules only, offline
python -m ai.batch_evaluation --report ai-eval/reports/rules_only_15.json
python -m pytest -q ai\tests                                    # all tests, no network
python ai-eval/scan_robustness.py                               # scan stress test, offline

# live Gemini (spends API calls; every attempt is counted in a ledger and capped)
$env:DOCFLOW_LLM_MODEL = "gemini-3.5-flash-lite"                # this shell only
python -m ai.batch_evaluation --mode hybrid `
    --cache ai-eval/reports/gemini_replay_cache.json `
    --usage-log ai-eval/reports/gemini_usage_ledger.jsonl --call-budget 40 `
    --price-input-per-million 0.30 --price-output-per-million 2.50 `
    --report ai-eval/reports/hybrid_15.json
python -m ai.batch_evaluation --mode gemini_only --cache ai-eval/reports/gemini_replay_cache.json
```

The replay cache sends each document to Gemini once and reuses the response, so
Hybrid and Gemini-only are compared on identical Gemini output at one request per
document. Replayed documents are reported as `cached` with zero live attempts.

## Reading the metrics

* **Header accuracy / recall** = correct fields / fields expected in ground truth.
  **Precision** = correct / fields the pipeline produced. A field that is
  `null` in ground truth and `null` in the prediction counts for neither.
* **Row precision / recall / F1**: a row is correct only if description,
  quantity, unit price and line total all match; rows are aligned by `line_no`.
  **Field accuracy** is per item field.
* **Outcome** (`SUCCESS` / `PARTIAL` / `FAILED`) and **correctness** are
  different things. `SUCCESS` means the pipeline found nothing wrong (all core
  header fields and rows present, no contradiction between extracted numbers);
  it does not mean every value is right. The report lists both.
* `DOCUMENTS FULLY CORRECT` counts documents whose header and rows all match.

## Results (synthetic data, Rules Only)

| Metric | Before fixes | After fixes |
|---|---:|---:|
| Documents evaluated | 15 | 15 |
| Documents fully correct | 11 | 15 |
| Header accuracy | 92.59% | 100.00% |
| Header precision | 99.01% | 100.00% |
| Header recall | 92.59% | 100.00% |
| Expected rows | 36 | 36 |
| Correct rows | 32 | 36 |
| Row precision | 94.12% | 100.00% |
| Row recall | 88.89% | 100.00% |
| Row F1 | 91.43% | 100.00% |
| Field accuracy | 91.67% | 100.00% |

The full results are in `reports/baseline_15.json` and `reports/final_15.json`.

The fixes were developed while looking at these same 15 documents, so 100% here
is a regression baseline, not a generalization claim.

## Results by extraction mode (live Gemini, synthetic data)

Same 15 documents, same ground truth, same metric definitions. Gemini model
`gemini-3.5-flash-lite` (the configured `gemini-3.8-flash` was unavailable for
the early attempts, see below). Reports: `rules_only_15.json`, `gemini_only_15.json`,
`hybrid_15.json`.

| Metric | Rules only | Gemini only | Hybrid |
|---|---:|---:|---:|
| Header accuracy / precision / recall | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% |
| Row precision / recall / F1 | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% |
| Item field accuracy | 100% | 100% | 100% |
| Fully correct documents | 15/15 | 15/15 | 15/15 |
| Execution status | 15 RULES_ONLY | 15 GEMINI_ONLY | 15 HYBRID_COMPLETED |
| Documents flagged for review | 1 | 1 | 1 |
| Average document latency (wall clock) | 119 ms | 114 ms (replayed, not representative) | 3,478 ms (3 of 15 replayed) |
| Average Gemini request latency | - | 3,730 ms | 3,730 ms |
| Gemini API requests (live) | 0 | 0 new (15 replayed, shared with Hybrid) | 15 (3 + 12), 0 failed, 0 retries |
| Tokens, 15 documents (in / out / thinking) | 0 | shared | 7,775 / 7,787 / 0 |
| Estimated cost, paid-tier list price | $0 | $0 new | about $0.022 |

* **The three modes tie.** The 15 documents are clean enough that rules alone
  already score 100%, so this table cannot show an advantage for Gemini or Hybrid.
  Do not read it as evidence that Gemini adds nothing, or that it adds something.
* The Hybrid average includes 3 documents served from the cache, so it understates
  a fully live run; rules and OCR time (about 0.1 s) plus the average Gemini request
  (about 3.7 s) gives roughly 3.9 s per document.
* Cost is an estimate from token counts and the list price ($0.30 / 1M input,
  $2.50 / 1M output, <https://ai.google.dev/gemini-api/docs/pricing>, fetched
  2026-10-30). The billed amount is not visible to this project, and the free tier
  may apply.
* Across the whole session the ledger (`gemini_usage_ledger.jsonl`) holds **39
  attempts** under the 40-attempt budget: 32 successful generations, 6 failed
  generations and 1 metadata call. Estimated paid-tier cost of all successful
  calls: about $0.045.

### Noisy scans: does Gemini help?

12 mild-noise scan variants that are not in the dataset (2 scanned layouts, tilt
-2/0/+2 degrees, seeds 101/102), one live request per variant, all three modes on
the same OCR text. Report: `scan_robustness_hybrid_sample.json`.

| | Rules only | Hybrid | Gemini only |
|---|---:|---:|---:|
| Fully correct (live run) | 8/12 | 10/12 | 11/12 |
| Fully correct after the OCR-confidence conflict rule, same Gemini responses replayed | 8/12 | 11/12 | 11/12 |
| Wrong and not flagged anywhere (silent), final code | 1 | 1 | 1 |
| Wrong and flagged (outcome or review), final code | 3 | 0 | 0 |
| Correct but flagged for review, final code | 4 of 8 | 7 of 11 | 7 of 11 |

* **Where Gemini helped:** in two variants the rules missed the date entirely
  (`PARTIAL`) and Gemini recovered it, giving a correct Hybrid result. In a third,
  the rules read `Al Noor Electronics 0` (a speck read as a digit) and Gemini
  returned the clean name; Hybrid refused to pick Gemini silently, then settled the
  conflict because the `0` had very low OCR confidence (22/100).
* **Where nothing helped:** `Nile-Packaging` (a misread space) was read identically
  by all three modes and passed with no flag. Gemini receives the same OCR text, so
  it cannot repair a character the OCR got wrong.
* **Sample size and bias:** 12 variants, so 1 to 3 variants separate the modes: a
  direction, not a significant difference. The OCR-confidence conflict rule was
  found on this very sample, so the "after" row is optimistic.
* The flag is noisy: 7 of the 11 correct Hybrid results were flagged for review
  because some word had low OCR confidence.

Rules-only on the full default stress set (80 variants, offline, report
`scan_robustness_rules_only_80.json`):

| Noise | Fully correct | Wrong and silent | Wrong and flagged | Correct but flagged |
|---|---:|---:|---:|---:|
| mild (40) | 22 | 2 | 16 | 9 |
| heavy (40) | 6 | 0 | 34 | 5 |

## Known limitations

* **Scans outside the dataset are much less reliable than the two scanned
  fixtures.** `scan_robustness.py` re-renders the scanned layouts with other
  tilts, noise seeds and noise levels; the rules-only table above is the current
  measurement (22 of 40 mild, 6 of 40 heavy fully correct, against 1 and 0 before
  the earlier fixes). These are synthetic noise models; real scans will differ.
* **A wrong OCR read can still be reported without a flag.** OCR word confidence
  now flags most of them (2 silent errors in 80 variants, against 13 wrong-but-
  `SUCCESS` results before), but only when the OCR engine itself was unsure. A
  character read confidently and wrongly, such as `Nile-Packaging`, still passes,
  and Gemini cannot fix it because it receives the same text.
* **The review flag is noisy** on degraded scans: in the rules-only set 9 of the 22
  correct mild results and 5 of the 6 correct heavy results were flagged anyway.
* Rows whose quantity is unreadable, or carries a glued minus sign, are dropped
  rather than guessed; the subtotal/total cross-check then marks the document
  `PARTIAL`.
* A single separator followed by exactly three digits (`1,500`, `1.500`) is read
  as a thousands separator. Three-decimal currencies are outside the MVP schema
  (two decimal places).
* Skew: tilts of 1.8-6 degrees are levelled by the deskew preprocessing step;
  smaller tilts are left to Tesseract (measured: re-rotating them hurt). 90/180
  degree rotation is not corrected. (This note is from the original scan study;
  current measurements are in docs/ai/evaluation.md.)
* A table is recognized by its heading line, which must contain a description-like
  word (description / item / product), a quantity word (qty / quantity), a price
  word (unit price / price) and a total word (total / amount), in that order.
  Rows must end with quantity, unit price and line total.
* Stacked labels without a colon (a label line with no `:` above its value) are
  not read; the colon is required.
* Tables are read as one text line per row. This works for PDFs whose cells share
  a baseline (document 12), but not for layouts where cells of one row are not
  on the same line.
