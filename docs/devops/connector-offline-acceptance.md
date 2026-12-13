# OPS-02 L/M/N/O — integration acceptance and safe demo

## Existing code reused

- `app.integrations.mail_oauth` implements Gmail and Microsoft consent, PKCE, token security, and strict transport; existing `backend/tests/test_mail_oauth.py` covers offline contracts.
- `app.integrations.email_providers` implements Gmail, Graph, IMAP and `MockEmailProvider`.
- `app.services.email_sync_worker` implements periodic per-tenant sync, pause/skip and exception handling, with dependency injection.
- `app.integrations.eta_connector` and runtime support read-only ETA integration.

## Additions in this kit

- `OfflineFixtureProvider` converts the four existing **generic synthetic scenario files** into a deterministic, read-only **mail** contract for Gmail/Graph/IMAP. ETA fixture is deliberately not treated as real ETA API data.
- `offline_fixture_provider` is **fail-closed** unless `DOCFLOW_OFFLINE_FIXTURES=1`. Never enable this flag in staging or production.
- `test_ops02_connector_offline.py` exercises typed paging, revocation/rate-limit/timeout behavior, explicit opt-in, tenant worker orchestration, and OAuth PKCE offline.
- CI and `verify-connectors-offline.ps1` run existing integration tests and the new tests without external provider credentials or a database.

## Run locally (Windows PowerShell)

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
python -m pytest backend/tests/test_ops02_connector_offline.py backend/tests/test_mail_oauth.py backend/tests/test_email_sync_completion.py -q --tb=short
```

## Acceptance: not yet complete

- **L**: Real Google/Microsoft developer app registrations, matching HTTPS callback URIs, tenant consent and revocation, secure secret provisioning and audit evidence need real provider access.
- **M**: Live connector polling and ETA sync need database-role verification, per-tenant leases, retry/backoff metrics and a supervised container/service in staging. Existing worker logic is reusable; do not add an unreviewed live worker to `compose.prod.yaml`.
- **N**: Tests above verify synthetic contract behavior, not provider API fidelity. Add mocked transport response cases matching actual Google/Microsoft/IMAP/ETA formats.
- **O**: Fully offline demo needs cold-start test with network disconnected, deterministic seed/reset and screenshots from the actual UI. The above is a CLI/unit contract demonstration only.

Do not claim real authorization, live synchronization, or full offline demo solely from green tests.
