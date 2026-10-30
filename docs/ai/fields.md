# DocFlow AI — AI/OCR Field Specification (PROPOSED, v0.1)

**Owner:** M2 (AI/OCR)  
**Contract reviewer:** M3 (Backend)  
**MVP:** printed English INVOICE and PO; PDF/JPG/JPEG/PNG. Arabic and handwriting out of scope.

## Shared header fields

| JSON path | Type | Meaning | Missing value |
|---|---|---|---|
| `document_type` | Enum: `INVOICE`, `PO` | Caller-supplied category, validated | not allowed |
| `header.number` | string/null | Invoice/PO reference | `null` |
| `header.supplier_name` | string/null | Vendor/supplier | `null` |
| `header.date` | `YYYY-MM-DD` string/null | Invoice date / order date | `null` |
| `header.currency` | 3-letter uppercase code/null | Explicit currency | `null` |
| `header.total_amount` | canonical decimal string/null | Document total | `null` |

## Invoice-specific header fields

| JSON path | Type | Meaning | Missing value |
|---|---|---|---|
| `header.subtotal` | decimal string/null | Before taxes/discounts | `null` |
| `header.tax_amount` | decimal string/null | Stated tax | `null` |
| `header.discount_amount` | decimal string/null | Stated discount | `null` |

For PO, the invoice-specific fields are present as `null` in the unified header unless explicitly agreed otherwise. `null` means **not extracted, not applicable, or not present**; it never means zero.

## Line items — both categories

| JSON path | Type | Meaning |
|---|---|---|
| `items` | array | Ordered rows |
| `items[].line_no` | positive integer | Order within document |
| `items[].description` | string/null | Product or service |
| `items[].quantity` | decimal string/null | Quantity (ordered quantity for PO) |
| `items[].unit_price` | decimal string/null | Unit price |
| `items[].line_total` | decimal string/null | Item total |

Money values use two decimal places in this MVP (`"1500.00"`); quantity uses decimal string (`"2"`, `"2.5"`). Amounts are **not** JSON floats. Dates follow ISO 8601. Non-ISO ambiguous dates must be flagged; the current Phase 1 rule parser assumes day-first, which needs validation on data.

## Required vs optional: two different meanings

- **Schema-required:** `document_type`, `header`, `items`, `field_confidence`, `ocr_text`, `outcome`, `warnings` exist in every output. A header contains all named fields, and their values may be `null`.
- **Business-critical candidate fields:** `header.number`, `header.supplier_name`, `header.date`, `header.currency`, `header.total_amount`. Missing any should trigger manual-review warning. Final policy is subject to Backend review.
- **Optional when not shown:** tax, subtotal, discount. Never assume the discount/tax is zero if it is absent.
- **Rows:** Missing row fields remain `null` with warning; never infer quantity or fabricated products.

## Confidence, outcomes and errors

`field_confidence` maps paths such as `header.total_amount` to heuristic scores in `[0,1]` (not calibrated probabilities). Missing fields have no score in the Phase 1 code; they are indicated by `null` and warnings.

`outcome`: `SUCCESS` (usable, core fields plus validated row requirements met), `PARTIAL` (some usable data but significant gaps/uncertainty), `FAILED` (no usable structured data). Phase 1 text-only header prototype returns only `PARTIAL` or `FAILED`, pending line-item implementation.

**Needs agreement with M3:** document type names (`PO` versus `PURCHASE_ORDER`), required business fields, date ambiguity policy, row completeness criteria, warning code conventions, success threshold, whether `ocr_text` may be omitted/redacted for retention/privacy.
