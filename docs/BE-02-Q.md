# BE-02-Q — Email ingestion

Read-only adapters: Gmail (`gmail.readonly`), Microsoft Graph (`Mail.Read`), and an already authorized read-only IMAP session. No ordinary mailbox passwords are accepted. Migration 127 is required, alongside migration 107 and the document schema. All database operations must use the restricted application role and transaction-local tenant context.

## API and workflow

The email router is registered under the existing workspace API. Owner/Admin permission is required. Create a connection with explicit consent, list or disconnect connections, sync a bounded inbox window, list messages and attachments, and explicitly import an attachment with `document_type` set to `INVOICE` or `PO`. Reconnect uses the connection creation endpoint after disconnect. The import endpoint re-fetches the exact provider message/attachment (up to 20 pages of 50), checks its recorded hash and active connection generation, and calls the same atomic document/provenance/job ingestion path. Unknown document types remain `PENDING_REVIEW`; no financial posting occurs. If the attachment cannot be re-fetched, return a conflict rather than guessing. An already linked attachment is not reclassified into another document.

## Runtime handoff

The default API provider factory returns `EXTERNAL_ACCESS_PENDING`. Deployment must inject an authorized provider factory that binds credentials to the supplied company_id and mailbox, supports refresh/revocation, finite timeouts and sanitized transport errors. No mailbox passwords or credential envelopes are exposed to clients. For Gmail/Graph, the authorized transport must map a confirmed expired pagination token to `EmailProviderError("CURSOR_EXPIRED")`; do not map arbitrary failures to expiration. IMAP detects UIDVALIDITY changes directly. The sync service resets an owned cursor at most once per invocation, preserves the original window and watermark, and relies on idempotent ingestion to replay safely. This is date-overlap synchronization, not native delta/history synchronization.

Run the separate scheduler with `python -m app.services.email_sync_worker --company <authorized-uuid> --provider-factory <trusted_module>:<callable> --interval-seconds 300`. Repeat `--company` for other authorized tenants. The factory must return a read-only provider or raise `EXTERNAL_ACCESS_PENDING`; credentials and company discovery are deployment-owned. The worker skips disconnected connections and uses existing sync leases. No live service has been deployed. The document extraction worker remains BE-02-K.

The adapter uses the existing AI-02-N `ai.intelligence.mail.classifier` interface. The default is manual review; deployment may opt in with `--enable-ai-classification` after AI-owner validation. Only single-attachment messages with AUTO decisions, confidence >= 0.90, no flags/instructions, and INVOICE/PURCHASE_ORDER labels are eligible. This is metadata-only because the current contract does not retain body text; the model was designed for subject/body/attachment names, so accuracy must be validated before enabling. Other classes, errors and ambiguous results abstain. API-triggered synchronization remains manual review by default. No automatic financial posting is permitted.

## Verification

Run `python -m pytest tests/test_email_ingestion.py tests/test_email_sync_completion.py -q` and the full suite. Tests are deterministic unit/orchestration tests, not real PostgreSQL or live mailbox verification. Before release verify tenant isolation, consent/disconnect races, replay/deduplication, rollback and queue handoff against migrated PostgreSQL, and each provider with authorized sandbox credentials. Verify large mailbox behavior, pagination expiry, and bounded attachment refetch. No claim of LIVE_VERIFIED is made.
