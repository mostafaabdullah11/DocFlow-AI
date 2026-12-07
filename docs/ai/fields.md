# DocFlow AI — Field Specification (implemented, v1.0 + v2 additions)

**Owner:** M2 (AI/OCR). **Contract reviewer:** M3 (Backend). The field names below are implemented in `ai/schemas.py` and covered by tests. Formal M3 sign-off is **not recorded** in the repository (see [extraction-contract.md](extraction-contract.md#status-and-open-decisions)).

**Scope:** printed English, Arabic and bilingual invoices and purchase orders; PDF (text layer or scanned), JPG/JPEG, PNG. Arabic **scans** need the Tesseract `ara` model, which is not installed in the current image (see [arabic.md](arabic.md)). Handwriting and other languages are out of scope.

## Header (both document types)

| JSON path | Type | Meaning | Core? |
|---|---|---|---|
| `document_type` | `"INVOICE"` \| `"PO"` | Declared by the caller, validated; never guessed | required input |
| `header.number` | string \| null | Invoice number / PO number | **core** |
| `header.supplier_name` | string \| null | Vendor / seller / supplier (never the buyer or "Bill To") | **core** |
| `header.date` | `"YYYY-MM-DD"` \| null | Invoice date / order date (never the due or delivery date) | **core** |
| `header.currency` | 3-letter uppercase code \| null | From a currency label or an explicit ISO code | **core** |
| `header.total_amount` | money string \| null | Final total (never a subtotal or a quantity total) | **core** |
| `header.subtotal` | money string \| null | Before discount and tax | optional |
| `header.tax_amount` | money string \| null | Stated tax / VAT / GST | optional |
| `header.discount_amount` | money string \| null | Stated discount, as a positive amount | optional |

### `po_reference` (contract v2 only)

| JSON path | Type | Meaning |
|---|---|---|
| `extraction.fields.po_reference` | `FieldDetail` (value: string \| null) | The purchase-order number an **invoice** refers to (`PO Ref`, `Your Order No`, `رقم أمر الشراء`). Reported only on non-PO documents, and only with a label or a PO-identifier pattern (`PO…`, `LPO…`, `P.O.…`). Not part of `header`, so v1 consumers are unaffected. Measured accuracy 96.8% on D1+D2 with 0 spurious values ([ai-evaluation-report.md](../research/ai-evaluation-report.md)). |

Every header field also has a `FieldDetail` under `extraction.fields.<name>` (calibrated confidence, method, reasons, evidence box). See [extraction-contract.md](extraction-contract.md#contract-v2-ai-02-e).

The header is unified for both types. On a PO the optional fields are filled when the PO prints them and are `null` otherwise. `null` means "not found, not present or not applicable". **It never means zero.**

## Line items

| JSON path | Type | Meaning |
|---|---|---|
| `items` | array | Rows of the first item table, in document order |
| `items[].line_no` | integer ≥ 1 | Position in the table |
| `items[].description` | string \| null | Product / service (wrapped lines joined with a space) |
| `items[].quantity` | decimal string \| null | `"2"`, `"1.5"` |
| `items[].unit_price` | money string \| null | |
| `items[].line_total` | money string \| null | |

A row cell the document does not provide, or that cannot be read, is `null` and flagged (`MISSING:items.<i>.<field>`, `LINE_ITEM_INCOMPLETE:<n>`). It is never computed from the other cells.

## Formats

* **Money:** decimal string with exactly two decimals and a dot (`"1234.50"`), never a JSON number. Input formats `1,234.50`, `1.234,50`, `1 234,50`, `EGP 1,234.50` and `$1,234.50` are normalized.
* **Quantity:** decimal string as printed (`"2"`, `"2.5"`, `"2.00"`); thousands separators removed (`1,000` → `"1000"`), a European decimal comma converted (`2,5` → `"2.5"`).
* **Date:** ISO `YYYY-MM-DD`. Numeric input dates are read **day-first** (see [limitations.md](limitations.md#field-extraction)). `29 Oct 2026` and `Oct 29, 2026` are also read.
* **Currency:** one of 22 ISO codes (EGP, USD, EUR, GBP, AED, SAR, KWD, QAR, BHD, OMR, JOD, CAD, AUD, JPY, CHF, INR, CNY, TRY, MAD, TND, NGN, ZAR). Symbols are not converted to codes.

## Required vs. optional: two meanings

* **Schema-required** (always present in the JSON): `document_type`, `header` with all eight keys, `items`, `field_confidence`, `ocr_text`, `outcome`, `warnings`, and `extraction` (always set by `process_document`). Values inside may be `null`.
* **Business-core fields:** number, supplier, date, currency, total. If any is missing, the result gets `MISSING:header.<field>`, outcome `PARTIAL` and review reason `MISSING_CORE_FIELD`.
* **Optional:** subtotal, tax, discount. Their absence alone does not lower the outcome.

## Confidence, warnings, outcome

* `field_confidence` maps `header.<field>` and `items.<i>.<field>` to a heuristic score in `[0, 1]`. **Only values that exist get a score.** A missing value has no score; it has a `MISSING:` warning instead.
* `outcome`: `SUCCESS` (all core fields, at least one row, every row complete, no conflict or amount contradiction), `PARTIAL` (useful data with gaps or a known conflict), `FAILED` (unreadable document, or no core field and no rows).
* `warnings`, `extraction.review_required` and `extraction.review_reasons`: see [extraction-contract.md](extraction-contract.md).
