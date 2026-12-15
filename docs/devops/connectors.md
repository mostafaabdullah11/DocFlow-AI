# External connectors: configuration and operation (OPS-02-L/M)

Connectors bring business documents in **read-only**: business mailboxes (Gmail,
Microsoft 365) and the Egyptian Tax Authority eInvoicing API. All provider content
is untrusted data (see `docs/security/threat-model.md`, T12, T17 and T18).

| | |
|---|---|
| Code | `backend/app/integrations/mail_oauth.py` (consent, PKCE, token sealing), `email_providers.py` (Gmail, Graph, IMAP, mock), `eta_connector.py` (read-only ETA), `connector_runtime.py`, `offline_fixture_provider.py` |
| Offline acceptance | `docs/devops/connector-offline-acceptance.md` |
| Status | Offline contract tests pass. **Live provider access is pending**: no Google or Microsoft app registration and no ETA credentials exist yet (`docs/testing/external-access-readiness.md`) |

## 1. Configuration (server environment, never committed)

| Variable | Purpose | Rule enforced by the code |
|---|---|---|
| `DOCFLOW_CONNECTOR_ENCRYPTION_KEY` | Fernet key that seals OAuth tokens at rest | Missing or invalid → connector answers `EXTERNAL_ACCESS_PENDING` |
| `DOCFLOW_GMAIL_CLIENT_ID`, `DOCFLOW_GMAIL_CLIENT_SECRET`, `DOCFLOW_GMAIL_REDIRECT_URI` | Google OAuth client | Redirect must be `https://`, with no user info, query or fragment |
| `DOCFLOW_MICROSOFT365_CLIENT_ID`, `…_CLIENT_SECRET`, `…_REDIRECT_URI` | Microsoft identity platform (`organizations` tenant) | Same redirect rule |
| `DOCFLOW_OFFLINE_FIXTURES` | Enables the synthetic offline provider for demos | **Never** set in staging or production; fail-closed unless `1` |

Without these variables the UI shows the connector as "access pending". No error
detail and no partial token is exposed.

## 2. Requested permissions (least privilege)

| Provider | Scopes | Write access |
|---|---|---|
| Gmail | `https://www.googleapis.com/auth/gmail.readonly` | None |
| Microsoft 365 | `Mail.Read`, `User.Read`, `offline_access` | None |
| ETA | Document search and get on `api.invoicing.eta.gov.eg` (sandbox: `api.preprod.invoicing.eta.gov.eg`), `/api/v1.0/documents` | None. DocFlow has no submit, cancel or reject call (`test_eta_integration_exposes_no_submission_or_mutation_of_tax_records`) |

A token response whose granted scopes are not a subset of the requested ones is rejected.

## 3. Provider registrations still needed

| Step | Owner | Evidence to record |
|---|---|---|
| Google Cloud project, OAuth consent screen (internal/testing), web client with the production and staging callback URLs | M5 + M3 | Screenshot of the client (ID only), callback list |
| Microsoft Entra app registration (multi-tenant `organizations`), redirect URIs, delegated `Mail.Read`, `User.Read` | M5 + M3 | Screenshot of API permissions |
| ETA preprod (sandbox) API client for the test taxpayer | Team / supervisor | Confirmation e-mail; credentials only in the secret store |

## 4. Operating the connectors

* **Connect**: Admin → Connections → provider → consent. State, PKCE and the
  connection binding are checked on the callback.
* **Pause / resume / disconnect**: `POST /connections/{id}/pause|resume|disconnect`.
  Disconnect removes the connection's reference to its sealed credentials
  (`credential_envelope_ref = NULL`, `backend/app/api/release_connections.py`).
* **Backfill and retention**: `POST /email/connections/{id}/backfill` (bounded
  history) and `/retention` (how long raw messages are kept).
* **ETA sync**: `POST /eta/connections/{id}/sync`; status at `GET /eta/sync-status`.
* **Failure categories** (shown to users and in logs): `EXTERNAL_ACCESS_PENDING`,
  revoked consent, rate-limited, timeout. Retryable provider errors get
  3 attempts with exponential backoff (waits of 1 s, then 2 s;
  `backend/app/services/email_sync_service.py::fetch_with_retry`). Non-retryable
  errors, such as revoked consent, are reported, and the user reconnects.
* **Audit**: `connection.pause`, `connection.resume`, `connection.disconnect`,
  `connection.backfill_requested`, `connection.retention`, `eta.connect` and
  `eta.sync` are written to the tamper-evident audit log.

## 5. Monitoring

Connector polling runs in the backend's sync worker. Its failures appear in the
structured logs, in the API 5xx ratio and in the "Processing" dashboard once imported
documents enter the job queue (`docs/devops/monitoring.md`). Per-connector metrics
are a follow-up (remaining gate M).
