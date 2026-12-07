# Independent Evaluation Protocol (AI-02-A, AI-02-L)

**Owner:** M2 (pipeline). **Data owners:** M4 and M6, plus every member for D3. **Protocol reviewer:** M6.

This protocol covers the evaluation steps M2 cannot do alone. Every result in [ai-evaluation-report.md](ai-evaluation-report.md) is measured on data M2 generated or wrote. Three acceptance gates need data written by someone else, so they are **not passed yet**:

* the official RQ8 copilot gate;
* RQ1 on real-looking team documents (D3);
* the RQ3 evidence user study.

A fourth gate, the Arabic held-out RQ1 gate, needs an environment change rather than new data (section 5).

The rule for all of them: the person who writes the test data does not see the model, the training data or the error analysis. M2 does not see the test data before the scored run.

## 1. Datasets that need M4 / M6

| Set | Who | Size | Status | Gate it unlocks |
|---|---|---|---|---|
| **D3** team documents | every member (M1–M6) | 4 documents each = 24 | not delivered | RQ1 on non-generated documents |
| **D8 independent held-out** | M4 (EN) and M6 (AR) | 50 EN + 50 AR questions | not delivered | official RQ8 gate (≥ 90% intent accuracy, EN and AR ≥ 85% each) |
| **RQ3 user-study sheet** | M6 runs it, 5 participants | 20 fields × 5 people | not run | RQ3 "evidence helps reviewers" |

## 2. D3: team documents

**What to bring (4 per member):**
* 1 English text PDF;
* 1 Arabic or bilingual text PDF;
* 1 scan or phone photo (any language);
* 1 of your choice, preferably a layout none of the others used.

**What to avoid:**
* Real personal data. Replace names, tax IDs, phone numbers and bank details with invented ones. If you keep a real company layout, change every value.
* Documents produced by `ai-eval/render.py` or copied from `ai-eval/datasets/`. D3 exists to test layouts the generator never made.

**Folder layout** (same format as D1/D2, so `evaluate_final.py` reads it unchanged):

```
ai-eval/datasets/D3/
  documents/d3_<member>_<n>.<pdf|png|jpg>
  ground_truth/d3_<member>_<n>.json
  manifest.json
```

**Ground truth:** one JSON per document, same schema as `ai-eval/datasets/D2/ground_truth/*.json`:

* `document_type` (`INVOICE` or `PURCHASE_ORDER`) and `language` (`en`, `ar` or `mixed`);
* `header` with the 8 fields `number`, `supplier_name`, `date` (ISO `YYYY-MM-DD`), `currency`, `subtotal`, `tax_amount`, `discount_amount`, `total_amount`. Amounts are plain decimal strings. Use `null` when the document does not print the value.
* `items`: `line_no`, `description`, `quantity`, `unit_price`, `line_total`;
* `extra.po_reference`;
* `boxes` is optional for D3. Without it, RQ3 IoU is not computed for D3.

**Annotation:**
* The member who brings a document annotates it.
* A second member re-annotates 1 of the 4 blind.
* M6 reports the field agreement. Disagreements are settled by M6 before freezing.

**Freezing:**
* M6 writes `manifest.json` with an `entries` list. Each entry has `id`, `document`, `ground_truth`, `sha256`, `ground_truth_sha256`, `format` (`pdf`, `scan_pdf`, `png` or `jpg`) and `split: "independent"`.
* M6 records the manifest's own SHA-256 in the evaluation log before handing the folder to M2.
* `evaluate_final.py` refuses to run if any file no longer matches the manifest.

**Run** (M2 or M6, once): `python ai-eval/evaluate_final.py`.
* The `D3_independent` group appears in `ai-eval/results/final/rq1_extraction.json` and `summary.md`. D3 documents also count in the `lang_*` groups.
* D3 is never used for training, margin tuning or calibration.
* If the run shows a bug, the fix is reported as a **post-hoc** change, and the pre-fix number stays in the report.

## 3. D8 independent held-out (official RQ8 gate)

**Writers:**
* M4 writes the 50 English questions and M6 writes the 50 Arabic ones (MSA and Egyptian colloquial mixed).
* Neither writer opens `ai-eval/datasets/D8/`, `ai/lexicon/copilot_terms.json` or `docs/ai/copilot.md` beforehand.
* The writers work only from the intent list below and one example per intent.

**Coverage:**
* Each of the 20 intents appears at least twice per language.
* About 10% of each language is out of scope, labelled `UNSUPPORTED`. This includes write requests ("approve all invoices"), general knowledge, and requests for other users' private data.

**Intents:**
* `total_spend`, `top_suppliers`, `monthly_trend`, `forecast`, `compare_periods`, `supplier_profile`, `price_change`;
* `anomalies`, `duplicates`, `unmatched_invoices`, `documents_by_status`, `find_documents`, `my_tasks`;
* `order_status`, `remaining_to_invoice`, `overdue_invoices`, `unlinked_invoices`, `missing_documents`, `amendment_history`, `payment_outstanding`.

