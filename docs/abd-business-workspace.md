# Abd El-Salam — Business Workspace (independent development)

Scope: A1 (BE-02-F/G/H, FE-02-E/F/I), A2 (BE-02-L/S/U, FE-02-H/Q/R/S), A3 (BE-02-M/N/T, FE-02-J/K/T). The owner of authentication, shared permissions, company settings, audit infrastructure, worker and external connectors is unchanged. This package extends the existing application; it does not introduce a second database or service.

## Local operation

Use `APP_ENV=development`, `AUTH_STORAGE=memory`, `AI_PROCESSING_MODE=fake` and a local JWT secret. Start the existing FastAPI server and the frontend with `VITE_DOCUMENTS_MODE=local`. Open `/operations/business` after login. The existing `/operations` and `/operations/intelligence` routes remain available. The package routes are registered only in development/testing memory mode. All financial fixtures must be treated as synthetic; a user attestation on a fixture is not a bank/ETA/delivery verification.

## API contract

All paths below are under `/operations`. Authentication and company identity come from the existing `CurrentUser` dependency, never from request-body company IDs. The existing Admin/Employee runtime remains in place; the approval service can evaluate Owner/Manager test fixtures. Errors use the existing application error mechanism. Money values use Decimal in the service; serialized financial amounts are strings. Writes that use revision tokens reject stale state. Business read endpoints use private/no-store where applicable.

| Method/path | Behaviour |
| --- | --- |
| GET /work-queue | Paginated document queue with search, status, fixture/live-document selection, currency, supplier, date, amount, archive, sort and my-approval filters; separate validation and low-confidence counters. |
| POST /work-queue/bulk | Admin archive/restore batch; item ID + revision, action and reason; per-item success/error results. |
| POST /documents/{id}/actions | Existing review/approve/reject/reopen/archive/restore/comment route; risk-aware approval policy, reason and revision checks. |
| PATCH, DELETE /comments/{id} | Owner-only edit/delete; document/revision contract; deleted comments remain historical metadata. |
| GET /notifications | Current-recipient list, unread count, code/unread filters and pagination. |
| POST /notifications/{id}/read, /notifications/read-all | Existing recipient-scoped read actions. |
| GET, PUT /notification-preferences | Local per-code mute preferences; N9 is mandatory. |
| POST /intelligence/documents/{id}/notify | Explicit local risk/duplicate notification generation; deduplicated by recipient, document, code and evidence/event key. |
| POST /financial/fixtures | Explicitly load the existing synthetic ledger scenario. |
| POST /financial/canonical-fixtures | Register a synthetic canonical invoice/PO/credit line, with manual/email/ETA source provenance and reviewed reason. Does not connect to a provider. |
| POST /financial/match-preview | Read-only validation/impact of proposed invoice-to-order allocation. |
| POST /financial/match-decisions | Confirm/reject an explicit matching decision using a revision, actor, reason and UUID key. No allocation posted by acceptance alone. |
| POST /financial/allocations, /financial/reversals | Existing exact ledger posting/reversal APIs; canonical lines require an eligible confirmed decision. |
| POST /financial/verified-fixtures | Record synthetic payment or delivery attestation with key, target, amount, evidence reference and reason. |
| GET /order-history; POST /order-history/{id}/preview, /apply | Order versions and change impact; revisions guard stale proposals. |
| GET /reconciliation | Reconcile local ledger totals and expose reference evidence. |
| GET /analytics/overview | Currency-separated current balances, posting history, supplier and outstanding summaries. |
| GET /analytics/forecast | Existing AI forecasting module over selected-currency signed monthly postings; insufficient-data state. |
| GET /reports/{kind} | JSON, CSV or XLSX output, using safe export cells. Kinds: spend-by-supplier, monthly-spend, approval-turnaround, extraction-quality, anomalies, po-matching. |
| GET /copilot/suggestions; POST /copilot/query | Existing AI NLU, fixed allowed read-query branches, per-tenant permissions, result rows, source references, charts where applicable and unsupported/insufficient-data responses. |

The FastAPI request models in `app/api/business_completion.py` and `app/api/financial_operations.py` are the executable local contracts. Examples in `tests/test_business_completion.py` and `frontend/src/pages/BusinessWorkspacePage.test.tsx` exercise the local fixtures; they do not require Seif's unfinished API.

## Financial rules

- Separate synthetic posted ledger totals from extraction totals and from actual payment/delivery evidence. Report dates for financial postings are posting dates; document reports use document dates. Never add different currencies.
- A canonical line includes kind, supplier/tax identity, number, line number, currency, quantity, UOM, gross, net, tax, discount, due date and source reference. Net is after discount; gross = net + tax. Exact Decimal arithmetic and reviewed component allocations are used. Credit/reversal events are signed. Conflicting copies are rejected instead of silently creating another financial line.
- Matching decisions and posting are distinct actions. A reviewed canonical allocation has an actor, revision, amount, quantity and reason; the event key supports safe replay. Order change previews do not mutate the ledger.
- Existing sample scenario: PO-001 = 500,000 EGP; invoiced 350,000 EGP; remaining 150,000 EGP; 70%. Order, invoicing, payment, execution and document states remain separate.

## Verification and limitations

Linux review run: 444 backend tests passed, 22 PostgreSQL tests skipped (no database configured); 98.97% combined statement/branch coverage across the seven selected business modules. A test-only password hashing compatibility shim was used because pwdlib was unavailable in the review environment; it is not part of these source files. Frontend TypeScript and ESLint completed successfully. Vitest and Vite production build for this revision require a native dependency installation for the host; Windows dependencies supplied in the source archive could not be used to run Vitest on Linux. Re-run with real pwdlib and native dependencies on the target machine.

The implementation remains a local independent-development adapter, not production financial software. Pending integration: PostgreSQL repositories and transaction boundaries against the final M1 schema, Seif's four-role permission/company settings and audit service, worker/auth event triggers for N1/N2/N9/N10 and durable notification dispatch, real source ingestion/reconciliation and verified evidence. Risk alerts are explicitly requested locally, not scheduled. Bulk actions currently cover archive/restore only; the queue does not cover every final filter. Existing legacy production workflow is not replaced. Synthetic canonical lines are individually represented in the ledger; full multi-line order grouping and real backfill/recovery are not demonstrated. Tax-bearing gross amendments require a reviewed component change contract and are refused. Copilot supports the fixed local execution branches but complete bilingual evaluation, specific linked provenance for each result and all final acceptance tests remain unverified. No external provider credentials or live payment/delivery assertions are included. Do not mark all 19 tasks as accepted or deploy the memory adapter as production.