# DocFlow AI — Backend Business Rules

Rules as implemented in `backend/app/services/` and
`backend/app/repositories/postgres_*`. Every rule here is covered by automated
tests (backend unit tests and `tests/integration/test_business_workflow.py`).
Diagrams: [validation activity](../diagrams/validation-activity.png),
[document state](../diagrams/document-state.png),
[matching sequence](../diagrams/matching-sequence.png).

## 1. Document lifecycle

| Status | Meaning | Editable |
|---|---|---|
| `UPLOADED` | File stored, processing not started yet | no |
| `PROCESSING` | Background extraction running | no |
| `PENDING_REVIEW` | Extraction finished (SUCCESS, PARTIAL or FAILED) or data was edited | yes |
| `REVIEWED` | A user marked the verified data as reviewed | yes (editing returns it to `PENDING_REVIEW`) |
| `APPROVED` | Approved by an administrator; exportable | **read-only** |
| `DUPLICATE` | A duplicate flag was confirmed | **read-only**, never exported |

The AI extraction outcome (`SUCCESS`, `PARTIAL`, `FAILED`) is stored separately
from the status and is preserved after manual correction. A failed extraction
can always be completed by manual entry.

Every mutation requires the current `revision` (`updated_at`); a stale value
returns 409.

## 2. Financial validation (R1–R6)

Validation runs after extraction and whenever data is saved
(`validation_service.validate_document`). Monetary tolerance is **0.01**.

| Rule | Severity | Check |
|---|---|---|
| R1 | ERROR | Invoice: `subtotal + tax − discount` must equal `total_amount`. |
| R2 | ERROR | Sum of line totals must equal the invoice subtotal (or the PO total). |
| R3 | ERROR | For each line: `quantity × unit_price` must equal `line_total`. |
| R4 | ERROR | Required values present: number, supplier, date, currency, total, subtotal (invoice), at least one line item, and quantity/price/total on every line. |
| R5 | ERROR | Monetary and quantity values must be valid, non-negative numbers. |
| R6 | WARNING | A field's extraction confidence is below **0.80**. |

* An ERROR blocks approval until it is fixed or **acknowledged with a note**
  (`POST /issues/{id}/acknowledge`). Acknowledgements are kept while the
  underlying value does not change.
* The dashboard "Validation warnings" counter counts documents with
  `WARNING`-severity issues (R6). This follows the database view agreed with
  the Database Engineer.

## 3. Duplicate invoice detection

Implemented in `duplicate_service.match_basis` and
`PostgresWorkspace.refresh_duplicates`.

* Scope: invoices of the **same company** only. Purchase orders are not checked.
* Basis (API names; stored as `SAME_SUPPLIER_AND_NUMBER` / `SAME_FILE` in PostgreSQL):
  * `SUPPLIER_AND_NUMBER` — same supplier (Unicode NFKC, whitespace- and
    case-insensitive) and same invoice number after removing every
    non-alphanumeric character (`INV-2026-105` = `inv 2026 105`).
  * `SAME_FILE_HASH` — identical SHA-256 of the original bytes.
* The flag is placed on the newer document; an approved document is never
  flagged as the newer copy.
* Resolution (`POST /duplicate-flags/{id}/resolve`) requires a **note**:
  * `CONFIRMED` → the document becomes `DUPLICATE` (read-only). An approved
    document cannot be confirmed as duplicate (409).
  * `DISMISSED` → the flag no longer blocks approval.
* A decision is reopened automatically if the supplier or number changes later.

## 4. Invoice–purchase order matching

Implemented in `matching_service.compare_documents` and `PostgresWorkflow`.

* Candidates (`GET /documents/{id}/po-candidates`): POs of the same company
  and the same normalized supplier.
* Compared fields: supplier, currency, total amount, line items matched by
  normalized description, quantity, unit price and line total. Money tolerance
  0.01; quantities must match exactly.
* Result: `MATCHED` or `HAS_DIFFERENCES`, with one row per difference showing
  the invoice value, PO value and difference (for example unit price 55.00 vs
  50.00 → 5.00, total 5500.00 vs 5000.00 → 500.00).
* Comparisons are persisted in `po_matches` with a fingerprint of each
  document. If either document changes, the comparison becomes **stale** and
  blocks invoice approval until it is re-run or removed.
* Matching is informational; it never approves a document.

## 5. Review and approval

`POST /documents/{id}/review` moves `PENDING_REVIEW` → `REVIEWED`.
`POST /documents/{id}/approve` succeeds only when **all** of these hold
(otherwise the listed error is returned):

| Condition | Error |
|---|---|
| User is an administrator | 403 "Administrator approval is required." |
| Status is `REVIEWED` | 409 "Review the document before approval." |
| Mock (fake-mode) extraction was verified and saved by a person | 409 "Verify and save mock data manually before approval." |
| Required fields are complete | 409 "Required document fields are missing." |
| No unacknowledged ERROR issue | 409 "Unacknowledged financial errors prevent approval." |
| No unresolved or confirmed duplicate flag | 409 "Unresolved or confirmed duplicates prevent approval." |
| No stale saved PO comparison | 409 "A saved PO comparison is outdated. Run matching again." |

Approval records the approving user and timestamp. Saving data requires a
verification note (1–500 characters).

## 6. Export

`POST /exports` with `format` = `csv` or `xlsx` and optional filters
(`date_from`, `date_to`, `supplier`, `document_type`).

* Only `APPROVED` documents of the caller's company are exported.
* One row per line item with document columns: Document ID, Type, Number,
  Supplier, Date, Currency, Subtotal, Tax, Discount, Total, Fixture, followed by
  line-item columns. Subtotal/Tax/Discount are blank for purchase orders.
* Cells beginning with `=`, `+`, `-`, `@` are escaped against spreadsheet
  formula injection (`export_service.safe_cell`).
* Responses carry `Cache-Control: private, no-store`.

## 7. Dashboard

`GET /dashboard` reads the database view `v_dashboard_counts` and returns six
company-scoped counters: `uploaded`, `processed`
(`PENDING_REVIEW`, `REVIEWED`, `APPROVED`, `DUPLICATE`), `awaiting_review`
(`PENDING_REVIEW`), `approved`, `potential_duplicates` (status `DUPLICATE` or an
unresolved flag) and `with_warnings` (documents with a WARNING issue).
