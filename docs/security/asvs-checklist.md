# DocFlow AI — OWASP ASVS 4.0.3 Level 1 Checklist (QA-02-E)

Reviewed 2026-12-15 against the release configuration (`AUTH_STORAGE=postgres`).
Status: **Pass** = implemented and covered by an automated test that passed on
2026-12-15 · **Pass (review)** = implemented, verified by code review only ·
**Pending** = needs staging/production or a CI job · **N/A** = not applicable.
Only items relevant to DocFlow are listed.

## V2 Authentication

| ASVS | Requirement (short) | Status | Evidence |
|---|---|---|---|
| 2.1.1 | Passwords ≥ 12 characters | Pass | `backend/app/schemas/auth.py` `validate_password_value` (len < 12 rejected); `test_tc_auth_03` |
| 2.1.7 | Passwords checked against breached lists | **Gap** | Not implemented; recommended for M3 (offline top-N list, no external call) |
| 2.2.1 | Anti-automation (brute force) | Pass | IP throttle 20/min, account lockout 15 min after 5 failures; `test_tc_sec_14`, `test_mfa_challenge_is_burned_after_five_wrong_codes` |
| 2.2.3 | Notify on security events | Pass (review) | Audit entries for lockout, MFA and password change (`auth.lockout`, `auth.mfa_*`, `auth.password_changed`); user-facing notification not verified |
| 2.4.1 | Passwords stored with an approved adaptive hash | Pass (review) | `pwdlib` `PasswordHash.recommended()` (Argon2id) in `backend/app/core/security.py` |
| 2.5.x | Recovery: temporary passwords must be changed | Pass | `must_change_password` flow; `qa_support.Tenant.create_user`, `test_tc_auth_06` |
| 2.8.1 | Time-based OTP, replay refused | Pass | `valid_totp_step` with `mfa_last_step`; `test_consumed_challenge_and_replayed_totp_step_are_rejected` |

## V3 Session management

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 3.2.1 | New session token on authentication | Pass | `issue_session` on login and MFA completion |
| 3.3.1 | Logout invalidates the session | Pass | `test_logout_revokes_access_and_refresh` |
| 3.3.2 | Idle and absolute timeouts | Pass (review) | `SESSION_IDLE_MINUTES=30`, `SESSION_ABSOLUTE_HOURS=8`; access token 15 min (`test_tc_sec_03`) |
| 3.3.4 | User can terminate all sessions | Pass | `test_logout_all_revokes_every_session_of_the_user` |
| 3.4.1–3.4.3 | Cookies `Secure`, `HttpOnly`, `SameSite` | Pass (review) | `put_cookies`: refresh `HttpOnly`, both `SameSite=Strict`, `Secure` in production (`secure_cookies`) |
| 3.5.x | Refresh token rotation / reuse detection | Pass | `test_refresh_rotates_and_reuse_revokes_the_whole_family` |

## V4 Access control

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 4.1.1 | Access control enforced server-side | Pass | `tests/security/test_rbac_matrix.py` — every operation of the live OpenAPI × 4 roles |
| 4.1.3 | Least privilege | Pass | §6.2 matrix in `backend/app/core/permissions.py`; `test_matrix_respects_section_6_2_policy`, `test_rbac_behaviour.py` |
| 4.2.1 | IDOR protection | Pass | `test_isolation_v2.py`, `test_tc_iso_01..03`, RLS tests in `database/tests` |
| 4.2.2 | CSRF protection | Pass | `test_refresh_and_logout_require_matching_csrf_token` |
| 4.3.1 | Admin interfaces need MFA | Pass | `test_tc_sec_15`, `test_privileged_login_without_valid_totp_gets_no_token` |

## V5 Validation, sanitisation and encoding

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 5.1.3 | Input validated (positive validation) | Pass | Pydantic models with `extra="forbid"`; `test_tc_sec_11/12`, `test_copilot_question_bounds` |
| 5.2.x | Untrusted HTML not rendered | Pass | `test_markup_in_comments_is_returned_as_inert_json`; React escaping |
| 5.3.4 | Parameterised queries | Pass | `test_tc_sec_10`; SQLAlchemy `text()` with bound parameters |
| 5.3.x | CSV/formula injection | Pass | `test_every_formula_trigger_is_neutralised_in_exports`, `test_audit_export_neutralises_hostile_user_agent` |

## V7 Error handling and logging

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 7.1.1 | No credentials or session tokens in logs | Pass (review) | Structured JSON logs record event/outcome/duration only (`backend/app/core/observability.py`) |
| 7.2.x | Security events logged | Pass | Audit actions `auth.*`, `access.denied`; `test_denied_request_is_written_to_the_audit_log` |
| 7.3.x | Log integrity | Pass | Hash chain + append-only; `tests/integration/test_audit_and_jobs.py` |
| 7.4.1 | Generic error messages | Pass | `test_tc_sec_13` |

## V8 Data protection

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 8.1.1 | Sensitive responses not cached | Pass (review) | `Cache-Control: private, no-store` middleware |
| 8.3.x | Secrets encrypted at rest | Pass (review) | TOTP secrets and OAuth tokens encrypted with Fernet (`MFA_ENCRYPTION_KEY`) |

## V9 Communications

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 9.1.1 | TLS for all client connections | Pending | Caddy automatic HTTPS (`devops/caddy/Caddyfile.production`); verify on the public host |
| 9.1.x | HSTS | Pending | Header added on HTTPS requests; verify on staging |

## V12 Files and resources

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 12.1.1 | File size limits | Pass | 10 MiB (`MAX_UPLOAD_SIZE`), `test_tc_sec_07` |
| 12.1.x | Page / decompression limits | Pass | `MAX_PDF_PAGES=10`, `test_tc_sec_08` |
| 12.2.1 | File type by content | Pass | `test_tc_sec_06` (renamed executable rejected) |
| 12.5.x | Files served with safe headers | Pass (review) | `X-Content-Type-Options: nosniff` on file responses (`api/documents.py`) |

## V13 API

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 13.1.x | API contract published and enforced | Pass | `docs/openapi.production.json` + `tests/contract/test_openapi_production.py` |
| 13.2.1 | Methods restricted | Pass | RBAC matrix records every method; unknown methods return 405 |

## V14 Configuration

| ASVS | Requirement | Status | Evidence |
|---|---|---|---|
| 14.2.1 | Components up to date, no known vulnerabilities | Pending | `pip-audit` / `npm audit` assigned to CI (not run locally) |
| 14.3.x | No debug in production | Pass (review) | `debug=settings.DEBUG and not settings.is_production` (`backend/app/main.py`); production settings validator |
| 14.4.x | Security headers | Pass | `X-Frame-Options: DENY`, `nosniff`, `Referrer-Policy`, `Permissions-Policy` asserted in `test_markup_in_comments_…` |

## Summary

Pass: 26 · Pass (review): 9 · Pending (staging/CI): 3 · Gap: 1 (2.1.7 breached-password check).
