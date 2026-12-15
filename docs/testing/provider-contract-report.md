# Provider contract report (QA-02-M, QA-02-N, QA-02-O; F-31, F-32, F-35, F-43)

Measured on 2026-12-15. No private mailbox, tax account or network was used:
every provider is a deterministic fake, a recorded fixture or a strict stub.
Readiness levels follow `external_connections.readiness`:
`EXTERNAL_ACCESS_PENDING` → `MOCK_VERIFIED` → `SANDBOX_VERIFIED` → `LIVE_VERIFIED`.

## 1. Readiness summary (honest status)

| Provider | Contract (mock) | Sandbox / preproduction | Live | Status to claim |
|---|---|---|---|---|
| Gmail (delegated OAuth, `gmail.readonly`) | Pass | NOT RUN — no authorised Google test project | NOT RUN | **MOCK_VERIFIED** |
| Microsoft 365 / Graph (`Mail.Read`) | Pass | NOT RUN — no authorised tenant | NOT RUN | **MOCK_VERIFIED** |
| IMAP (TLS, read-only `EXAMINE`/`BODY.PEEK`) | Pass | NOT RUN — no authorised mailbox | NOT RUN | **MOCK_VERIFIED** |
| Egyptian eInvoicing (ETA) search/read | Pass | NOT RUN — no preproduction credentials | NOT RUN | **EXTERNAL_ACCESS_PENDING** (mock verified) |

Nothing in the paper, poster or demo may describe any provider as live-connected.

## 2. Automated evidence

| Suite (file) | Tests | Result | What it proves |
|---|---|---|---|
| `backend/tests/test_mail_oauth.py` | 14 | Pass | PKCE (RFC 7636 vectors), state bound to tenant + provider, cross-tenant/provider state refused, encrypted credential envelope, unsafe redirect/endpoint URLs refused, no credentials ⇒ explicit not-configured, mail body inert, Graph transport refuses non-mail endpoints |
| `backend/tests/test_email_ingestion.py` | 18 | Pass | Gmail/Graph read-only fetch, pagination, unsafe cursor refused, size limit on decode, retry with backoff (retryable vs non-retryable), bounded pages, lease released on error, invalid cursor, tenant passed through, manual import re-fetches the exact attachment |
| `backend/tests/test_email_sync_completion.py` | 14 | Pass | Expired cursor restarts once (bounded), unsafe cursor not reset, IMAP read-only + `PEEK`, `UIDVALIDITY` change, retryable search failure, classifier mapping/abstention, worker skips disconnected connections and isolates errors |
| `backend/tests/test_ops02_connector_offline.py` | 13 | Pass | Offline fixture provider is network-free, explicit provider errors, factory fails closed without opt-in, invalid cursor never reaches the network, real orchestrator with injected fake |
| `backend/tests/test_extended_sources.py` | 12 | Pass | XLSX: real values, wrong MIME refused, invalid bytes, macros/active content refused, formulas **not evaluated**, extraction requires review |
| `backend/tests/test_eta_connector.py` | 4 | Pass | ETA pagination + normalisation, repeated cursor refused, 30-day window, identifier injection refused |
| **New** `tests/integration/test_eta_readonly_qa02.py` | 36 | Pass | See §3 |
| **New** `tests/integration/test_mail_ingestion_scale_qa02.py` | 1 (scenario) | Pass (63 s) | See §4 |
| `tests/security/test_input_safety.py` | 9 | Pass | Prompt-injection text stays data, CSV/XLSX formula neutralisation, XSS payloads inert, ETA endpoints read-only over the API |

## 3. ETA read-only verification (QA-02-O)

The strict stub implements only `get`; any other attribute (`post`, `put`,
`patch`, `delete`, `request`, `submit`, `cancel`, `reject`, `stream`) fails the test.

