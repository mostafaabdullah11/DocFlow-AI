# DocFlow AI — PostgreSQL Workspace Integration

## Storage Modes

- postgres: Persistent PostgreSQL authentication and workspace.
- memory: Isolated development workspace for testing.
- PostgreSQL is required in production.

Frontend modes:

- live: PostgreSQL-backed workspace.
- local: Temporary backend workspace.
- demo: Original Sprint 1 mock frontend.

The integrated frontend verifies backend readiness through GET /ready.

## Database Dependencies

Apply the Database Engineer's migrations 001–091.

Migration 092_workspace_integration.sql adds:

- documents.page_count
- validation_issues.workspace_managed
- duplicate_flags.resolution_note
- duplicate_flags.workspace_managed

Migration 092 requires Database Engineer review before shared deployment.

## Workspace APIs

POST /documents
GET /documents
GET /documents/{document_id}
GET /documents/{document_id}/file
GET /documents/{document_id}/preview/{page}

GET /documents/{document_id}/checks
POST /documents/{document_id}/checks/refresh

GET /documents/{document_id}/issues
POST /issues/{issue_id}/acknowledge

GET /documents/{document_id}/duplicate-flags
POST /duplicate-flags/{flag_id}/resolve

GET /dashboard
POST /exports

GET /health
GET /ready

## File Storage

Original document bytes are stored in documents.file_data.

SHA-256 is stored in documents.sha256.

Uploads are limited to 10 MiB and 10 PDF pages.

Supported formats:

- PDF
- JPEG
- PNG

All document queries are scoped by company_id.

## Document Lifecycle

PostgreSQL statuses:

- UPLOADED
- PROCESSING
- PENDING_REVIEW
- REVIEWED
- APPROVED
- DUPLICATE

Extraction outcomes:

- SUCCESS
- PARTIAL
- FAILED

FAILED is an extraction outcome, not a PostgreSQL document status.

## AI and Review Integration Handoff

The AI processing developer owns:

- Extraction execution
- Background processing
- Extraction persistence
- Manual entry
- Invoice–PO matching
- Human review
- Approval

After storing or editing structured extraction data, invoke
refresh_document_checks inside the same database transaction.

Import:

from app.repositories.postgres_workspace_repository import (
    lock_company,
    refresh_document_checks,
)

Required transaction order:

1. Acquire lock_company(session, company_id).
2. Lock and verify the target document.
3. Write invoice or purchase-order data and line items.
4. Update document status and extraction outcome.
5. Flush pending ORM changes when applicable.
6. Invoke refresh_document_checks.
7. Commit the transaction.

The processing developer must not overwrite APPROVED or DUPLICATE documents.

Approval must enforce validation, duplicate resolution and
other agreed business rules inside the backend transaction.

## Dashboard

The dashboard uses v_dashboard_counts.

Document filters are aligned with this database view.

## Validation

Rules R1–R6 are executed using the existing validation engine.

Generated current issues are stored in validation_issues.

Unchanged findings preserve their acknowledgement information.

Obsolete engine-generated findings are removed after data changes.
External findings are retained.

A separate historical validation audit table is not implemented.

## Duplicate Detection

Invoice numbers and supplier names are normalized.

Original file hashes are also compared.

Duplicate pairs are scoped to a single company.

The approved database schema supports one detection basis per pair.

Resolved duplicate decisions are retained.

Automatic reopening of resolved duplicate decisions after data
changes requires an additional agreed business policy.

## Export

Only approved documents belonging to the authenticated company
are eligible for CSV or XLSX export.

CSV formula injection protection is applied.

## Current Limitations

New uploads remain UPLOADED until real AI processing is integrated.

Existing database seed files may contain synthetic PDF bytes
that cannot be rendered by a real PDF viewer.

This module does not implement automatic approval.

Real PostgreSQL verification is required before final acceptance.

## Testing

Unit tests can run with AUTH_STORAGE=memory.

Real PostgreSQL integration tests require
DOCFLOW_TEST_DATABASE_URL pointing to a dedicated database
whose name ends with _test.

Apply all required migrations to the test database before
running integration tests.