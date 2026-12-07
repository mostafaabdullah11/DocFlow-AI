# AI -> Backend Extraction Contract (PROPOSED, v0.1)

**To review with M3 before integration.** Initial code follows these field names in `ai/schemas.py`.

## Planned final entry point

```python
from ai.pipeline import process_document
result = process_document(file_path="samples/invoice_01.pdf", document_type="INVOICE")
# result.model_dump(mode="json")
```

**Implemented Phase 1 entry point** (requires recognized text rather than file):

```python
from ai.hybrid_extractor import process_text
result = process_text("Invoice No: INV-1\nTotal: 100 EGP", "INVOICE")
print(result.model_dump_json(indent=2))
```

## Output example (synthetic illustration, not measured result)

```json
{
  "document_type": "INVOICE",
  "header": {
    "number": "INV-2026-105",
    "supplier_name": "ABC Supplies",
    "date": "2026-10-20",
    "currency": "EGP",
    "subtotal": "3000.00",
    "tax_amount": "420.00",
    "discount_amount": null,
    "total_amount": "3420.00"
  },
  "items": [
    {
      "line_no": 1,
      "description": "Keyboard",
      "quantity": "2",
      "unit_price": "500.00",
      "line_total": "1000.00"
    }
  ],
  "field_confidence": {
    "header.number": 0.75,
    "header.total_amount": 0.9
  },
  "ocr_text": "...",
  "outcome": "PARTIAL",
  "warnings": ["PHASE1_LINE_ITEMS_NOT_IMPLEMENTED"]
}
```

Heuristic scores above are illustrative, **not calibrated probabilities**. Sample JSON is representative of the full planned contract, not a claim that Phase 1 extracts rows. Outcomes: `SUCCESS`, `PARTIAL`, `FAILED`. Even with successful schema validation, business validation/approval remains with Backend and human review.

## Warning codes in Phase 1

- `MISSING:header.FIELD` — business-critical value missing.
- `LLM_UNGROUNDED:header.FIELD` — model candidate lacks verifying source evidence.
- `FIELD_CONFLICT:header.FIELD` — model and rules disagree.
- `LLM_FALLBACK:ExceptionName` — cloud model unavailable or failed; no secrets in warnings.

Cloud Gemini API is attempted by default in the text-only vertical slice. If a model ID/key is not configured or the API fails, a warning is added and rule-derived values remain. The cloud model does not perform OCR.
- `HEADER_VALIDATION_FAILED` — invalid field discarded.
- `PHASE1_LINE_ITEMS_NOT_IMPLEMENTED` — text-only prototype is incomplete.

## Warning codes from line items and arithmetic validation

Each of the conflict warnings below prevents `SUCCESS`; the outcome becomes `PARTIAL`. Only extracted values are compared, nothing is inferred, and a one-cent rounding tolerance applies. A total equal to `subtotal - discount` is accepted as a tax-inclusive total.

- `LINE_ITEMS_NOT_FOUND` — no item table rows were recognized.
- `LINE_ITEM_CALCULATION_MISMATCH:N` (conflict) — row `N` has `quantity × unit_price ≠ line_total`.
- `ITEMS_SUBTOTAL_MISMATCH` (conflict) — the rows do not add up to the extracted subtotal (a dropped, misread or mis-scaled row).
- `HEADER_TOTAL_MISMATCH` (conflict) — `subtotal - discount + tax` is not the extracted total (for example subtotal and total confused).
- `ITEMS_TOTAL_MISMATCH` (conflict) — no subtotal was extracted and `rows - discount + tax` is not the extracted total.

## Hybrid extraction (rules + Gemini): backend contract

Method, merge rules and confidence are explained in [hybrid-extraction.md](hybrid-extraction.md). This section is what the backend needs.

### Calling the pipeline

```python
from ai.pipeline import process_document

result = process_document("path/to/file.pdf", "INVOICE")   # or "PO"
payload = result.model_dump(mode="json")
```

