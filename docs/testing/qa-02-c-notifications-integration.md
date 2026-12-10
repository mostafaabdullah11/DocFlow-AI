# QA-02-C — Tranche 9: Notifications (F-19)

Status: draft integration scenarios; **NOT RUN**. Source: master plan §§6.8, 6.4, BE-02-G, DB-02-E, FE-02-E, QA-02-C/D/G. Base: uploaded dev `07950cb` plus QA tranches 1–8. The uploaded `feature/db-02-core-schema` contains migration 125 for notifications/preferences; dev ends at 092. No notification service implementation was located in the uploaded backend branches. No new product defect is claimed from collection or skips.

| Cases | Coverage | Latest result |
|---|---|---|
| NOT-01/02 | Successful processing and exhausted job (DEAD); only uploader receives N1/N2 | NOT RUN |
| NOT-03 | N3 only eligible approvers; uploader/reviewer excluded by SoD | NOT RUN |
| NOT-04 | N4 Admin/Owner after first approval; no premature N5 | NOT RUN |
| NOT-05/06 | N5/N6 to uploader and reviewer; rejection reason | NOT RUN |
| NOT-07 | Actual same-file duplicate detection; N7 uploader and Managers | NOT RUN |
| NOT-08 | Seeded history, actual risk HIGH and N8 Admin/Owner | NOT RUN |
| NOT-09 | Password change and MFA enable, only affected user; no credential in body | NOT RUN |
| NOT-10 | Role change, approval limit change, reactivation (3 cases), affected user | NOT RUN |
| NOT-API-01/02 | Unread list/count, idempotent mark-read, persisted read time, read-all scoped to own user | NOT RUN |
| NOT-API-03 | Same-company and cross-company notification access denied | NOT RUN |
| NOT-PREF-01/02 | N10 opt-out and mandatory N9 | NOT RUN |
| NOT-TXN-01 | Denied approval produces no N5; status unchanged | NOT RUN |

Collection: 19 cases discovered. Execution with `DOCFLOW_TEST_DATABASE_URL` unset: 19 skipped, no successful runtime checks. The guard in `qa02_auth_v2.py` remains unchanged. `QA02_QUEUE_EXCLUSIVE=1` is additionally required for document event tests; do not run those with external workers on the same dedicated disposable DB. No production data or external LLM is used.

## Commands

```bash
python -m pytest tests/integration/qa02_notifications_v2.py --collect-only -q
# After H-09, H-10, worker and intelligence integration; restricted *_test DB:
QA02_QUEUE_EXCLUSIVE=1 python -m pytest tests/integration/qa02_notifications_v2.py -v -rs --tb=short
```

## Assumptions and outstanding verification

- API routes are from BE-02-G; list `items`, unread `count` and preference `preferences` list payload are provisional, as the master does not freeze these wire fields. Confirm response schema and event entity IDs with M3 (H-09). Read endpoints accept 200/204; foreign ID 403/404.
- Event tests assert real stored notification recipients and do not insert notification rows. API lifecycle tests seed fictional notification rows to isolate list/read/privacy behavior. These seeded tests do not prove notification generation. N8 uses existing analytics fixture for approved history; confirm normalized supplier FK and historical query when integrated. N2 simulates an exhausted stale lease rather than a real failed OCR attempt. N3 recipient expectation follows the policy including separation of duties, manager limit and document currency; N4 follows explicit Admin/Owner catalogue.
- Additional N9 events (new device, lockout, MFA disable), same user in multiple recipient roles, inactive recipients, pagination beyond page 1, preference reads and re-enable, full transaction rollback via injected write failure, notification payload secret checks beyond the tested body fields, and full cross-tenant event emission remain to verify. Denied approval is a negative control, not proof of same-transaction atomicity.
- Browser bell polling, hidden-tab pause, deep links, toasts, dark mode and accessibility remain E2E-10/15 and QA-02-G. No CI discovery changes in this tranche; explicit filenames follow the earlier draft pattern and must be wired into CI before release. Retest on actual merged backend, not mocked storage.
