# QA-02-C — Integration tests, tranche 1 (Auth v2)

Status: authored, collected, **runtime NOT RUN**. This is not an IM2 pass or a complete QA-02-C delivery.

## Scope and source

Master assignment §14.2 QA-02-C and §6.1, §6.5, §11.2 BE-02-A/B/C/E. Reviewed repository snapshot `dev` `07950cb`, unmerged `feature/seif-BE-02-B` `f76ec4e`, and `feature/db-02-core-schema` `4c436c4`. No feature branch was merged by QA. The final master contract takes precedence over development-only MFA routes.

| Executable test (in `tests/integration/qa02_auth_v2.py`) | Requirement (partial coverage) |
|---|---|
| `test_owner_registration_and_persistence` | F-09.1, F-13.1 |
| `test_password_policy_rejects_short_or_common` (2 cases) | F-13.1 |
| `test_access_token_and_persisted_session` | F-13.2, F-13.3, F-13.4 |
| `test_refresh_cookie_attributes`, `test_refresh_rotation_and_csrf` | F-13.3 |
| `test_logout_revokes_still_valid_access_token`, `test_logout_all_revokes_two_sessions` | F-13.5 |
| `test_mfa_two_step_login_and_challenge_single_use` | F-12.1, F-12.4 |
| `test_mfa_recovery_code_is_single_use` | F-12.2 |
| `test_mfa_disable_returns_to_password_login` | F-12.1 |
| `test_totp_reference_vector` | Independent oracle self-check only; not feature evidence |

## How to run

Run from repo root after H-05/H-07 and the persistent auth implementation are integrated. Use a fresh, disposable migrated `*_test` database, with the restricted application login (a member of NOLOGIN group `docflow_app` with inherited privileges, not a superuser, table owner or BYPASSRLS role). The existing fixture sets PostgreSQL auth, real AI and disables external LLM calls. Configure any required MFA encryption key using the backend's final environment contract. Local test-company policy must allow initial Owner login before MFA enrollment. Never point these tests at staging or production.

```bash
# Git Bash: substitute credentials for your actual disposable test database.
export DOCFLOW_TEST_DATABASE_URL='postgresql://<app-login>:<test-password>@127.0.0.1:5432/docflow_qa_v2_test'
python -m pytest tests/integration/qa02_auth_v2.py -q -rs --junitxml=test-results/qa02-auth-v2.xml
```

No normal QA-01 CI discovery change: the module is intentionally named `qa02_auth_v2.py` and explicitly invoked while final features remain unmerged. At H-09, M6/M5 must include this module in CI with zero allowed skips and revise legacy expectations for ADMIN, JWT lifetime, and RLS. Do not claim release coverage based on the legacy CI suite.

Contract decisions to confirm at H-03/H-09: registration response retains `company`/`admin_user`; MFA enable 200 with recovery codes, MFA disable/logout/logout-all 204; short/common password rejection 422; refresh cookie defaults to the draft name `docflow_refresh` (override `QA02_REFRESH_COOKIE` if final contract names it differently); CSRF cookie is `csrf_token` as specified in §6.5. These are test expectations, not verified server behavior. The backend draft does not meet the final session/MFA contract. TOTP setup uses the previous accepted window to reduce replay conflicts; execution against the integrated backend is still needed.

## Static readiness audit

```bash
python tests/integration/qa02_contract_readiness.py docs/openapi.json
```

The script exits 1 for missing representative final routes. It does not test runtime behavior, schemas, authentication, or permissions. On `feature/seif-BE-02-B` `f76ec4e` exported OpenAPI: 4 of 34 representative routes present; 30 absent. Worker readiness is not inferred from OpenAPI. The draft `/auth/mfa/verify-login` uses `challenge_token` rather than final `/auth/login/mfa` with `mfa_token`. The draft session and MFA stores are process-local and reject persistent PostgreSQL use; no final session/MFA pass is possible on that snapshot.

## Actual verification in authoring environment

- pytest collection: 12 cases collected.
- Independent TOTP oracle: 1 passed.
- Full explicit invocation: 1 passed (oracle), 11 skipped (no configured migrated PostgreSQL test DB). **0 runtime cases passed**.
- Static audit executed against the actual exported draft; missing routes observed, not simulated.

## Remaining QA-02-C work

Auth: forced password change, recovery-code storage and encryption checks, additional session lifecycle tests and lockout (including QA-02-D). Management, approval, worker recovery, Arabic/mixed OCR and evidence, duplicates/anomalies/matching, analytics, bilingual copilot, N1–N10 notifications and audit all still need executable integration cases and real test data. H-09/H-10/H-11/H-14 and worker/AI handoffs are required. Record defects in GitHub only after team triage; no issues have been created by this patch.