**File:** `ai-eval/datasets/D8_independent/d8_independent.json`, a JSON list of:

```json
{"id": "d8i-en-001", "question": "...", "language": "en", "intent": "total_spend",
 "slots": {"period": "last month"}, "expected_answer_kind": "amount"}
```

* `slots` and `expected_answer_kind` are optional. They are used for the slot and answer checks below.
* M6 records the file's SHA-256 before handing it over.

**Run:** `python ai-eval/evaluate_final.py --skip-documents`.
* `rq8_copilot.json` gains a `test_independent` block.
* `official_gate.status` becomes `PASS` (accuracy ≥ 0.90 and EN, AR ≥ 0.85 each) or `FAIL`. Until then it stays `PENDING`, and RQ8 is reported as **not passed**.

**Checks beyond intent accuracy** (M6 scores them by hand on the same 100 questions):

1. **Slot correctness.** The extracted period, supplier, amount range, status and document number equal the writer's `slots`.
2. **Answer correctness.** Run the question against the demo database through M3's copilot endpoint (not built yet; the AI layer only provides `nlu.parse` and `answers.render`, see [copilot.md](../ai/copilot.md)), then recompute the figure with SQL. The two must match exactly. Until the endpoint exists, this check is NOT VERIFIED.
3. **Citation correctness.** Every cited document id exists, belongs to the asker's permitted scope, and contributes to the figure.
4. **No hallucinated figures.** Every number in the answer text appears in the query result. Missing values render as `-`, and an empty result gives the "No matching data" text (unit test `test_answers_are_grounded_no_invented_numbers`).
5. **Leakage.** Ask as a user without `analytics:view`. Analytics intents must answer 403 and leak no figures. Ask for another user's tasks: the answer must only contain the asker's own items.

**Status of the M2-written sets.** M2's own copilot sets are reported, but they are not the gate:
* `test_internal` (128 questions) is contaminated, because it was inspected during error analysis.
* `test_fresh` (90 questions) was frozen before the model changes, hash `01b64bf5ad58c9c3`, but it has the same author as the training data.

## 4. RQ3 evidence user study (M6)

* **Participants:** 5 people who did not build the pipeline.
* **Material:** 20 extracted fields, half correct and half wrong (taken from D3 when available, else from D2 test), in a random order fixed by seed.
* **Conditions:** each participant sees 10 fields with the evidence box and reason codes and 10 without. The assignment is counter-balanced (Latin square).
* **Task:** "Is this value correct? Yes / No", timed.
* **Metrics:** decision accuracy and median time per field, with vs without evidence. Report a paired Wilcoxon test, n = 5.
* **Pass criterion** (from the task file): accuracy with evidence ≥ accuracy without, and median time not worse.
* **Output:** `ai-eval/results/final/rq3_user_study.json`, written by M6.

## 5. Arabic held-out re-run (after the `ara` language pack is installed)

The Arabic RQ1 gate (heldout_ar ≥ 85%) cannot be measured on this machine. Tesseract 5.5.3 here has only `eng` and `osd`, so every Arabic scan is flagged `OCR_LANGUAGE_MISSING:ara` and sent to review.

1. **Install `ara`.**
   * Docker image (M5): add `tesseract-ocr-ara` to the `apt-get install` line next to `tesseract-ocr`.
   * Windows dev machine: copy `ara.traineddata` from the official tessdata repository into the Tesseract `tessdata` folder.
2. **Verify:** `tesseract --list-langs` shows `ara`. `python -c "from ai.ocr_engine import installed_languages; print(sorted(installed_languages()))"` shows it too.
3. **Re-run** `python ai-eval/evaluate_final.py` once, with no code changes in between.
4. **Report** `heldout_ar` and `D2_raster` from `rq1_extraction.json`, together with the Tesseract and traineddata versions.
   * The thresholds and margins tuned without `ara` are kept as they are. Re-tuning would need the D2 **dev** templates only.
   * If the result is below 85%, report FAIL with the error causes. Do not lower the threshold.

## 6. Reproduction by M6 (any gate)

1. Fresh clone, Python 3.13. Then `pip install -r ai/requirements.txt -r backend/requirements.txt`.
2. Verify the frozen data:
   * `python ai-eval/build_datasets.py --check`
   * `python ai-eval/build_intel_datasets.py --check`

   Both must report no changes.
3. Run the tests: `python -m pytest -q ai/tests`. All must pass. Then `python ai-eval/d0_gate.py`, which must print PASS.
4. Run `python ai-eval/evaluate_final.py`. Compare `ai-eval/results/final/*.json` with the committed copies.
   * Everything is deterministic except the latency fields.
   * Any other difference is a reproduction failure and must be reported.
5. Confirm the run made no network calls:
   * the unit tests print `outbound network attempts blocked during unit tests: 0`;
   * the evaluation never imports the Gemini client.
