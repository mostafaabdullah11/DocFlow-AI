# AI → Backend Extraction Contract (implemented, v1.0 + additive v2)

**Owner:** M2 (AI/OCR). **Reviewer:** M3 (Backend). Implemented in `ai/schemas.py` and `ai/pipeline.py`; covered by `ai/tests/test_backend_handoff.py` and `ai/tests/test_document_failures.py`. Field definitions: [fields.md](fields.md). Behavior limits: [limitations.md](limitations.md). Real sample requests and responses: [samples/](samples/).

## Status and open decisions

The interface is implemented and tested on the AI side. The Backend's draft adapter (`backend/app/integrations/real_ai_adapter.py` on branch `feature/seif-b01-ai-integration`, commit `5fac845`) was run against this AI module **outside the repository** on 2026-11-30: its 17 adapter tests passed, and unmocked calls on PDF, scanned-PDF, PNG, JPG and corrupt uploads returned without exceptions. **No formal M3 approval of this contract exists in the repository**, and that adapter is not merged into `development`. Open decisions for M3:

1. **Confidence threshold.** The Backend draft validation (`validation_service.py`, `CONFIDENCE_THRESHOLD = 0.8`) warns on every score below 0.8. The AI's own `review_required` fires below 0.50 or on specific reasons. Proposal: keep 0.8 as an informational warning, and drive the "needs review" status from `extraction.review_required` (see [Confidence](#confidence)).
2. **Extraction method.** The adapter currently sends `method = HYBRID` as a provisional value because the AI did not expose the text source. It now does: map `extraction.document.text_source` `PDF_TEXT` → `PDF_TEXT`, `OCR`/`MIXED` → `OCR`, and use `HYBRID` only when `extraction.execution == HYBRID_COMPLETED`.
3. **Exceptions.** The adapter's `except (ValueError, RuntimeError, TimeoutError)` is still correct for caller errors and Backend-side problems, but unreadable documents no longer raise. They arrive as `FAILED` results whose warning `UNREADABLE_DOCUMENT:<CODE>` the adapter already maps to `WarningCode.UNREADABLE_DOCUMENT`.
4. **Upload validation.** The adapter checks only the file extension. `ai.file_validation.validate_document_file(path)` (or `sniff_format(first_bytes)`) applies the same content rules as the pipeline, without OCR.
5. Still open from the original draft: `PO` vs. `PURCHASE_ORDER` naming (the code uses `PO`), and whether `ocr_text` may be stored (privacy/retention).

## Calling the pipeline

```python
from ai.pipeline import process_document

result = process_document(
    file_path="path/to/invoice.pdf",   # str or pathlib.Path; .pdf .jpg .jpeg .png
    document_type="INVOICE",           # "INVOICE" or "PO", case-insensitive
)
payload = result.model_dump(mode="json")   # plain JSON: strings, numbers, lists
```

