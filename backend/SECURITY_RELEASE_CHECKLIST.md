
# Backend security release checklist

## Local verification

- [ ] Run the complete backend test suite and record passed, failed and skipped counts.
- [ ] Run Ruff lint and security rules, Bandit, and pip-audit in an isolated environment.
- [ ] Review outstanding scanner findings against their actual inputs; do not suppress unresolved findings.
- [ ] Verify at least 85% backend line coverage without excluding application modules.

## Production configuration (deployment owner)

Production startup requires PostgreSQL, HTTPS origins, secure cookies, JWT and MFA keys, email verification and configured SMTP/OTP settings.

The email OTP key must be distinct from the JWT secret.

Configure values through deployment secrets, never commit them.

The legacy development configuration remains available; its shorter session settings are not the seven-day PostgreSQL session policy.

Before deploying this change, verify that the production container receives AUTH_EMAIL_VERIFICATION_REQUIRED=true, AUTH_EMAIL_OTP_KEY, AUTH_SMTP_HOST, AUTH_SMTP_PORT, AUTH_SMTP_FROM, AUTH_SMTP_USERNAME and AUTH_SMTP_PASSWORD.

Verify the credentials with real SMTP delivery.

Set AUTH_TRUSTED_DEVICES_ENABLED=true only after trusted-device tests and frontend integration pass.

Do not start the new production backend without these prerequisites.

Do not mark legacy accounts verified without proof of ownership.

Publish approved terms and privacy policies and coordinate the account enrollment transition.

## Required integrated evidence

- [ ] Apply and verify all migrations on a dedicated PostgreSQL test database, preserving existing data.
- [ ] Run all PostgreSQL tests using the application's restricted database role; verify RLS and cross-tenant isolation.
- [ ] Verify actual SMTP delivery, MFA enrollment and Google Authenticator, recovery, device trust, session expiry and revocation.
- [ ] Verify frontend login, reload, consent, settings, notifications and the existing company administration page.
- [ ] Verify all 46 acceptance cases from Backend_Requirements_AR.pdf, with recorded evidence.
- [ ] Verify provider integration, financial concurrency, read-only provider behavior, and deployment-level security checks.

The /admin/dashboard endpoint is limited to the authenticated company and existing OWNER/ADMIN permissions.

It does not implement a platform-wide super-admin or a new frontend page.

No database or frontend files are changed by this batch.

Local mock tests are not proof of PostgreSQL or production security.

Release sign-off remains pending until all applicable checks have passing evidence.
