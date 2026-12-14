
# DocFlow AI — Backend Final Acceptance Report

## 1. Project Information

- Project: DocFlow AI
- Component: Backend
- Release: UGRF Integrated Final Release
- Report date: December 14, 2026
- Requirements: Backend_Requirements_AR.pdf V1.0
- Scope: Backend implementation, security and acceptance testing
- Release status: Pending integrated acceptance

## 2. Verified Test Results

| Check | Actual Result |
|---|---|
| Backend tests passed | 1395 |
| Failed tests | 0 |
| Skipped PostgreSQL tests | 25 |
| Warnings | 1 |
| Latest security boundary tests | 29/29 passed |
| Admin dashboard tests | 8/8 passed |
| XML security tests | 8/8 passed |
| Security batch tests | 57/57 passed |
| Authentication and permission tests | 171/171 passed |
| Compilation | Passed |
| Ruff linting | Passed |
| Known dependency vulnerabilities | 0 in last audit |
| Dependency conflicts | 0 in last audit |
| Bandit high severity findings | 0 |
| Bandit medium severity findings | 44 |
| Bandit low severity findings | 8 |
| Ruff security findings | 41 |
| API paths | 154 in last route verification |
| Line coverage | 69.44% |
| Required coverage | 85% |
| Coverage gate | Not passed |

The individual test groups are included in the full suite totals
where applicable and must not be added to the overall test count.

Results are based on recorded local execution.
Scanner findings are not automatically confirmed vulnerabilities.

## 3. Acceptance Status Definitions

- LOCAL: Relevant local automated evidence exists.
  Integrated acceptance is still pending.
- PENDING: Additional verification is required.
- BLOCKED: An external service or integration environment is required.
- PASS: The complete acceptance condition has been demonstrated.
- FAIL: The acceptance condition was tested and was not satisfied.

No acceptance case is marked as fully passed solely because
a related unit test succeeded.

## 4. Mandatory Acceptance Checklist

Source: Backend_Requirements_AR.pdf, Section 18, pages 13-14.

### 4.1 Authentication and Session Management

| ID | Acceptance Requirement | Current Evidence | Final Status |
|---|---|---|---|
| AC-01 | Access token remains valid for seven days | Session lifetime unit tests | LOCAL |
| AC-02 | Expiry starts from successful login | Fixed expiry unit tests | LOCAL |
| AC-03 | Activity does not extend expiry | Fixed expiry and refresh tests | LOCAL |
| AC-04 | Reload does not log the user out | Browser integration required | BLOCKED |
| AC-05 | Session survives closing and reopening browser | Browser integration required | BLOCKED |
| AC-06 | Expired seven-day token is rejected | JWT expiry tests | LOCAL |
| AC-07 | Token is rejected after logout | Session and revocation tests | LOCAL |
| AC-08 | Token is rejected after account deactivation | Account acceptance tests | LOCAL |

### 4.2 Registration and Email Verification

| ID | Acceptance Requirement | Current Evidence | Final Status |
|---|---|---|---|
| AC-09 | Real email verification code delivery | Mock SMTP tests only | BLOCKED |
| AC-10 | Incorrect verification code is rejected | Digest and challenge tests | LOCAL |
| AC-11 | Expired verification code is rejected | Challenge validity tests | LOCAL |
| AC-12 | Email verification code cannot be reused | Consumed challenge tests | LOCAL |
| AC-13 | MFA setup is blocked before email verification | Verification gate tests | LOCAL |
| AC-14 | Company remains inactive until verification completes | Registration activation tests | LOCAL |
| AC-15 | Company activates automatically after successful verification | Registration activation tests | LOCAL |
| AC-16 | Direct API requests cannot bypass registration stages | Pending registration tests | LOCAL |

### 4.3 Multi-Factor Authentication

| ID | Acceptance Requirement | Current Evidence | Final Status |
|---|---|---|---|
| AC-17 | Valid and unique QR code for each user | MFA implementation; end-to-end QR verification required | PENDING |
| AC-18 | Google Authenticator enrollment succeeds | Real authenticator required | BLOCKED |
| AC-19 | Invalid MFA codes are rejected | TOTP verification tests | LOCAL |
| AC-20 | MFA codes are bound to the correct account secret | MFA verification tests | LOCAL |
| AC-21 | Previously accepted MFA code cannot be reused | TOTP replay tests | LOCAL |
| AC-22 | Login from a new device requires MFA | Trusted-device eligibility tests | LOCAL |
| AC-23 | Trusted device avoids unnecessary MFA prompts | Trusted-device matching tests | LOCAL |
| AC-24 | Sensitive operations require MFA | Step-up authentication tests | LOCAL |
| AC-25 | Another user's MFA secret cannot be accessed | Real database and cross-account tests required | PENDING |
| AC-26 | Recovery codes work correctly | Factor verification and recovery tests | LOCAL |
| AC-27 | Recovery codes cannot be used twice | Real transactional consumption verification required | PENDING |

### 4.4 Devices, Sessions and Account Settings