* **Inputs:** a PDF, PNG or JPG path; the document type `"INVOICE"` or `"PO"` (case-insensitive). The pipeline never guesses the type; if Gemini disagrees with it the result carries `DOCUMENT_TYPE_MISMATCH` and `review_required`.
* **Optional keyword arguments** (defaults keep old callers working): `mode` (`"rules_only"`, `"gemini_only"`, `"hybrid"`) and `llm` (inject a model object; tests and evaluation only).
* **Default mode:** `HYBRID` when `DOCFLOW_ENABLE_LLM` is not `0`. `DOCFLOW_ENABLE_LLM=0` always forces `RULES_ONLY` (offline / deterministic). `DOCFLOW_EXTRACTION_MODE` can select `rules_only`, `gemini_only` or `hybrid`.
* **In `HYBRID` mode both the rules extractor and Gemini always run**, even when the rules already found every field. One Gemini request is made per document and returns header and line items together.
* The call is synchronous. A document may take seconds in Hybrid mode (observed on one sample, flash-lite model: about 2-4 s per request; the configured `gemini-3.8-flash` took 35 s on one request). Run it off the request thread.

### Result JSON

All pre-existing fields are unchanged. One optional field, `extraction`, is added. Older callers can ignore it; `null` means the result came from a caller that does not set it.

```json
{
  "document_type": "INVOICE",
  "header": {"number": "EU-006", "supplier_name": "Euro Parts BV", "date": "2026-10-17",
             "currency": "EUR", "subtotal": "1234.50", "tax_amount": "246.90",
             "discount_amount": null, "total_amount": "1481.40"},
  "items": [{"line_no": 1, "description": "Filter Assembly", "quantity": "3",
             "unit_price": "250.00", "line_total": "750.00"}],
  "field_confidence": {"header.number": 0.9, "items.0.line_total": 0.9},
  "ocr_text": "...",
  "outcome": "SUCCESS",
  "warnings": [],
  "extraction": {
    "mode": "HYBRID",
    "execution": "HYBRID_COMPLETED",
    "rules":  {"executed": true, "ok": true, "header_fields": 7, "items": 2, "latency_ms": 0},
    "gemini": {"executed": true, "ok": true, "attempts": 1, "latency_ms": 2225,
               "model": "gemini-3.5-flash-lite", "header_fields": 7, "items": 2,
               "input_tokens": 509, "output_tokens": 497, "cached": false, "error": null},
    "field_sources": {"header.number": "BOTH_AGREE", "header.discount_amount": "MISSING",
                      "items.0": "BOTH_AGREE"},
    "review_required": false,
    "review_reasons": []
  }
}
```

(The example is real output, shortened. `extraction.gemini.error` is a sanitized label such as `ServerError:504`, never a message or a key.)

### Three different questions, three different fields

| Question | Field | Values |
|---|---|---|
| Is the extraction complete and internally consistent? | `outcome` | `SUCCESS`, `PARTIAL`, `FAILED` |
| Which sources actually ran? | `extraction.execution` | `HYBRID_COMPLETED`, `HYBRID_DEGRADED`, `RULES_ONLY`, `GEMINI_ONLY` |
| Should a human look at it? | `extraction.review_required` + `review_reasons` | boolean + codes |

They are independent. A `SUCCESS` can still need review (for example an OCR word the engine was unsure about), and a `HYBRID_DEGRADED` result can be a complete `SUCCESS`.

* `HYBRID_COMPLETED` - rules and Gemini both returned a result and were merged.
* `HYBRID_DEGRADED` - Hybrid was requested but Gemini failed, timed out, was unconfigured, over budget or paused. The rules result is returned, `gemini.ok` is `false`, `gemini.error` says why, the warning `LLM_FALLBACK:<ExceptionName>` is present and `review_reasons` contains `GEMINI_UNAVAILABLE`. **A degraded run is never reported as completed.**
* `RULES_ONLY` / `GEMINI_ONLY` - only that source was requested.

### `field_sources` values

`BOTH_AGREE`, `RULES_ONLY` (Gemini did not confirm it), `GEMINI_ONLY` (rules did not find it), `CONFLICT_RESOLVED_RULES` / `CONFLICT_RESOLVED_GEMINI` (the sources differed and a validation settled it), `CONFLICT_RULES_KEPT` (unresolved, review required), `MISSING`. Keys are `header.<field>` and `items.<row index>`.

### `field_confidence` (heuristic)

Scores are **heuristic ranking signals, not calibrated probabilities**; they have not been validated against real-world error rates. Treat them as an ordering, and use `review_required` for decisions.

| Situation | Score |
|---|---:|
| Rules and Gemini agree | 0.90 (capped at 0.80 if the text came from OCR) |
| Rules only, Gemini unavailable | 0.75 |
| Rules only, Gemini ran and did not return it | 0.70 |
| Gemini only (grounded in the text) | 0.65 |
| Sources differed, a validation settled it | 0.60 |
| Sources differ, unresolved; row or amounts contradict; OCR word unsure | 0.40 |

