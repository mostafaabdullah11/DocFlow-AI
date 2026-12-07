# Procurement Intelligence Library (`ai/intelligence/`)

**Owner:** M2. **Caller:** M3 (backend services and workers). Every function is pure: plain dicts and lists in, JSON-ready dicts out. No database, no network, no LLM, deterministic (stable sort orders and fixed tie-breaks). **The backend supplies all history**, for example supplier totals, candidate POs and recent invoices, through the documented arguments. Every result is a proposal or a signal that a person confirms: nothing here approves, pays, posts or edits amounts.

| Module | Purpose | Task / RQ |
|---|---|---|
| `normalize.py` | Shared EN/AR normalization: digits, separators, dates, currencies, identifiers, matching keys, visual-order repair | AI-02-C |
| `similarity.py` | Name similarity (token-set ratio), character 5-gram shingles + Jaccard, dHash + Hamming | AI-02-F/H |
| `suppliers.py` | `supplier_key`, `resolve_supplier` | AI-02-H |
| `duplicates.py` | `compare`, `find_duplicates` | AI-02-F, RQ5 |
| `anomalies.py` | `detect` (signals A1–A8 + risk score) | AI-02-G, RQ4 |
| `matching.py` | Rule-based invoice → PO scoring, line alignment, price changes | AI-02-H, RQ6 |
| `hybrid_matching.py` | Rules + semantic matching with a safety gate and a feedback log | AI-02-P, RQ11 |
| `semantic.py` | Offline bilingual embedder | AI-02-P |
| `po_events.py` | PO register events (new / forwarded / revised / cancelled), credit notes | AI-02-Q |
| `lifecycle.py` | Delivery/payment signals and order-status helpers | AI-02-R |
| `forecasting.py` | Spend forecast and spending analysis | AI-02-I, RQ7 |
| `mail/` | Mail parsing, classification, thread relations | AI-02-N, see [mail-intelligence.md](mail-intelligence.md) |
| `copilot/` | Question understanding and answer templates | AI-02-J/R, see [copilot.md](copilot.md) |

`rapidfuzz` is optional: `similarity.token_set_ratio` is a stdlib implementation (difflib), and rapidfuzz is used only when explicitly requested and installed.

## Suppliers

`supplier_key(name)` gives the NFKC matching key with legal suffixes removed (Co., Company, LLC, Ltd, Inc, S.A.E., GmbH, Trading, شركة، مؤسسة، ش.م.م، ذ.م.م، للتجارة، ...). A name made only of a suffix is kept. `resolve_supplier(name, existing, threshold=0.92)` returns `Resolution(supplier_id, similarity, matched_name, is_new)`. `existing` is `[{id, name, aliases?}]` or `[(id, name)]`. Below the threshold, `is_new = True` and the caller creates a supplier. Ties are broken by id.

## Duplicates (`find_duplicates(document, candidates)`)

Inputs per document: `id, sha256, supplier_name, number, date, total_amount`, plus optional `dhash` (64-bit int of page 1, via `similarity.dhash(PIL image)`) and `text`. Bases, strongest first:

| Basis | Rule |
|---|---|
| `SAME_FILE` | identical SHA-256 |
| `SAME_SUPPLIER_AND_NUMBER` | supplier similarity ≥ 0.90 and normalized numbers equal (case, spaces, separators, Arabic digits) |
| `SAME_CONTENT` | dHash Hamming ≤ 6, or text 5-gram shingle Jaccard ≥ 0.90 (character 5-grams of the matching key) |
| `PROBABLE_DUPLICATE` | same supplier key, total within ± 0.01, dates within 30 days (`window_days`), different numbers |

Each match has `{candidate_id, basis, similarity_score, explanation}`, and the explanation says which values matched. **Shingles are character 5-grams:** one OCR-flipped character changes at most five of several hundred shingles. Word 5-grams lost five of a few dozen shingles per changed word, and that missed rescans (D5).

## Anomalies (`detect(document, context, params=None)`)

Signals and defaults (section 6.9). Thresholds are parameters (`DEFAULTS`).

| Code | Signal | Rule | Severity |
|---|---|---|---|
| A1 | AMOUNT_OUTLIER | robust z = abs(x − median) / max(1.4826·MAD, 10% of median) > 3.5, at least 5 prior totals | HIGH |
| A2 | PRICE_INCREASE | unit price ≥ 20% above the last approved price (same supplier + item), or above the matched PO price | MEDIUM |
| A3 | SPLIT_INVOICE | ≥ 2 invoices from the same supplier within 7 days, each below the approver limit, together above it | HIGH |
| A4 | ROUND_AMOUNT | total is a multiple of 1,000 and the invoice has no line items | LOW |
| A5 | DATE_ANOMALY | in the future, > 365 days before upload, or before its PO date | MEDIUM |
| A6 | NEW_SUPPLIER_HIGH_VALUE | no prior documents from the supplier, and total > company p90 | MEDIUM |
| A7 | TAX_RATE_CHANGE | effective tax rate differs > 1 pp from the supplier's most common rate | LOW |
| A8 | HIGH_CONFIDENCE_OVERRIDE | a human changed a field whose calibrated confidence was ≥ 0.95 and had evidence | MEDIUM |

Risk score = min(100, 40·HIGH + 20·MEDIUM + 10·LOW) over unresolved signals; LOW < 25 ≤ MEDIUM < 60 ≤ HIGH. **A1 scale floor:** when most prior totals are identical, MAD is 0, and the earlier rule (z = ∞ for any change) flagged a 25% difference as an outlier (D4 A3 scenarios). The scale now falls back to the mean absolute deviation (× 1.2533) and is floored at 10% of the median. `context` keys: `supplier_totals, supplier_document_count, company_totals, last_prices, po_prices, recent_invoices, approver_limit, supplier_tax_rates, today`.

