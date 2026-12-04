
# B-03 — Extracted Data Persistence

## 1. Overview

B-03 implements PostgreSQL persistence for structured data extracted from invoices and purchase orders in the DocFlow-AI system.

The service receives an `ExtractionResult` and saves the extracted fields and line items using the existing database schema.

**Status:** Standalone implementation complete; database integration verification pending.

## 2. Implementation

### Main Service

`backend/app/services/extracted_data_persistence_service.py`

Main entry point:

`persist_extraction(document_id, company_id, extraction)`

The service:

1. Validates the extraction outcome and document type.
2. Validates numeric precision and currency format.
3. Opens a database transaction.
4. Locks and verifies the document's company, type, and processing status.
5. Inserts or updates the extracted invoice or purchase order.
6. Replaces the associated extracted line items.
7. Commits the transaction on success or rolls back on failure.

### Supported Documents

- Invoices (`INVOICE`)
- Purchase orders (`PO`)

### Database Tables

| Table | Purpose |
|---|---|
| `documents` | Original document and processing status |
| `invoices` | Extracted invoice fields |
| `invoice_items` | Invoice line items |
| `purchase_orders` | Extracted purchase-order fields |
| `po_items` | Purchase-order line items |

No database migrations were modified.

## 3. Data Validation

### Numeric Precision

The service validates numeric values before opening a database transaction.

| Field | PostgreSQL Type |
|---|---|
| Invoice and PO monetary totals | NUMERIC(14,2) |
| Line-item quantity | NUMERIC(18,3) |
| Line-item unit price | NUMERIC(14,4) |
| Line-item total | NUMERIC(14,2) |

Values exceeding the supported precision or scale are rejected with `ExtractionPersistenceError`.

### Currency

Currency values must contain three ASCII letters. Valid codes are converted to uppercase before persistence.

### Normalization

Invoice and purchase-order identifiers are normalized by converting them to uppercase and removing non-alphanumeric characters.

Supplier names are normalized by converting them to uppercase and standardizing whitespace.

Original extracted values are preserved in their original database columns.

## 4. Transaction Safety and Tenant Isolation

Database writes use a single transaction through SQLAlchemy.

The service:

- Looks up documents using both `document_id` and `company_id`.
- Locks document rows using `SELECT ... FOR UPDATE`.
- Validates the document type.
- Allows persistence only for `PROCESSING` or `PENDING_REVIEW` documents.
- Rejects writes to reviewed or approved documents.
- Uses tenant-scoped foreign-key relationships.
- Uses `ON CONFLICT (document_id)` for parent-record updates.
- Deletes and reinserts existing line items during reprocessing.

An exception during database operations causes the transaction context to roll back.

The transaction behavior has been tested with simulated database sessions but must still be verified using PostgreSQL.

## 5. Unit Testing

Test file:

`backend/tests/test_extracted_data_persistence_service.py`

**Latest dedicated test result: 56 passed.**

Tests cover:

- Invoice persistence.
- Purchase-order persistence.
- Line-item numbering and saving.
- Currency formatting.
- Decimal precision preservation.
- Normalization of identifiers and supplier names.
- Tenant-scoped document lookup.
- Rejection of invalid document types and statuses.
- Failed and partial extraction handling.
- Simulated transaction rollback.
- Parent-record upsert behavior.
- Numeric precision and boundary cases.
- Rejection of missing documents and failed updates.

All dedicated tests use simulated database sessions. They do not require Docker or PostgreSQL.

## 6. Verification Commands

From the `DocFlow-AI-B03` project root:

Set the backend import path:

```powershell
$env:PYTHONPATH = (Resolve-Path ".\backend").Path
```

Run dedicated B-03 tests:

```powershell
& "..\DocFlow-AI\backend\.venv\Scripts\python.exe" -m pytest backend/tests/test_extracted_data_persistence_service.py -q
```

Run the complete backend test suite:

```powershell
& "..\DocFlow-AI\backend\.venv\Scripts\python.exe" -m pytest backend/tests -q
```

## 7. Remaining Integration Work

The following work requires integration or additional verification:

1. Execute real PostgreSQL persistence tests against the existing schema.
2. Verify actual database transaction rollback and constraints.
3. Test concurrent processing and retry behavior.
4. Confirm line-item replacement does not affect downstream workflows.
5. Integrate the persistence service with B-02 background processing.
6. Connect the service to the real extraction results supplied by B-01.
7. Run complete authenticated end-to-end tests.

Docker is not required by the B-03 persistence service itself. PostgreSQL is required for live database verification.

## 8. Git and Delivery Status

Feature branch:

`feature/seif-b03-extracted-data-persistence`

Base branch:

`dev`

Initial WIP commit:

`d1b1c66`

A Draft Pull Request has been opened for ongoing review.

**Do not merge until the required integration and database verification are complete.**