* Search and document reads use `GET` on `/documents/search`, `/{uuid}/details`, `/{uuid}/raw` only.
* `EtaConnector`, `TenantEtaConnector` and the real `EtaReadTransport` expose no write method.
* The real transport refuses submission, state-change and cancel URLs, `..` paths, plain HTTP,
  the production host from a sandbox transport, foreign hosts and credentials in URLs
  (`FORBIDDEN_PROVIDER_OPERATION`, raised before any network call).
* Date window: naive times, empty/reversed windows, > 30 days, unknown direction and page
  limits outside 1–5 are refused without a call; exactly 30 days is accepted.
* Continuations: repeated cursor refused, truncation reported (`more=True`) instead of looping,
  oversized (> 50) or malformed pages refused.
* Duplicate official UUID across pages ⇒ one record with the latest status.
* Cancelled, rejected, invalid and credit-note (`c`/`ec`) records are stored as data;
  unknown statuses (e.g. `Paid`), negative or huge totals and unsafe identifiers are refused.
* A record for another taxpayer ⇒ `ETA_TAX_IDENTITY_MISMATCH`.
* Missing or mismatched credential reference ⇒ `EXTERNAL_ACCESS_PENDING` (HTTP 503 in the API).
* **External `Valid` never creates payment, approval or ledger posting:** the sync handler only
  inserts into `external_invoice_records` and `external_invoice_status_events` (plus audit);
  the test parses the handler and fails if payment, approval, allocation or ledger writes appear.

Not covered: authorised vs denied access and expired credentials against the real
preproduction identity service, and provider rate limiting (`429`) from the real API.
These need authorised credentials outside CI.

## 4. Mail ingestion at scale (QA-02-M)

`test_mail_ingestion_scale_qa02.py` drives the production `EmailSyncService` and
`ReleaseEmailIngestionRepository` against the disposable database with a fake mailbox
of **1,000 messages in 100 threads** (Arabic and English subjects, forwards with identical
attachment bytes, body-only messages, executable attachments, unclassifiable PDFs).

| Step | Assertion | Result |
|---|---|---|
| First scan: 429 on call 1, hard failure on call 3 | Retry succeeds; failure releases the lease and closes the provider; exactly the one committed page (50 messages) survives | Pass |
| Resume with new service/repository instances (restart), 429 on call 2 of each run | 1,000 messages, 100 threads, every attachment recorded once; 10 `.exe` REJECTED, 5 PENDING_REVIEW, 200 LINKED | Pass |
| Forward deduplication | 100 canonical documents for 200 linked attachments; one `EXTRACT` job per document | Pass |
| Full historical replay from scratch | 0 new documents; threads, messages, attachments, documents, links and jobs byte-identical | Pass |
| Incremental late message | Exactly one new message and one new document | Pass |
| Tenant isolation | Owner reads the inbox; another company cannot | Pass |
| Disconnect | Next sync refuses with `CONNECTION_UNAVAILABLE` before calling the provider; nothing changes | Pass |

## 5. Gaps and pending items

| Item | Status |
|---|---|
| Live/sandbox OAuth consent, refresh and revocation with Google and Microsoft | EXTERNAL_ACCESS_PENDING |
| ETA preproduction run with authorised credentials | EXTERNAL_ACCESS_PENDING |
| Provider-side rate limits (real 429 headers, `Retry-After`) | Mock only |
| Browser flow: connect demo mailbox → sync → review (QA-02-S) | NOT RUN (no Playwright stack in this environment) |
| Data retention after disconnect (scheduled purge) | Disconnect clears the credential reference (see `docs/devops/connectors.md`); purge timing not automated in a test |

## 6. How to run

```bash
python -m pytest backend/tests/test_mail_oauth.py backend/tests/test_email_ingestion.py \
  backend/tests/test_email_sync_completion.py backend/tests/test_ops02_connector_offline.py \
  backend/tests/test_extended_sources.py backend/tests/test_eta_connector.py -q
python -m pytest tests/integration/test_eta_readonly_qa02.py -q
DOCFLOW_TEST_DATABASE_URL=postgresql://…/docflow_qa2_test \
  python -m pytest tests/integration/test_mail_ingestion_scale_qa02.py -q
```
