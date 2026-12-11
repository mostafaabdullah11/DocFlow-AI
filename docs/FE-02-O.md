# FE-02-O — Unified Email Inbox

## Implementation
- Live workspace `/email` route for OWNER and ADMIN; server authorization remains authoritative.
- Read-only account selection, paginated messages, page-local thread grouping, attachment metadata and classification.
- Explicit Invoice/PO selection for pending review imports. Import requests queue extraction; no approval or financial posting.
- Import status and links to imported documents, source account/message/attachment identifiers.
- React text rendering for untrusted email metadata; no HTML rendering or external remote images. Native buttons and form controls; automatic direction for message text.

## Verification
Run `npm run build`, `npx vitest run src/pages/EmailInboxPage.test.tsx`, and `npx vitest run`. Before the dedicated tests were added, 91 existing frontend tests passed and the production build succeeded. New tests use mocked services and must be executed locally before marking them passed.

## Outstanding integration and limitations
The backend exposes metadata, not raw email body or pre-import attachment bytes. The UI explicitly states these limitations; linked documents can be opened after import. Thus full source content preview is not complete. Threads are grouped within the loaded page rather than across all mailboxes and pages. Real OAuth/provider access, PostgreSQL RLS and end-to-end import/processing remain pending. Sync and import responses are not proof of completed AI extraction. No live financial posting is performed. Verify real provider response contracts, actual attachment rendering and browser accessibility during integration.
