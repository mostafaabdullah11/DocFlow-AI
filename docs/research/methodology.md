# Research Methodology: AI Evaluation (AI-02-A, AI-02-L)

**Owner:** M2. **Protocol reviewer:** M6 (review pending). Applies to every number in [ai-evaluation-report.md](ai-evaluation-report.md). One command reproduces all of them:

```bash
python ai-eval/evaluate_final.py          # RQ1-RQ8, RQ10, RQ11 -> ai-eval/results/final/
make eval-final PYTHON=.venv/bin/python   # also rebuilds/verifies datasets and retrains models
```

Everything is offline and deterministic (fixed seeds, stable sort orders). Gemini is never called.

## 1. Datasets and splits

The datasets are described in [docs/ai/datasets.md](../ai/datasets.md). All are synthetic.

* **D1/D2 split by template** (train t0–4, dev t5–6, test t7–9). Test layouts are never seen by training, margin tuning or calibration. Generated sets follow the plan's 50/20/30 ratio.
* **The ranker trains on a separate pool** (240 train documents on t0–4, 96 dev documents on t5–6) rendered by the same library. Its margin (rules vs ranker) is tuned on the dev pool, and the isotonic calibration curves are fitted on the dev pool.
* **The intelligence sets** (D4, D5, D9, D10) have a dev split for tuning, and a test split. Their split assignment is decoupled from the class label (see datasets.md). D6 is test-only: its method has no fitted parameters.
* **D7 (forecasting)** got a **dev split** in the final completion pass: 30 further series (seed 77, ids `d7dev-*`). The 30 test series are byte-identical to before. The selection margin and the combination method were chosen on dev by `ai-eval/tune_forecasting.py`, and the test split was evaluated once afterwards.
* **The copilot model** (D8) has no dev split. Its temperature and decision rule are chosen on template-grouped 3-fold out-of-fold predictions of the training split. D8 has two M2-written test sets:
  * `test_internal` (128 questions) was read during the first error analysis, so it is **contaminated**.
  * `test_fresh` (90 questions, 10 out of scope) was written and frozen (hash `01b64bf5ad58c9c3`) **before** the lexicon and paraphrases were written, and none of its questions was read while writing them. Lexicon phrases that occur verbatim in either test set were removed.

  Neither is the RQ8 gate set: see [independent-evaluation-protocol.md](independent-evaluation-protocol.md).
* **Frozen manifests.** Every D1/D2 document and ground truth has a SHA-256 in `manifest.json`. `evaluate_final.py` refuses to run if `build_datasets.check()` reports a change. D4–D10 carry a file hash.
* **D3 (hand-made, team documents) does not exist yet**, so every result is on generator output. The independent D8 held-out half (M4/M6) does not exist yet either. `evaluate_final.py` evaluates both automatically once they are delivered in the format of [independent-evaluation-protocol.md](independent-evaluation-protocol.md) (`D3/manifest.json`, `D8_independent/d8_independent.json`).

## 2. Profiles (RQ1 ablation)

Set with `DOCFLOW_EXTRACTION_PROFILE`:
* `rules`: the AI-01 baseline;
* `rules+layout`: adds word boxes, evidence and the table reader;
* `rules+ranker`: adds the candidate ranker with the conservative fill/override policy;
* `rules+ranker+calibration`: adds calibrated confidences. Values are identical to `rules+ranker` by design.

Each document is read once, and the four profiles run on the same text.

## 3. Metrics

| Metric | Definition |
|---|---|
| Header-field accuracy | Over the 8 header fields with a non-null ground truth: correct / total. Values are compared after normalization (`ranker.same_value`: amounts as decimals, identifiers by `normalize_identifier`, text by matching key). Pooled (micro) over documents. |
| Spurious values | A value predicted for a field whose ground truth is null. Counted separately, and never hidden in the accuracy. |
| Row P/R/F1 | Predicted rows matched one-to-one to ground-truth rows. A match needs the same line total, and the same quantity and unit price where present. Description similarity is used to break ties. |
| Document success | The pipeline outcome is `SUCCESS`. |
| `po_reference` accuracy | Same rule, D1 + D2 documents (D0 has no PO-reference ground truth). |
| ECE | 10 equal-width bins on [0, 1]: Σ (n_b / N) · \|mean confidence_b − accuracy_b\|. Over fields of D0 + the D1/D2 test templates. |
| High-confidence error rate | Wrong values whose calibrated confidence is ≥ 0.80, divided by all values with calibrated confidence ≥ 0.80. |
| IoU | Area(A ∩ B) / Area(A ∪ B) of the evidence box and the generator's box (normalized page coordinates). Counted for correctly extracted header values and rows that have a ground-truth box. |
| Anomalies (RQ4) | Per signal: precision and recall over test scenarios. Exact match: the predicted signal set equals the expected one. Near-miss false alarms on scenarios built just under a threshold. |
| Duplicates (RQ5) | A pair is flagged when any basis fires. Precision and recall of "is a duplicate", plus basis accuracy. Baseline: the existing exact rules (same SHA-256, or byte-identical supplier name and number). |
| Matching (RQ6) | Top-1 / top-3 accuracy over groups with a correct PO. Precision of "strong" suggestions. Strong suggestions on groups without an answer. |
| Forecasting (RQ7) | sMAPE = mean(2·\|a − f\| / (\|a\| + \|f\|)) × 100 on the last 3 months of each series (hold-out), MAE secondary. Win rate against the last-value baseline. 80% interval coverage. |
| Copilot (RQ8) | Intent accuracy and macro-F1, by language. Rejection of out-of-scope questions. |
| Mail (RQ10) | Macro-F1 over the 10 classes present, accuracy, ECE, review-required rate, injection flags, forward detection. Keyword baseline reported alongside. |
| Semantic matching (RQ11) | recall@1 / recall@3 by group kind (cross-language vs same-language), rules vs hybrid. ROC-AUC and ECE of the calibrated confidence. Precision of AUTO decisions. No-answer groups never auto-associated. |

## 4. Statistics

* **95% bootstrap confidence intervals**: percentile bootstrap, 1,000 resamples, seed 2026 (`ai.mlcore.bootstrap_ci`). Resampling is over **documents**: the interval is for the mean per-document accuracy, so it can sit slightly off the pooled point estimate. For RQ3 the resampling unit is the field, and for RQ7 it is the series.
* **McNemar test** (exact binomial, two-sided): paired correctness of `rules` vs `rules+ranker`. **Deviation:** the plan names document correctness as the pairing unit. With few documents per group, the test is run on paired **field** correctness (all D0/D1/D2 fields with a ground truth). Fields of one document are not independent, so the p-value is optimistic.
* No multiple-comparison correction is applied. The ablation is descriptive.

## 5. Reporting rules

1. Every number in the report comes from `ai-eval/results/final/*.json` of the final run. It is copied, never recomputed by hand.
2. Results are reported as measured, including missed gates. **No test-split result is used to choose a parameter.**
3. When a fix is made after looking at results, the report says so and states what changed, as the plan's "analyse → fix → re-run" cycle allows. The earlier number is reported too.
4. Errors are analysed from the per-field error list (`rq1_extraction.json → errors`), each with an automatic cause and a manual explanation.
5. Synthetic data, generator bias and missing external data are stated as threats to validity.

## 6. Freezing

The plan freezes test sets at milestone IM2. In this repository the D1/D2 manifests were frozen when they were built. D4, D5 and D9 were **regenerated once** after the split/label correlation was found (see datasets.md). That happened before the final run, and no model or threshold was tuned on their test splits. M6 should review this protocol and then treat the current manifests as frozen.