## Matching (rules) and supplier price history

`matching.suggest(invoice, purchase_orders, top=3)` scores each PO with weights po_reference 0.50, supplier 0.20, amount closeness 0.15, date plausibility 0.05 (PO date ≤ invoice date ≤ PO date + 180 days) and line alignment 0.10. Line alignment (`align_lines`) is a greedy optimal assignment on 0.6 × description + 0.3 × unit price + 0.1 × quantity, with threshold 0.55. It returns aligned pairs and the unmatched rows of both sides. The first candidate is `strong` when its score is ≥ 0.90 and it leads the next by ≥ 0.15. **A human confirms every match.** `price_changes(items, reference_prices)` lists rows whose unit price moved by ≥ 20% (used by A2 and the supplier profile).

## Hybrid matching (`hybrid_matching.rank` / `decide`)

Same components. Line alignment uses `semantic.similarity`, so an Arabic invoice line aligns with an English PO line. Weights: reference 0.40, supplier 0.20, amount 0.15, date 0.05, lines 0.20. Each candidate is a `MatchingCandidate` with `candidate_score`, `calibrated_confidence` (Platt scaling fitted on D10 dev, `ai/models/matching_calibration_v1.json`), `reasons`, hard `conflicts` (currency, cancelled/closed PO, tax-id mismatch, invoice before PO, over the remaining amount by > 5%), `evidence`, `ambiguity_margin` and `proposed_line_links` (split allocations when an invoice line exceeds a PO line's remaining quantity).

`decide`:
* `AUTO_ASSOCIATE` only with no hard conflict, confidence ≥ 0.95, at least two non-semantic anchors (PO reference, supplier/tax id, amount, date), and a lead ≥ 0.15.
* `REVIEW_REQUIRED` from 0.75 up, or when any auto gate fails.
* `UNMATCHED` below 0.75.

Auto-association only links documents for review convenience. `FeedbackLog(path).record(...)` appends reviewer decisions (`CONFIRMED / REJECTED / REASSIGNED`) as JSON lines for later re-calibration. See [semantic-matching.md](semantic-matching.md).

## PO events and credit notes (`po_events.py`)

`classify_po_event(incoming, existing_pos, mail_class=None, text=None)` returns one of:
* `NEW`;
* `FORWARDED_DUPLICATE`: same number and supplier, no field differs;
* `REVISED`: a field-level `changes` diff of the header and of items by line number, or amendment wording such as "Rev 2", "Amendment", "معدل", "تعديل";
* `CANCELLED`: cancellation wording, or mail class `PO_CANCELLATION`.

The register itself belongs to M1/M3. `is_credit_note` needs explicit evidence: a credit-note title, mail class or document type. A negative total alone is flagged `NEGATIVE_AMOUNT_NOT_CREDIT_NOTE` for review. `credit_note_references(text, invoices)` links a credit note to the invoice numbers it prints.

## Lifecycle (`lifecycle.py`)

`signals_from_text` returns `DELIVERY_REPORTED`, `DELIVERY_PARTIAL` or `PAYMENT_REPORTED`, each with `requires_human_verification: true`. Nothing marks an order delivered or an invoice paid. Helpers for the copilot lifecycle intents: `remaining_to_invoice` (credit notes subtract), `order_status`, `overdue_invoices` (due date or date + terms), `unlinked_invoices`, `missing_documents`, `amendment_history`, `payment_outstanding`.

## Forecasting (`forecasting.forecast(series)`)

Methods:
* last value (baseline);
* 3-month moving average;
* Holt linear smoothing (α ∈ {0.2, 0.4, 0.6, 0.8}, β ∈ {0, 0.1, 0.3, 0.5});
* since the final pass, a **combination**: the mean of last value, MA3 and Holt(0.4, 0.1).

Candidates are ranked by rolling-origin backtest sMAPE (MAE breaks ties), horizon 3.

**Selection rule (final pass):** a non-baseline method is used only if its backtest sMAPE beats the last-value baseline by at least `SELECTION_MARGIN` = 30% (relative). Otherwise the baseline is kept.
* **Why:** the first evaluation picked the backtest winner outright and was worse than the baseline on 5 of 30 test series (noisy and level-shift shapes). The backtest is short and noisy, so a small backtest win does not carry over.
* **How the values were chosen:** the margin and the inclusion of the combination were selected by `ai-eval/tune_forecasting.py`, on a separate **D7 dev split** (30 series, seed 77, never the test series). The grid was margin ∈ {0, 0.05, 0.1, 0.15, 0.2, 0.3} × combination on/off, with the objective (shape types worse than baseline, series worse, mean sMAPE). The grid is in `ai-eval/results/final/rq7_selection_dev.json`.
* **On dev,** margin 0 has 4 series worse than the baseline (mean sMAPE 5.77). The chosen setting has 0 series worse (mean 6.31). The setting trades a little average accuracy for never being worse than the baseline.
* **Overrides:** both are module constants, and `forecast(..., margin=, use_combination=)` overrides them. The output is 3 months with a point forecast and an 80% interval from the empirical backtest residual quantiles, plus the method, its error, the baseline error and an explanation. With fewer than 6 months the result is `INSUFFICIENT_DATA` and no forecast is returned. Helpers: `monthly_totals` (gap months filled with 0), `month_over_month`, `supplier_shares` (Pareto, top-3 share, average invoice value).

## Results

Final measured numbers (RQ4–RQ7, RQ10, RQ11) with confidence intervals are in the [AI evaluation report](../research/ai-evaluation-report.md). The raw JSON is in `ai-eval/results/final/`.
