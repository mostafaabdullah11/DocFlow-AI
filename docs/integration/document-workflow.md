# DocFlow AI — Intelligent Document Workflow

## Scope

This module implements:

- Integration with the existing AI extraction pipeline.
- Background document processing.
- Extraction persistence in PostgreSQL.
- Manual data entry and correction.
- Invoice and purchase order matching.
- Human review.
- Administrator approval.
- Extraction confidence visualization.

## Existing Team Components

The module reuses:

- Database migrations and constraints from M1.
- AI processing pipeline from M2.
- Workspace, validation and duplicate detection services.
- Existing authentication and company isolation.
- Existing frontend design system.

No original Database Engineer migrations are modified.

Migration 092 from the workspace integration is required.

## AI Processing

Fake mode:

AI_PROCESSING_MODE=fake

Uses the existing FakeAIAdapter.

Results are explicitly marked as mock data.

Real mode:

AI_PROCESSING_MODE=real

Uses the existing ai.pipeline.process_document interface.

RULES_ONLY is the default extraction mode.

No external LLM provider receives documents through
this adapter.

Real extraction requires the dependencies in
ai/requirements.txt.

Image and scanned-PDF OCR additionally requires
the OCR system dependencies documented by the
AI Engineer.

## Lifecycle

UPLOADED -> PROCESSING -> PENDING_REVIEW
PENDING_REVIEW -> REVIEWED -> APPROVED

PENDING_REVIEW and REVIEWED documents can be edited.

Saving corrections resets the document to PENDING_REVIEW.

Confirmed duplicate documents become DUPLICATE.

APPROVED and DUPLICATE documents are read-only.

Extraction outcome remains a separate field:

- SUCCESS
- PARTIAL
- FAILED

A failed extraction can be corrected through manual entry.

The original AI outcome is preserved after manual correction.

## API Endpoints

GET /documents/{id}/status

POST /documents/{id}/process

POST /documents/{id}/reprocess

PUT /documents/{id}/data

POST /documents/{id}/review

POST /documents/{id}/approve

GET /documents/{id}/po-candidates

POST /matches

GET /documents/{id}/matches

DELETE /documents/{id}/matches/{match_id}

## Concurrency

Document mutations use company-scoped transactions.

Document revisions are checked through updated_at.

An obsolete background processing attempt cannot
overwrite a newer processing attempt.

## Matching

Invoice and purchase order comparisons cover:

- Supplier
- Currency
- Total amount
- Normalized item descriptions
- Quantity
- Unit price
- Line totals

Comparisons are persisted in po_matches.

A fingerprint is stored for each compared document.

A comparison becomes stale when its source values change.

Stale comparisons must be refreshed or explicitly removed
before invoice approval.

A comparison is informational and does not automatically
approve either document.

## Approval Rules

- Administrator account required.
- Document must be REVIEWED.
- Required fields must be complete.
- Unacknowledged financial errors block approval.
- Unresolved or confirmed duplicate flags block approval.
- Unverified mock extraction cannot be approved.
- Stale saved PO comparisons block invoice approval.

Approval records the approving user and timestamp.

## Frontend

Live review route:

/documents/:id/review

The route includes:

- Original document preview
- Extraction status
- Automatic status polling
- Editable fields and line items
- Confidence indicators
- Validation issues
- Duplicate decisions
- Purchase order comparison
- Review and approval controls

The existing document details page remains available.

## Background Processing Limitations

Processing uses FastAPI BackgroundTasks.

The database persists document state and extraction results.

Background tasks themselves are not durable jobs.

A stalled processing attempt can be retried after 20 minutes.

Automatic worker recovery and a distributed durable queue
require separate DevOps integration.

## Testing

Backend unit tests do not require an external AI service
or a PostgreSQL server.

PostgreSQL integration tests use a dedicated test database.

No live Gemini API calls are made by workflow unit tests.

Final acceptance requires live PostgreSQL tests,
real extraction tests and browser end-to-end verification.