### Review reasons

`GEMINI_UNAVAILABLE`, `UNRESOLVED_CONFLICT`, `AMOUNT_MISMATCH`, `MISSING_CORE_FIELD`, `NO_LINE_ITEMS`, `DOCUMENT_TYPE_MISMATCH`, `HEADER_VALIDATION_FAILED`, `OCR_UNCERTAIN`, `LOW_CONFIDENCE` (any score below 0.50), `NO_USABLE_DATA`.

### Warning codes added by the hybrid merge

| Code | Meaning | Blocks `SUCCESS`? |
|---|---|---|
| `LLM_FALLBACK:<ExceptionName>` | Gemini failed; result is degraded | no (see `execution`) |
| `LLM_UNGROUNDED:header.<f>` / `LLM_UNGROUNDED:llm_items.<n>` | A Gemini value or row had no verbatim evidence in the text and was discarded | no |
| `LLM_WRONG_LABEL:header.<f>` | A Gemini value came from a distractor label (due date, customer, quantity total...) and was discarded | no |
| `LLM_ITEM_REJECTED:llm_items.<n>` | A Gemini row was a duplicate or had no description | no |
| `FIELD_CONFLICT:header.<f>` / `FIELD_CONFLICT:items.<i>.<f>` | Sources differ and nothing settled it; the rules value is kept | **yes** |
| `FIELD_CONFLICT_RESOLVED:<key>:<RULES\|GEMINI>:<WRONG_LABEL\|ARITHMETIC\|OCR_CONFIDENCE>` | A conflict settled by validation, kept for traceability | no |
| `DOCUMENT_TYPE_MISMATCH` | Gemini classified the document as the other type | no (review) |
| `OCR_UNCERTAIN:<key>` | The value was built from OCR words the engine read with confidence below 70/100 | no (review) |

### Failure behavior

* **Gemini error, timeout, 429, 503, 504:** transient errors (`408/429/500/502/503/504`, timeouts, connection errors) are retried with bounded exponential backoff, at most `DOCFLOW_LLM_MAX_ATTEMPTS` attempts per document (default 3), then the document degrades. Other client errors (`400/401/403/404`) are not retried. Each attempt has a 90 s timeout, so a worst-case degraded document costs several minutes; the circuit breaker (below) limits that.
* **Circuit breaker:** after 2 consecutive documents fail after full retries, further requests pause for 120 s (`GeminiCircuitOpen`) and documents degrade immediately.
* **Call budget:** `DOCFLOW_LLM_CALL_BUDGET` stops requests once that many attempts are counted in the ledger (`DOCFLOW_LLM_USAGE_LOG`); later documents degrade.
* **Invalid or non-JSON Gemini output, schema violation:** treated as a Gemini failure (not retried).
* **Missing key or model:** degraded with `LLM_FALLBACK:RuntimeError`. Never raises to the backend.
* **Missing fields:** left `null`; `MISSING:header.<f>` and `PARTIAL`. Nothing is invented.
* **Unreadable or damaged files, unsupported types:** raise `ValueError`/`FileNotFoundError` as before.
* **Secrets:** the API key is read from the environment, never logged, and never appears in warnings, metadata, errors, ledgers or caches.

### Compatibility notes for the backend

* `extraction` is new and optional. Existing fields and their meanings are unchanged.
* `outcome` rules are those of the previous phase: the arithmetic warnings (`ITEMS_SUBTOTAL_MISMATCH`, `HEADER_TOTAL_MISMATCH`, `ITEMS_TOTAL_MISMATCH`) and an unresolved `FIELD_CONFLICT:` prevent `SUCCESS`. A total that already includes tax is accepted. A total that includes charges with no schema field (for example shipping) is flagged for review. Conflicts can now also be `FIELD_CONFLICT:items.<i>.<field>`.
* `outcome` does not change for OCR uncertainty or for a degraded Gemini run; use `extraction.review_required`.

## Constraints to agree on

PDF up to 10 pages, files up to 10 MB at application layer; AI must reject invalid/unreadable safely. Inputs and document types require validation. Backend owns upload handling, authentication, storage, duplicate checks, matching and approval. The `ocr_text` field holds recognized text regardless of whether it came from OCR or a PDF text layer.
