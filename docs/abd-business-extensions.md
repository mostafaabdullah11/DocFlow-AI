# DocFlow AI — Abd El-Salam Business Extensions

## Scope

This extension belongs to the A1, A2 and A3 independent
full-stack packages assigned to Abd El-Salam.

It extends the existing FastAPI and React application.

It does not replace authentication, MFA, session security,
external source connectors, database migrations or the
shared design system.

## Runtime

The extension is registered only in development or testing
mode with AUTH_STORAGE=memory.

All ledger fixtures are synthetic. Financial verification
fixtures must not be interpreted as bank-confirmed payments,
actual deliveries or official ETA records.

The existing production PostgreSQL routes remain unchanged.

## Backend modules

- app/services/order_views.py
- app/services/notification_service.py
- app/api/business_extensions.py

The existing financial ledger remains the source of monetary
amounts and posting events.

Grouped purchase orders aggregate canonical order lines
without introducing another monetary database.

## Document workflow

GET /documents/{id}/approval

Returns the current approval revision, required steps,
completed steps, eligible roles and denial reason.

POST /documents/{id}/review
POST /documents/{id}/approve
POST /documents/{id}/reject
POST /documents/{id}/reopen
POST /documents/{id}/archive
POST /documents/{id}/restore

Request example:

    {
      "revision": "64-character revision returned by the API",
      "reason": "Reviewed current document evidence"
    }

These local routes delegate to the existing business
approval and document lifecycle service.

Stale revision submissions return HTTP 409.

PUT /documents/{id}/data

Uses the existing SaveDocumentRequest schema.

Saving corrected document data invalidates previous approval
steps and triggers local risk evaluation.

GET /approvals/queue

Returns documents that the authenticated user is eligible
to approve.

GET /documents/{id}/comments
POST /documents/{id}/comments
GET /documents/{id}/timeline

Existing comment ownership and timeline rules are preserved.

## Advanced document management

GET /operations/extended/documents

Supported filters:

- Search
- Supplier
- Currency
- Status
- Date range
- Amount range
- Language
- Risk
- Uploader
- Archive state
- Open flags
- My approvals
- Pagination
- Sorting

Amount sorting requires one selected currency.

The language indicator is derived from extracted text.
It is not an independently verified language classifier.

POST /operations/extended/documents/bulk

Supported actions:

- Archive
- Restore
- Reprocess
- Export

Every document has a separate result.

A batch accepts at most 100 distinct document IDs.

Reprocessing in this adapter is restricted to synthetic
documents and uses the existing FakeAIAdapter.

POST /operations/extended/documents/export

Exports selected active approved documents as CSV or XLSX
using the existing safe export service.

## Matching and intelligence

GET /documents/{id}/anomalies
GET /documents/{id}/po-suggestions

These endpoints expose the existing local intelligence
service results.

GET /operations/extended/compare/{left}/{right}

Returns extracted header differences and the source line
items for both documents.

The frontend presents document previews side by side.

Index-based line differences are explicitly distinguished
from semantic line alignment.

Candidate acceptance records a review decision. It does not
automatically create a financial posting.

## Purchase orders

GET /purchase-orders
GET /purchase-orders/{key}
GET /operations/extended/orders
GET /operations/extended/orders/{key}

Canonical lines are grouped using supplier tax identity,
document number, currency and supplier.

The grouped view includes:

- Gross order value
- Invoiced value
- Remaining value
- Invoicing progress
- Individual line balances
- Execution status
- Payment status
- Document status
- Version history
- Posting history
- Source references
- Linked invoice balances

Financial amounts are calculated with Decimal.

Different currencies are never added together.

## Order amendments

POST /operations/extended/orders/{key}/change/preview
POST /operations/extended/orders/{key}/change/apply

The request contains:

- Current group revision
- Review reason
- Cancellation flag
- Changed line quantities
- Net amounts
- Tax amounts
- Discount amounts
- Gross amounts

The backend validates all proposed changes using a private
copy of the existing ledger.

An invalid line prevents the group operation from committing.

Amendments cannot reduce an order below posted components
or recorded delivered quantities.

Cancellation cannot destroy existing financial postings.

ComponentVersion records preserve the historical monetary
components of amendments performed through this interface.

## Analytics and exceptions

GET /analytics/orders
GET /operations/extended/metrics
GET /exceptions

Metrics are grouped by currency.

Exceptions identify:

- Missing documents
- Unlinked invoices
- Overdue invoices
- Partially paid invoices
- Overpaid invoices requiring review
- Over-invoicing
- Delivered orders awaiting invoicing
- Stale matching decisions

GET /operations/extended/suppliers

Returns supplier spending, spending share, monthly totals,
source references and forecasting results.

Forecast results use the existing intelligence module.

GET /operations/extended/price-changes

Exposes price-change anomaly signals from extracted invoice
history.

GET /operations/extended/backfill-preview

Read-only inventory of legacy approved documents that need
canonical identity review.

No backfill migration is performed by this endpoint.

## Notifications

GET /notifications
GET /notifications/unread-count
GET /operations/notifications/unread-count

POST /notifications/{id}/read
POST /notifications/read-all

The existing recipient-scoped notification service is reused.

New order notification codes:

- PO_CHANGED
- PO_CANCELLED
- ORDER_EXCEPTION

Order amendments emit notifications under the same local
workspace lock.

POST /operations/extended/alerts/evaluate

Evaluates financial exceptions and deduplicates alerts by
evidence and date.

The processing_event and risk_event functions provide
trusted local processing hooks.

The shared authentication and external worker integrations
must use the agreed notification contract.

## Copilot

POST /operations/extended/copilot

Delegates to the existing read-only business Copilot.

The local audit logger records the actor, company and intent,
not the raw question.

The frontend keeps up to 20 question-and-answer turns in
memory, scoped to the current session version.

No question is stored in browser localStorage.

## Frontend

Route:

    /operations/business/extended

Available views:

    /operations/business/extended?view=documents
    /operations/business/extended?view=matching
    /operations/business/extended?view=orders
    /operations/business/extended?view=insights

The notification bell opens the notification drawer.

The drawer also provides access to Financial Copilot and
Business tools.

Existing AriesWorkspace, theme tokens, CSS classes and
GUI reference files are preserved.

## Automated tests

Backend:

- tests/test_order_views.py
- tests/test_business_extensions.py

Frontend:

- src/pages/BusinessExtendedPage.test.tsx

Backend review results:

- 454 passed
- 22 skipped
- Zero failed tests
- 93 percent rounded combined coverage across the nine
  measured business modules

The backend review used a test-only password-hashing
compatibility adapter because pwdlib was unavailable in the
review environment. That adapter is not shipped.

TypeScript and targeted ESLint checks succeeded.

The Windows-specific Node dependencies prevented execution
of Vitest and the production build in the review environment.

## Acceptance boundaries

This extension is an independent local implementation.

Full four-role permission verification, durable database
transactions, provider recovery, complete automatic event
integration, end-to-end matching provenance, all financial
report acceptance scenarios and full browser visual
verification remain outstanding.

The code must not be described as a fully accepted
production implementation of all 19 assigned tasks.

Do not deploy synthetic ledger fixtures as live financial
records.