# DocFlow AI — Sprint 1.1 Document Contracts (proposed)

**Status:** Draft for Backend, Frontend, AI/OCR and QA review. **Not implemented endpoints.**

## Conventions
- JSON keys: `snake_case`; entity IDs: UUID strings; timestamp: timezone-aware ISO 8601.
- Date-only fields: `YYYY-MM-DD`. Currency: 3-letter code (e.g., EGP, USD).
- Money and quantities: backend `Decimal`, serialized as decimal **strings** in JSON (e.g. `"123.45"`) to avoid floating-point rounding. No currency conversion.
- Unknown extracted values use `null`, not invented values; line_items can be empty.
- Confidence scores are numeric from 0 to 1; missing fields may have no confidence entry.
- OCR method and confidence are reported by the real AI module; the fake adapter will explicitly use `MOCK`.
- `SUCCESS`: an extracted payload is present; `PARTIAL`: some data extracted with warnings; `FAILED`: extraction unsuccessful. `SUCCESS` is not a claim of business validation.
- The `invoice` and `purchase_order` properties are mutually exclusive. `document_type` is always `INVOICE` or `PO`.

## Field definitions
- Shared extraction fields: `supplier_name`, `currency`, `line_items` (description, quantity, unit_price, line_total), `total_amount`.
- Invoice: `invoice_number`, `invoice_date`, `subtotal`, `tax_amount`, `discount_amount`.
- PO: `po_number`, `order_date`.
- On upload, `document_type` and file are required. On extraction, absent/uncertain fields are nullable; use warnings and `PARTIAL` when significant information is missing. Required business fields for approval will be decided with Backend/QA; extraction does not approve documents.

## Planned endpoints (from docs/api.md; not live in Task 1)
| Method | Path | Response (planned) |
|---|---|---|
| POST | `/documents` | `201 DocumentResponse` (multipart: `file`, `document_type`) |
| GET | `/documents` | `200 DocumentListResponse` (`page`, `page_size`; optional search/filter to agree) |
| GET | `/documents/{id}` | `200 DocumentResponse` |
| GET | `/documents/{id}/file` | Original binary document |
| GET | `/documents/{id}/status` | `200 DocumentStatusResponse` |
| POST | `/documents/{id}/reprocess` | Request processing again; exact status code TBD |

All document endpoints require JWT. Company scope comes from the authenticated user, **not** a request-supplied `company_id`. Only company-owned documents are visible. Permissions beyond authentication await team approval. Error envelope remains `{"error":{"code":"...","message":"..."}}`.

**Limits:** PDF/JPG/JPEG/PNG; 10 MB max; PDF 10 pages max; server must validate actual content, not just filename. Local mock uploads must not be described as persistent database storage.

## Example: extraction response fragment
```json
{
  "document_type": "INVOICE",
  "outcome": "PARTIAL",
  "method": "MOCK",
  "invoice": {
    "invoice_number": "INV-2026-105", "supplier_name": "Example Supplies", "invoice_date": "2026-10-20", "currency": "EGP",
    "line_items": [{"description": "Office supplies", "quantity": "2", "unit_price": "150.00", "line_total": "300.00"}],
    "subtotal": "300.00", "tax_amount": null, "discount_amount": null, "total_amount": "300.00"
  },
  "purchase_order": null,
  "confidences": [{"field":"invoice_number","score":0.85}],
  "warnings": [{"code":"MISSING_FIELD","message":"Tax amount not detected.","field":"tax_amount"}]
}
```

## Handoff decisions still needed
1. Agree required fields for **review and approval**, distinct from nullable OCR fields.
2. Agree permitted document status transitions and whether `APPROVED` is available at this stage.
3. Agree whether `POST /documents` returns `UPLOADED` or `PROCESSING` and exact async behavior.
4. Agree search and filter query parameters and the reprocess endpoint response code.
5. Verify Database Engineer schema and AI Engineer's JSON contract before integration.

**Source:** `docs/api.md` §14 reserves document routes and `document_id`/`document_type`; Backend/Frontend/AI assignments define document fields and formats.
