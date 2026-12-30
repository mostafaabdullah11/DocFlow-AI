# DocFlow AI platform workspace

The platform workspace uses a separate platform identity. Use the existing local environment file for your stack. In these examples the file is `.env` and the Compose project uses its existing default name. Keep the same `--env-file` and `-p` arguments for every command if your stack uses a custom environment file or project name.

## Rebuild and start locally

```powershell
docker compose --env-file .env config --quiet
docker compose --env-file .env up -d --build --wait
docker compose --env-file .env ps
```

Compose applies PostgreSQL migrations before starting the backend. The default UI is at [http://localhost:8080/login](http://localhost:8080/login). Use the configured `FRONTEND_PORT` if it differs. The authenticated platform entry point is `/platform`.

For the restored local stack in this workspace, use its existing project name and environment file:

```powershell
docker compose --env-file .env.recovery.local -p docflow-recovered-check up -d --build --wait
```

That stack serves [http://127.0.0.1:18081/login](http://127.0.0.1:18081/login).

## Bootstrap the Super Admin

From a trusted local console connected to the intended PostgreSQL instance, run:

```powershell
docker compose --env-file .env exec -it backend python -m app.cli.bootstrap_super_admin
```

For the restored local stack:

```powershell
docker compose --env-file .env.recovery.local -p docflow-recovered-check exec -it backend python -m app.cli.bootstrap_super_admin
```

Enter your full name and confirm the email address in the interactive prompts. Enter a strong, unique password when prompted. The password prompts suppress input. The initial owner command accepts exactly one Super Admin.

At `/login`, sign in with that email and password. Open your authenticator app, scan the account setup QR code, and enter the current six-digit code. You can use the displayed manual key when the authenticator cannot use a camera. The workspace opens after successful verification. Save the recovery codes securely before continuing.

If you catch an email typo before the first verified sign-in, correct it from the same trusted console:

```powershell
docker compose --env-file .env exec -it backend python -m app.cli.bootstrap_super_admin --correct-email
```

## Create Platform Staff

Open **Platform Staff** → **Create Platform Staff** as the Super Admin. Enter the staff member's name and email, choose the exact permissions they need, and set a unique temporary password. Share that password through a secure channel. On their first sign-in, the staff member replaces it and completes MFA before accessing the platform.

Use **Edit permissions** to change access or correct an email typo before their first verified sign-in. To end access, suspend the staff account. Session revocation and temporary password reset are available from the staff directory.

## Mail connectors

For Google or Microsoft OAuth, configure the provider-specific `DOCFLOW_GMAIL_*` or `DOCFLOW_MICROSOFT365_*` variables listed in `.env.example`. Register the exact browser callback URL ending in `/email` with the provider. The current development exception accepts `http://localhost:8080/email`. Other environments require HTTPS. Configure a stable Fernet key using `DOCFLOW_CONNECTOR_ENCRYPTION_KEY`, and keep it and the provider client secrets in your environment's secret store.

Open **Email Inbox**, add the mailbox, and authorize the exact account address at the provider. A disconnected mailbox can be reauthorized. Deleting the connection removes its stored inbox content and credentials while preserving documents already imported into the workspace.

If you enable staged email verification for public company registration, configure `AUTH_EMAIL_OTP_KEY` and the `AUTH_SMTP_*` values. Publish your organization's approved terms and privacy policy as the current documents in PostgreSQL before enabling registration. The registration form retrieves their versions from the API, and company activation requires both email verification and MFA.

## Migrations and API

- `148_super_admin_platform.sql` adds platform identities, sessions, MFA challenges and recovery codes, staff grants, billing, settings, suspension controls, and the platform audit log.
- `149_email_connection_lifecycle.sql` adds mailbox soft deletion and case-insensitive connection uniqueness.
- `150_serialize_account_email_changes.sql` serializes normalized address claims across tenant and platform accounts.
- The platform API under `/platform` exposes `overview`, `companies`, `users`, `finance`, `analytics`, `audit-logs`, `profile`, `permissions/catalog`, `settings`, and `staff`.
- `GET /auth/registration-options` exposes public registration availability and current policy versions when email verification is required. The existing auth endpoints handle sign-in, temporary passwords, email verification, and MFA.
- The mailbox lifecycle uses `/email/connections` with per-connection OAuth start, callback, disconnect, and deletion. See [the production OpenAPI specification](openapi.production.json) for request and response details.

Billing records are managed in the workspace. Collecting payments and automatically deleting old audit entries require separate operations.

## Local change inventory

This inventory includes the retained Antigravity handoff and the follow-up changes on the `Abdelsalam` branch.

### Created

- `backend/app/api/platform_admin.py`
- `backend/app/cli/__init__.py`
- `backend/app/cli/bootstrap_super_admin.py`
- `backend/app/services/platform_auth.py`
- `database/migrations/148_super_admin_platform.sql`
- `database/migrations/149_email_connection_lifecycle.sql`
- `database/migrations/150_serialize_account_email_changes.sql`
- `docs/platform-workspace.md`
- `frontend/src/pages/platform/PlatformAccounts.tsx`
- `frontend/src/pages/platform/PlatformDirectory.tsx`
- `frontend/src/pages/platform/PlatformReports.tsx`
- `frontend/src/pages/platform/PlatformUI.tsx`
- `frontend/src/pages/platform/PlatformWorkspace.test.tsx`
- `frontend/src/pages/platform/PlatformWorkspace.tsx`
- `frontend/src/services/platformService.ts`
- `frontend/src/types/platform.ts`
- `tests/integration/test_platform_workspace.py`

### Modified

- `.env.example`
- `backend/app/api/accounts.py`
- `backend/app/api/auth.py`
- `backend/app/api/email_connections.py`
- `backend/app/api/financial_operations.py`
- `backend/app/api/release_connections.py`
- `backend/app/core/permissions.py`
- `backend/app/core/security.py`
- `backend/app/db/models.py`
- `backend/app/db/session.py`
- `backend/app/integrations/mail_oauth.py`
- `backend/app/main.py`
- `backend/app/repositories/email_connections_repository.py`
- `backend/app/repositories/postgres_auth_repository.py`
- `backend/app/schemas/auth.py`
- `backend/app/services/auth_service.py`
- `backend/app/services/persistent_auth.py`
- `backend/app/services/workflow_integration.py`
- `backend/tests/test_backend_offline_coverage.py`
- `compose.prod.yaml`
- `compose.yaml`
- `database/scripts/verify_rebuild.py`
- `docs/openapi.json`
- `docs/openapi.production.json`
- `frontend/src/App.tsx`
- `frontend/src/components/auth/ProtectedRoute.tsx`
- `frontend/src/components/workspace/LiveNotificationBell.tsx`
- `frontend/src/context/AuthContext.tsx`
- `frontend/src/context/ThemeContext.tsx`
- `frontend/src/i18n/ar.json`
- `frontend/src/mocks/authMocks.ts`
- `frontend/src/pages/DocumentReviewPage.test.tsx`
- `frontend/src/pages/DocumentReviewPage.tsx`
- `frontend/src/pages/EmailInboxPage.test.tsx`
- `frontend/src/pages/EmailInboxPage.tsx`
- `frontend/src/pages/LoginPage.tsx`
- `frontend/src/pages/RegisterPage.tsx`
- `frontend/src/pages/RoleDashboardPage.tsx`
- `frontend/src/pages/UsersPage.tsx`
- `frontend/src/services/authService.ts`
- `frontend/src/services/emailService.ts`
- `frontend/src/types/auth.ts`
- `frontend/src/types/email.ts`
- `tests/e2e/fixtures/helpers.ts`
- `tests/e2e/playwright.config.ts`
- `tests/e2e/test_invoice_workflow.spec.ts`
- `tests/integration/test_approval_v2.py`
- `tests/security/rbac_matrix.json`
- `tests/security/test_rbac_matrix.py`

### Deleted

None.