* **Synchronous.** Text PDFs take milliseconds, OCR roughly 0.3–2 s per page, and Hybrid adds a Gemini request (seconds; worst case minutes on retries). Call it from a worker, not the request thread.
* **Stateless.** No database, no network in the default mode, no files written.
* Optional keyword arguments: `mode` (`"rules_only"` default, `"hybrid"`, `"gemini_only"`) and `llm` (inject a model object; tests and evaluation). Gemini also needs authorization: see [Gemini authorization](#gemini-authorization).
* Thin aliases: `ai.invoice_extractor.extract_invoice(path)` and `ai.po_extractor.extract_purchase_order(path)`.

### What raises and what does not

| Problem | Behavior |
|---|---|
| Unknown `document_type`, unknown `mode` | `ValueError` (a bug in the caller) |
| `file_path` not a path (e.g. `None`) | `TypeError` |
| Missing, empty, damaged, wrong-format, encrypted, oversized file; OCR unavailable or timed out; no text | **returns** `outcome = FAILED` (below) |
| Gemini error, timeout, quota, invalid output | **returns** the rules result, `HYBRID_DEGRADED` |
| A bug inside the AI code | propagates (not hidden) |

## Result JSON

Real output for `ai-eval/documents/invoice_noisy_09.pdf` (Rules only; `ocr_text` shortened). Full file: [samples/invoice_pdf_success.json](samples/invoice_pdf_success.json).

```json
{
  "document_type": "INVOICE",
  "header": {"number": "INV-NOISE-009", "supplier_name": "Sigma Works", "date": "2026-10-20",
             "currency": "GBP", "subtotal": "146.00", "tax_amount": "28.00",
             "discount_amount": "6.00", "total_amount": "168.00"},
  "items": [
    {"line_no": 1, "description": "Steel Bracket", "quantity": "6", "unit_price": "18.00", "line_total": "108.00"},
    {"line_no": 2, "description": "Bolt Kit", "quantity": "4", "unit_price": "9.50", "line_total": "38.00"}
  ],
  "field_confidence": {"header.number": 0.85, "header.date": 0.85, "header.total_amount": 0.9,
                       "items.0.description": 0.8, "items.0.line_total": 0.85, "...": "..."},
  "ocr_text": "INVOICE\n\n\nBill To: Harbor Retail Ltd\nCustomer Reference: CR-...",
  "outcome": "SUCCESS",
  "warnings": [],
  "extraction": {
    "mode": "RULES_ONLY",
    "execution": "RULES_ONLY",
    "rules":  {"executed": true, "ok": true, "header_fields": 8, "items": 2, "latency_ms": 16, "...": "..."},
    "gemini": {"executed": false, "ok": false, "error": null, "...": "..."},
    "field_sources": {"header.number": "RULES_ONLY", "items.0": "RULES_ONLY", "...": "..."},
    "review_required": false,
    "review_reasons": [],
    "document": {"format": "PDF", "pages": 1, "embedded_text_pages": 1, "ocr_pages": 0,
                 "empty_pages": 0, "failed_pages": [], "text_source": "PDF_TEXT", "error": null}
  }
}
```

A corrupt upload ([samples/failed_corrupt_image.json](samples/failed_corrupt_image.json)):

```json
{
  "document_type": "INVOICE",
  "header": {"number": null, "supplier_name": null, "date": null, "currency": null,
             "subtotal": null, "tax_amount": null, "discount_amount": null, "total_amount": null},
  "items": [], "field_confidence": {}, "ocr_text": "",
  "outcome": "FAILED",
  "warnings": ["UNREADABLE_DOCUMENT:CORRUPT_FILE"],
  "extraction": {"mode": "RULES_ONLY", "execution": "NOT_EXECUTED",
                 "review_required": true, "review_reasons": ["UNREADABLE_DOCUMENT", "NO_USABLE_DATA"],
                 "document": {"format": null, "pages": 0, "text_source": "NONE", "error": "CORRUPT_FILE", "...": "..."},
                 "...": "..."}
}
```

Other samples: PO ([po_pdf_success](samples/po_pdf_success.json)), scanned PDF ([invoice_scanned_ocr](samples/invoice_scanned_ocr.json)), degraded photo with PARTIAL ([invoice_image_partial](samples/invoice_image_partial.json)), Hybrid with a mocked Gemini ([invoice_hybrid_mocked_gemini](samples/invoice_hybrid_mocked_gemini.json)). They are regenerated by `python ai-eval/make_samples.py`, and a test checks they still equal the pipeline's output.

## Three independent questions

| Question | Field | Values |
|---|---|---|
| Is the extraction complete and internally consistent? | `outcome` | `SUCCESS`, `PARTIAL`, `FAILED` |
| Which sources actually ran? | `extraction.execution` | `RULES_ONLY`, `GEMINI_ONLY`, `HYBRID_COMPLETED`, `HYBRID_DEGRADED`, `NOT_EXECUTED` |
| Should a human look at it? | `extraction.review_required`, `review_reasons` | boolean + codes |

* **SUCCESS:** all five core header fields, at least one row, every row complete (no `null` cell), and no conflict or amount contradiction. SUCCESS is **not** business approval, and it can still need review (for example an OCR word the engine was unsure about).
* **PARTIAL:** useful data with a missing core field, an incomplete or skipped row, a failed OCR page, an unresolved conflict or contradicting amounts.
* **FAILED:** the document could not be read, or neither a core field nor a row was found.
* `NOT_EXECUTED`: the document was unreadable or empty, or `GEMINI_ONLY` was requested without authorization.
* `HYBRID_DEGRADED`: Hybrid was requested but Gemini failed, was not configured, or was not authorized. The rules result is returned, `gemini.ok = false`, and review is required. **A degraded run is never reported as completed.**

`extraction.document.text_source`: `PDF_TEXT`, `OCR`, `MIXED` or `NONE`. `extraction.document.error`: the failure code when the document was unreadable.

## Warnings

Warnings are plain strings, `CODE` or `CODE:detail`. Backend adapters can map them by the prefix before the first `:`.

| Warning | Meaning | Blocks SUCCESS | Review reason |
|---|---|---|---|
| `UNREADABLE_DOCUMENT:<CODE>` | Document could not be read; codes below | FAILED | `UNREADABLE_DOCUMENT` |
| `OCR_PAGE_FAILED:<page>:<CODE>` | OCR failed on one PDF page; other pages used | yes | `INCOMPLETE_TEXT` |
| `OCR_LANGUAGE_MISSING:<code>` | v2: a scanned page is in a script whose Tesseract model is not installed (e.g. `ara`); the page was read with `eng` only, so Arabic text is missing or garbled. Script-dependent fields (supplier name) are not filled by the ranker on such pages | yes | `INCOMPLETE_TEXT` |
| `RANKER_OVERRIDE:<key>` | v2: the ranker replaced an unverified single-source rules value (see [reason-codes.md](reason-codes.md)) | no | |
| `LINE_ITEMS_FROM_TABLE_LAYOUT` | v2: rows read by the layout table reader because the text rules found none (replaces `LINE_ITEMS_NOT_FOUND`) | no | |
| `MISSING:header.<f>` | Core header field not found | yes | `MISSING_CORE_FIELD` |
| `MISSING:items.<i>.<f>` | Row cell not provided or unreadable | via `LINE_ITEM_INCOMPLETE` | `INCOMPLETE_LINE_ITEM` |
| `LINE_ITEM_INCOMPLETE:<n>` | Row `n` (1-based) has a `null` cell | yes | `INCOMPLETE_LINE_ITEM` |
| `LINE_ITEM_UNREADABLE_CELL:<n>:<f>` | A cell was there but not readable as a number | yes | `INCOMPLETE_LINE_ITEM` |
| `LINE_ITEM_AMBIGUOUS_COLUMNS:<n>` | Which column a value belongs to was not unique | yes | `INCOMPLETE_LINE_ITEM` |
| `LINE_ITEM_UNREAD_NEIGHBOUR:<n>` | A table line next to row `n` was not readable as a row or as text; the description may be incomplete (score ≤ 0.70) | no | `INCOMPLETE_LINE_ITEM` |
| `LINE_ITEM_WRAPPED_DESCRIPTION:<n>` | Description joined from several lines | no | (score 0.70) |
| `LINE_ITEM_SKIPPED:<reason>` | A row was not returned (`NON_POSITIVE_QUANTITY`, `NEGATIVE_AMOUNT`) | yes | `LINE_ITEM_SKIPPED` |
| `LINE_ITEM_CALCULATION_MISMATCH:<n>` | quantity × unit price ≠ line total | yes | `AMOUNT_MISMATCH` |
| `LINE_ITEMS_NOT_FOUND` | No item table recognized | yes (no rows) | `NO_LINE_ITEMS` |
| `ITEMS_SUBTOTAL_MISMATCH` | Rows do not add up to the subtotal | yes | `AMOUNT_MISMATCH` |
| `HEADER_TOTAL_MISMATCH` | subtotal − discount + tax ≠ total (a tax-inclusive total is accepted) | yes | `AMOUNT_MISMATCH` |
| `ITEMS_TOTAL_MISMATCH` | No subtotal; rows − discount + tax ≠ total | yes | `AMOUNT_MISMATCH` |
| `FIELD_CONFLICT:<key>` | Different candidate values, nothing settled them; first kept | yes | `UNRESOLVED_CONFLICT` |
| `FIELD_CONFLICT_RESOLVED:<key>:<RULES\|GEMINI>:<reason>` | Settled by `LABEL_SPECIFICITY`, `WRONG_LABEL`, `ARITHMETIC`, `OCR_CONFIDENCE` or `CANDIDATE_MATCH`; kept for traceability | no | (score 0.60) |
| `OCR_UNCERTAIN:<key>` | Built from OCR words with engine confidence < 70 | no | `OCR_UNCERTAIN` |
| `OCR_WEAK:<key>` | Free text (supplier, number, description) read with engine confidence 70–85 where it was read (score ≤ 0.70) | no | `OCR_UNCERTAIN` |
| `HEADER_VALIDATION_FAILED` | A value failed schema validation and was dropped | yes | `HEADER_VALIDATION_FAILED` |
| `DOCUMENT_TYPE_MISMATCH` | Gemini read the other document type | no | `DOCUMENT_TYPE_MISMATCH` |
| `LLM_NOT_AUTHORIZED` | Gemini requested but not authorized; nothing sent | no | `GEMINI_UNAVAILABLE` |
| `LLM_FALLBACK:<Exception>` | Gemini failed; rules result returned | no | `GEMINI_UNAVAILABLE` |
| `LLM_UNGROUNDED:<key>`, `LLM_WRONG_LABEL:<key>`, `LLM_ITEM_REJECTED:llm_items.<n>` | A Gemini value or row was discarded | no | |

**Failure codes** (`UNREADABLE_DOCUMENT:<CODE>`, `extraction.document.error`): `FILE_NOT_FOUND`, `READ_ERROR`, `EMPTY_FILE`, `FILE_TOO_LARGE`, `TOO_MANY_PAGES`, `UNSUPPORTED_FORMAT` (extension), `FORMAT_MISMATCH` (content ≠ extension), `CORRUPT_FILE`, `ENCRYPTED_PDF`, `NO_TEXT_FOUND`, `OCR_UNAVAILABLE`, `OCR_TIMEOUT`, `OCR_FAILED`.

Other review reasons: `GEMINI_UNAVAILABLE` (degraded Hybrid), `LOW_CONFIDENCE` (any score < 0.50), `NO_USABLE_DATA` (FAILED).

## Confidence

`field_confidence` holds a score for every value that exists: `header.<field>` and `items.<i>.<field>`. **Scores are heuristic ranking signals, not calibrated probabilities.** Missing values have no score.

| Evidence | Score |
|---|---:|
| Rules and Gemini agree | 0.90 (0.80 on OCR text) |
| Rules alone, field-specific label ("Invoice Date", "Grand Total") | 0.85 (0.80 on OCR text) |
| Rules alone, generic label ("Date", "Total", "From") | 0.70 |
| Rules alone, no label (a bare currency code) | 0.55 |
| A money value confirmed by an amount relation (rows → subtotal, subtotal − discount + tax → total) | raised to ≥ 0.85, max 0.90, also on OCR text |
| Row with quantity × unit price = line total (each number) | 0.85 |
| Row description / joined (wrapped) description | 0.80 / 0.70 |
| Rules value that Gemini ran but did not return | ≤ 0.70 |
| Gemini alone (grounded in the text) | 0.65 |
| Row cell whose column was inferred / is ambiguous | 0.60 / 0.50 |
| Candidates differed and a validation settled it | 0.60 |
| Free text (supplier, number, description) whose weakest OCR word, where it was read, scored 70–85 | ≤ 0.70 |
| Row description next to an unreadable table line | ≤ 0.70 |
| Unresolved conflict; amount or row contradiction; OCR word confidence < 70 | 0.40 |

On the synthetic evaluation set, all 355 values scored ≥ 0.80 were correct, and every wrong value scored ≤ 0.70 ([evaluation.md](evaluation.md#confidence-against-observed-correctness)). That set is small and in-distribution, so this is not a calibration.

**Threshold compatibility.** With the Backend draft's 0.8 warning threshold, a clean searchable invoice with specific labels and consistent amounts produces no warnings. Generic labels without arithmetic confirmation, joined descriptions, inferred cells, resolved conflicts and Gemini-only values fall below 0.8 and get a warning. That is intended. Scores were not raised to pass the threshold: a weak label scores 0.70 whether or not that is convenient. Use `review_required` for routing to human review.

## Contract v2 (AI-02-E)

v2 is an **additive** extension. Every v1 top-level key (`document_type, header, items, field_confidence, ocr_text, outcome, warnings, extraction`) keeps its name, type and meaning, and `field_confidence` stays the v1 heuristic score. A v1 reader that ignores unknown keys inside `extraction` keeps working (tested: `test_contract_v2_backward_compatible`). The v2 data is stored under `extraction`:

| Key | Meaning |
|---|---|
| `contract_version` | `2` |
| `language` | `en`, `ar` or `mixed` (script of the recognized text) |
| `ocr_languages`, `missing_ocr_languages` | Tesseract languages used / needed but not installed |
| `ocr_engine` | `{"name": "tesseract", "languages": "eng", ...}` |
| `extraction_profile` | `rules`, `rules+layout`, `rules+ranker` or `rules+ranker+calibration` (default; env `DOCFLOW_EXTRACTION_PROFILE`) |
| `model_versions` | e.g. `{"ranker": "ranker_v1", "calibration": "calibration_v1"}` |
| `fields.<name>` | `FieldDetail` for the 8 header fields plus `po_reference`: `value`, `confidence` (**calibrated** probability that the value is right, isotonic per field family, fitted on dev templates), `raw_confidence` (pre-calibration), `method` (`PDF_TEXT_RULE`, `OCR_RULE`, `PDF_TEXT_RANKER`, `OCR_RANKER`, `PDF_TEXT_TABLE`, `OCR_TABLE`, `LLM` or `MISSING`), `reasons` (closed list, [reason-codes.md](reason-codes.md)), `evidence` (`[{page, bbox, text}]`, bbox normalized 0–1, origin top-left) |
| `line_evidence` | one entry per row of `items`: `{line_no, evidence[], reasons[]}` |

`po_reference` is reported only on invoices and other non-PO documents, and only when it has a label or looks like a PO identifier (`PO…`, `LPO…`, `P.O.…`). It is never put into `header`, so v1 consumers do not see it.

**Flat view for API consumers.** `ai.extraction_v2.to_contract_v2(result)` returns the section 6.7 shape: all v1 keys plus top-level `contract_version`, `language`, `ocr_engine`, `fields` and `line_items` (v1 rows with `evidence` and `reasons`). M3 decides whether the API returns this view or the stored shape.

**Which confidence to use.** `fields.<name>.confidence` is the one that was measured against observed accuracy (ECE 0.035 on test templates; all 260 values with confidence ≥ 0.80 were right, [ai-evaluation-report.md](../research/ai-evaluation-report.md)). **Contradiction caps survive calibration:** a value with `ARITHMETIC_MISMATCH`, `OCR_WORD_CONF_LOW`, an open `FIELD_CONFLICT`, or read by OCR on a page with `OCR_LANGUAGE_MISSING` never gets a calibrated confidence above its raw score. `field_confidence` is unchanged for v1 consumers. `review_required` remains the routing signal.

Real v2 samples: [samples/v2/](samples/v2/).

## Ingestion adapter (AI-02-O)

`ai.ingestion.ingest(data, source_type, source_id, document_type=None, run_id=None) -> IngestedDocument` turns an e-mail, a PDF, an image or an XLSX workbook into the extended procurement schema. It does not store anything and does not call the network.

* `source_type`: `email` (RFC 822 bytes or a plain body), `pdf`, `image`, `xlsx`. `data` is bytes, a string (e-mail only) or a path.
* Header fields (`IngestedDocument.header`): `po_number, po_date, invoice_number, invoice_date, supplier_name, supplier_tax_registration, customer_name, customer_tax_registration, currency, subtotal, discount_amount, tax_amount, net_amount, gross_amount, location, project, delivery_deadline, payment_terms, invoice_reference, credit_reference`. Line fields: `item_code, description, quantity, uom, unit_price, discount, tax, net_amount, gross_amount`.
* Every field is `{value, evidence[]}`. A field that is not found is `null` with no evidence (never guessed). Evidence: `{source_type, source_id, part, page_or_sheet, bbox_or_cell, excerpt, confidence, ingestion_run}`.
* PDF and image sources run `process_document` and keep the full result in `IngestedDocument.extraction`.
* E-mail: labelled values are read from the body (English and Arabic labels from `ai/lexicon`). Attachments are **not** opened; each is listed as `ATTACHMENT_NOT_INGESTED:<name>:<sha256 prefix>` so the caller can ingest it separately.
* XLSX safety: the input must be a real OOXML workbook (zip with `xl/workbook.xml`). Size (10 MB), decompressed size (100 MB) and compression ratio (100×) are checked **before** loading (zip-bomb guard). Formulas are never executed: cached values are read (`data_only=True`), and a formula without one is `null` with `FORMULA_NOT_EVALUATED:<sheet>!<cell>`. Macros and external links are not loaded (`MACROS_PRESENT_IGNORED`, `EXTERNAL_LINKS_IGNORED`). Hidden sheets and rows are skipped and reported. Merged cells take the top-left value. Limits: 20 sheets, 2,000 rows, 50 columns (`SHEET_TRUNCATED`).
* Errors raise `IngestionError` with a stable `code`: `UNSUPPORTED_SOURCE_TYPE`, `WRONG_FILE_TYPE`, `CORRUPT_FILE`, `FILE_TOO_LARGE`, `RESOURCE_LIMIT`.

Covered by `ai/tests/test_ingestion.py`. Where the fields are persisted is M1/M3's decision; the adapter only returns them.

## Gemini authorization

Gemini is **off by default**. A document is sent only if the deployment sets `DOCFLOW_ENABLE_LLM=1` (the operator's statement that the provider is approved for these documents) **and** the mode is `hybrid` or `gemini_only` (argument or `DOCFLOW_EXTRACTION_MODE`), or if the caller injects a model with `llm=`. Without authorization no client is created, nothing leaves the machine, and the result says `LLM_NOT_AUTHORIZED`. Importing `ai` reads no `.env` file. The API key comes from `GEMINI_API_KEY` at call time and never appears in results, warnings, logs or caches. More detail: [hybrid-extraction.md](hybrid-extraction.md).

## Dependencies for the Backend runtime

`pip install -r ai/requirements.txt` plus the system package **Tesseract OCR 5.x** (`eng`). `google-genai` is imported only when Gemini is used. The `ai` package must be importable (the repository root on `PYTHONPATH`, as the Backend adapter already assumes). No database, no environment variable is required for Rules-only use.

## Constraints

Input limits 10 MB and 10 PDF pages (configurable; same as the project upload limits). The Backend owns upload handling, authentication, storage, duplicate checks, matching and approval. `ocr_text` holds the recognized text whether it came from OCR or a PDF text layer. Treat it as document content for retention purposes.
