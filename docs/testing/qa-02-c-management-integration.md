# QA-02-C — Integration tests, tranche 2 (Management v2)

Status: authored and collected; **runtime NOT RUN**. Not a complete QA-02-C delivery.

Source: master plan §6.1–6.5, §6.8, BE-02-C/E/G, QA-02-C. Reviewed the uploaded snapshot of `dev` and unmerged `feature/seif-BE-02-B` and `feature/db-02-core-schema`. The backend draft exposes GET/POST `/users` but not the new management routes; its legacy create request requires a password and does not accept a requested role. The database draft defines profile/security columns and notification storage. No feature branches were merged.

| Case (module `qa02_management_v2.py`) | Requirement (partial coverage) |
|---|---|
| `test_owner_creates_manager_and_searches_users` | F-10.1/2 |
| `test_forced_password_change` | F-10.2, F-11.2 |
| `test_admin_hierarchy` | F-09.3, F-10.1 |
| `test_unprivileged_roles_cannot_manage_users` (2 roles) | F-09.3, F-10.1 |
| `test_owner_cannot_change_own_role_or_deactivate` | F-10.3 |
| `test_deactivation_and_reactivation` | F-10.1, F-13.5 |
| `test_reset_password_revokes_session_and_forces_change` | F-10.1/2, F-13.5 |
| `test_role_or_limit_change_revokes_sessions_and_notifies` (2 changes) | F-10.5, F-13.5, F-19.1 |
| `test_profile_persists` | F-11.1 |
| `test_company_settings_persist` | F-10.5 |
| `test_ownership_transfer_requires_password_and_mfa` | F-09.1, F-10.4, F-13.5 |

## Run

Use the existing auth tranche's real PostgreSQL fixture, restricted app role, fictional isolated companies and migrated disposable `*_test` database. Never run against production/staging. The existing fixture disables external LLM calls. Local company settings must allow initial privileged login without mandatory MFA; the transfer case enrolls MFA explicitly.

```bash
python -m pytest tests/integration/qa02_management_v2.py --collect-only -q
python -m pytest tests/integration/qa02_management_v2.py -q -rs
```

After H-09, use `DOCFLOW_TEST_DATABASE_URL` and the final MFA environment contract, include this module explicitly in CI and require zero skips. Confirm rate-limit isolation for test clients (separate synthetic client IPs per case or appropriately spaced runs; do not disable security in production). No normal QA-01 discovery change is made in this draft.

## Contract assumptions requiring H-03/H-09 confirmation

- Creation returns HTTP 201, a `temporary_password` and either a top-level user representation or nested `user`; reset returns HTTP 200 and `temporary_password`. User representation includes `must_change_password`.
- GET/PATCH management endpoints use 200, the user list uses `items`, deactivate/reactivate/transfer/password mutations use 200 or 204. Password request keys are `current_password`, `new_password`; forced password change denies document access with 403; revoked access returns 401.
- Profile and company/settings GETs return direct objects; role/limit edits return the updated user. The transfer uses an active Admin as successor, as a positive case; the master plan does not specify the exact eligibility of other target roles.
- Transfer rejects wrong credentials and invalid MFA, and successful transfer revokes the old Owner's session because the role changes. MFA setup and restricted-login handling reuse tranche 1 helpers, which are also draft contracts.
- The master plan requires notifications and preferences, including N9 non-disableable. N10 on role/limit change is checked here; comprehensive preferences/N9 tests, all notification recipients, and cross-tenant coverage are still outstanding. Profile theme UI and full role matrix are later QA-02-D/G coverage.

## Evidence

13 cases collected successfully; 13 skipped because no migrated PostgreSQL test URL was configured in the authoring environment. Zero runtime passes. No claim that the final API already implements these contracts. Re-run after handoff and triage contract differences with M3, not by silently weakening assertions.
