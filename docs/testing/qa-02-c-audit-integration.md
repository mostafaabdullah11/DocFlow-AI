# QA-02-C — Tranche 10: Audit logs and tamper detection (F-14)

**Status: authored, NOT RUN against integrated v2.** Master plan §§6.2, DB-02-C, BE-02-D, QA-02-C/D/G. Uploaded dev `07950cb` plus QA tranches 1–9. Database branch `feature/db-02-core-schema` contains `105_audit_logs.sql`, `110_row_level_security.sql`, and `137_audit_concurrent_chain.sql`. Backend `feature/seif-BE-02-B` contains a repository-agnostic `audit_service.py`; its repository protocol explicitly leaves database persistence to a later adapter. No final `/audit-logs` implementation was located on the inspected branch. These are integration dependencies, not newly confirmed runtime defects.

| Case IDs | Tests | Latest runtime result |
|---|---|---|
| AUD-EVT-01/02 | Successful login (actor, role, request ID, IP, user agent); known-account login failure | NOT RUN |
| AUD-EVT-03/04 | User creation and update produce exactly one matching persisted event | NOT RUN |
| AUD-EVT-05/06 | Denied request persisted with DENIED outcome; logout event | NOT RUN |
| AUD-SEC-01 | Stored audit details exclude selected actual credential values and forbidden keys | NOT RUN |
| AUD-DB-01 | UPDATE/DELETE refused; TRUNCATE privilege absent (3 cases) | NOT RUN |
| AUD-DB-02 | Per-company chain verifies and RLS excludes other company without app filter | NOT RUN |
| AUD-DB-03 | 16 inserts from independent restricted connections; chain remains intact | NOT RUN |
| AUD-API-01/02 | Verify endpoint vs database; filtered list and CSV vs persisted probe | NOT RUN |
| AUD-API-03 | Admin allowed, Manager/Employee denied for all three audit endpoints (3 cases) | NOT RUN |
| AUD-DB-04 | Opt-in tamper simulation detects first modified row; changes rolled back | NOT RUN |
| AUD-API-04 | List and export do not disclose another company's probe | NOT RUN |

## Verification and commands

19 cases collected; 19 skipped with `DOCFLOW_TEST_DATABASE_URL` unset. No integration pass claimed. Collection proves only that imports and parametrization work. The v2 restricted-role fixture remains enforced. `qa.probe` rows are fictional direct database inserts used solely to isolate persistence/security/API read controls, not proof of service event generation. The tamper case is off by default and is only for an isolated disposable database, using a second privileged URL pointing at the same host/port/database as the restricted URL. It checks the unique probe before disabling the trigger and rolls back both data and DDL. Never run against staging/production; no other workload should use that database.

```bash
python -m pytest tests/integration/qa02_audit_v2.py --collect-only -q
# After v2 integration, configured restricted *_test DB:
python -m pytest tests/integration/qa02_audit_v2.py -v -rs --tb=short
```

For the privileged tamper case only, provide `QA02_AUDIT_ADMIN_DATABASE_URL` securely in the shell and set `QA02_AUDIT_TAMPER_OPT_IN=1`; never commit credentials. Run on a separate disposable database with no concurrent workload. A privileged account must be able to alter the trigger and view the relevant tenant. Failure to configure the tamper connection is NOT RUN, not pass.

## Remaining work and assumptions

- Action names (`auth.login`, `auth.logout`, `user.create`, `user.update`), known-account failure tenant assignment, HTTP response `items`/verification fields, filter parameter and CSV headers are draft expectations pending final BE-02-D wire contract. `access.denied` and uppercase DB outcomes follow the master plan. Confirm IP handling with the real TestClient (its host may not be an IP address) or use an HTTP test client configured with a fictional valid IP.
- Remaining mandatory actions (MFA, lockout, refresh reuse, session revocation, password/MFA resets, ownership, document lifecycle and file download, comments, duplicate/anomaly/match operations, exports and copilot), financial old/new values, no OCR/file data or recovery secrets, pagination/date filters and atomicity need dedicated tests. This tranche only covers the listed subset. A 1,000-row chain, repeated concurrency runs, full tamper/trigger tests, and frontend audit verification remain outstanding. No production data or LLM is used.
- Draft suites use explicit filenames (`qa02_*.py`), so default pytest discovery/CI does not automatically include them. Wire them into the final CI gates and run on integrated v2; do not mark QA-02-C complete merely because ten groups are drafted.