| ID | Acceptance Requirement | Current Evidence | Final Status |
|---|---|---|---|
| AC-28 | Active sessions are displayed correctly | Real session records required | BLOCKED |
| AC-29 | User can remotely log out another device | Real multiple-session test required | BLOCKED |
| AC-30 | User can revoke all other sessions | Session revocation tests; live verification required | LOCAL |
| AC-31 | Revoked session token becomes invalid | Session validation tests | LOCAL |
| AC-32 | Trust can be revoked for a selected device | Trusted-device revocation tests | LOCAL |
| AC-33 | Other users' sessions and devices cannot be controlled | Scoped database verification required | PENDING |
| AC-34 | Account settings are persisted correctly | Account, profile and settings tests | LOCAL |

### 4.5 Notifications and Legal Policies

| ID | Acceptance Requirement | Current Evidence | Final Status |
|---|---|---|---|
| AC-35 | Mark one notification as read | Notification API tests | LOCAL |
| AC-36 | Mark all notifications as read | Real notification integration test skipped | BLOCKED |
| AC-37 | Notification read state survives reload | PostgreSQL and browser test required | BLOCKED |
| AC-38 | Unread notification count updates correctly | Notification count tests | LOCAL |
| AC-39 | Terms and privacy acceptance is recorded | Legal acceptance API tests | LOCAL |
| AC-40 | Policy version and acceptance date are persisted | Legal and registration tests | LOCAL |

### 4.6 Integration and Security

| ID | Acceptance Requirement | Current Evidence | Final Status |
|---|---|---|---|
| AC-41 | All database migrations execute successfully | Schema readiness tests; actual migration run pending | BLOCKED |
| AC-42 | Existing data is preserved after migrations | Dedicated database upgrade test required | BLOCKED |
| AC-43 | Unauthorized access is denied | Authentication, permissions and admin tests | LOCAL |
| AC-44 | Company and user data remain isolated | Local tenant tests; PostgreSQL RLS test required | LOCAL |
| AC-45 | Frontend integration works correctly | Integrated browser test required | BLOCKED |
| AC-46 | Existing functionality passes regression testing | 1395 passed, 25 skipped | LOCAL |

## 5. Requirements Traceability

| Requirement | Implementation Area | Status |
|---|---|---|
| BE-01 | Seven-day PostgreSQL session/token lifetime | Local evidence |
| BE-02 | Persistent sessions and refresh handling | Integration pending |
| BE-03 | Email verification and OTP delivery | SMTP verification pending |
| BE-04 | Pending company registration and activation | Local evidence |
| BE-05 | Account-specific MFA protection | Integration pending |
| BE-06 | Authenticator enrollment and QR support | Enrollment verification pending |
| BE-07 | MFA policy and sensitive operations | Local evidence |
| BE-08 | Trusted devices | Local evidence |
| BE-09 | Session management and revocation | Integration pending |
| BE-10 | Recovery codes | Integration pending |
| BE-11 | Profile and account settings | Local evidence |
| BE-12 | Notifications | PostgreSQL verification pending |
| BE-13 | Versioned legal consent | Publication and persistence verification pending |
| BE-14 | Database migration support | Migration execution pending |
| BE-15 | Security hardening | Remaining findings review pending |
| BE-16 | Final testing and integration | Pending |

## 6. Additional Admin Dashboard

Endpoint:

    GET /admin/dashboard

Supported roles:

- OWNER
- ADMIN

Denied roles:

- MANAGER
- EMPLOYEE

The endpoint returns company details, the authenticated role,
permissions and a paginated employee list.

Access is restricted to the authenticated company.

The existing frontend administration route is:

    /admin/users

This feature does not introduce a platform-wide SUPER_ADMIN role
or grant cross-company access.

The backend dashboard tests passed locally.
Actual frontend navigation remains an integration requirement.

## 7. Security Work Completed

- Dependency vulnerability remediation.
- XML parser hardening using defusedxml.
- SQL parameter-binding regression tests.
- Production configuration validation.
- Mandatory production email verification configuration.
- Separate email OTP and JWT secrets.
- Safe connector cleanup logging.
- Provider response size validation tests.
- OAuth HTTPS callback validation tests.
- Read-only ETA connector restrictions.
- Existing authentication and permission regression testing.

## 8. Outstanding Release Gates

- [ ] Review and resolve or justify remaining Bandit findings.
- [ ] Review and resolve or justify remaining Ruff security findings.
- [ ] Reach at least 85% backend line coverage.
- [ ] Execute all skipped PostgreSQL integration tests.
- [ ] Verify migrations and preservation of existing records.
- [ ] Verify real SMTP email delivery.
- [ ] Verify Google Authenticator enrollment and recovery.
- [ ] Complete frontend integration and browser verification.
- [ ] Verify every mandatory acceptance case.
- [ ] Complete deployment and security integration evidence.
- [ ] Attach the actual final test reports to the release.

## 9. Final Evidence Record

For each acceptance test, record:

    Test ID:
    Environment:
    Test account:
    Execution date:
    Expected result:
    Actual result:
    Result: PASS / FAIL / BLOCKED
    Evidence reference:
    Reviewer:

Never record real passwords, tokens, OTP codes,
MFA secrets or recovery codes in test evidence.

## 10. Release Approval

Local backend regression: Passed.

Production acceptance: Pending.

Coverage requirement: Not satisfied.

Full release approval must not be granted until the remaining
mandatory acceptance and integration requirements are verified.
