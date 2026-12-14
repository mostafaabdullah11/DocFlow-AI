
# DocFlow AI — Final Backend Handoff

## 1. Overview

The backend provides secure authentication, company management,
employee management, document processing, financial workflows,
notifications, external connectors and tenant isolation.

This handoff documents the current implementation and the
remaining integration requirements.

## 2. Technology Stack

- Python
- FastAPI
- PostgreSQL
- SQLAlchemy
- Pydantic
- Argon2 password hashing
- JWT authentication
- TOTP multi-factor authentication
- Fernet encryption
- Pytest
- Ruff
- Bandit
- DefusedXML

## 3. Local Development

From the backend directory:

    python -m venv .venv
    .venv\Scripts\activate
    python -m pip install -r requirements.txt
    python -m uvicorn app.main:app --reload

Use development configuration for local offline testing.

Development authentication and mocked services must not be
treated as production verification.

## 4. API Documentation

Swagger UI:

    /docs

OpenAPI schema:

    /openapi.json

Repository OpenAPI contract:

    docs/openapi.json

Use the generated OpenAPI schema as the authoritative source
for request bodies, response schemas and validation errors.

## 5. Authentication Flow

### 5.1 Registration

Retrieve the published legal documents:

    GET /auth/legal/documents

Register the company:

    POST /auth/register-company

Request fields:

- company_name
- admin_full_name
- email
- password
- consent

The consent object contains:

- terms_version
- privacy_version
- accepted

With mandatory email verification enabled, registration returns
a pending verification state.

The account must not receive a normal authenticated session
before the required verification steps are completed.

### 5.2 Login

    POST /auth/login

Request:

    {
      "email": "user@example.com",
      "password": "USER_PASSWORD"
    }

The frontend must inspect the response to determine whether
email verification, MFA enrollment, MFA verification or a
successful authenticated session is returned.

Do not assume every successful HTTP response contains
an access token.

### 5.3 Email Verification

    POST /auth/email/verify

Request fields:

- challenge_token
- code

Email codes must be valid, unexpired and unused.

Email verification alone does not complete authentication
when MFA enrollment or verification is required.

### 5.4 Multi-Factor Authentication

    POST /auth/login/mfa

Request fields:

- challenge_token
- code
- trust_device

During enrollment, the login challenge may provide:

- enrollment_required
- secret
- otpauth_uri

The frontend can render the authenticator QR code locally
from the otpauth_uri where applicable.

Never send MFA enrollment information to an external
QR-generation service.

The separate MFA setup response supports qr_svg:

    POST /auth/mfa/setup

Enrollment and Google Authenticator compatibility must
be verified in the integrated environment.

## 6. Persistent Sessions

The PostgreSQL session implementation uses a fixed seven-day
expiration measured from successful authentication.

Refresh must preserve the original absolute expiry.

Relevant endpoints:

| Method | Endpoint |
|---|---|
| GET | /auth/me |
| GET | /auth/session |
| POST | /auth/refresh |
| POST | /auth/logout |
| POST | /auth/logout-all |
| GET | /auth/sessions |
| DELETE | /auth/sessions/{session_id} |
| POST | /auth/sessions/revoke-others |

Cookie-based refresh and logout must include the appropriate
CSRF header and browser credentials.

The frontend must restore authentication before redirecting
the user to the login page after reload.

A temporary network error must not automatically be treated
as a confirmed session revocation.

## 7. Trusted Devices and MFA Recovery

| Method | Endpoint |
|---|---|
| GET | /auth/devices |
| DELETE | /auth/devices/{device_id} |
| GET | /auth/mfa/status |
| POST | /auth/mfa/reset/setup |
| POST | /auth/mfa/reset |
| POST | /auth/mfa/recovery-codes |
| POST | /auth/mfa/recovery/regenerate |

Trusted devices require secure cookies, PostgreSQL,
verified email and the appropriate feature configuration.

Trust does not replace password authentication.

Recovery codes must be stored securely by the user.

Recovery codes must not be written to application logs.

The existence of a legacy MFA-disable endpoint does not mean
that permanent MFA disabling is permitted under the mandatory
production MFA policy.

## 8. Account Settings

| Method | Endpoint |
|---|---|
| GET | /me/profile |
| PATCH | /me/profile |
| GET | /users/me/avatar |
| POST | /users/me/avatar |
| DELETE | /users/me/avatar |
| POST | /users/me/email/change |
| POST | /users/me/email/confirm |
| POST | /auth/password |
| GET | /me/notification-preferences |
| PUT | /me/notification-preferences |

Password and email changes require the appropriate security
verification.

Sensitive account changes must preserve session revocation
and trusted-device invalidation rules.

## 9. Admin Dashboard

    GET /admin/dashboard

Example request:

    Authorization: Bearer ACCESS_TOKEN

Supported administrative roles:

- OWNER
- ADMIN

Response fields:

- scope
- page_path
- company
- role
- permissions
- users

The current scope is COMPANY.

The frontend management route is:

    /admin/users

Existing permissions must be respected by the frontend.

The backend must remain the authorization authority.

No platform-wide super-admin permission is introduced.

## 10. Notifications

| Method | Endpoint |
|---|---|
| GET | /notifications |
| GET | /notifications/unread-count |
| POST | /notifications/{notification_id}/read |
| POST | /notifications/read-all |

Notifications must remain scoped to the authenticated user
and company.

Read state must be persisted in PostgreSQL.

## 11. Legal Policies

| Method | Endpoint |
|---|---|
| GET | /legal/terms |
| GET | /legal/privacy-policy |
| GET | /legal/consent-status |
| POST | /legal/accept |

Policy acceptance fields:

- terms_version
- privacy_version
- accepted

Approved legal content must be published before production
registration is enabled.

Never fabricate legal consent for existing users.

## 12. Production Configuration

Required configuration includes:

    APP_ENV=production
    DEBUG=false
    AUTH_STORAGE=postgres
    DATABASE_URL=
    JWT_SECRET=
    MFA_ENCRYPTION_KEY=
    COOKIE_SECURE=true
    ALLOWED_ORIGINS=
    AUTH_EMAIL_VERIFICATION_REQUIRED=true
    AUTH_EMAIL_OTP_KEY=
    AUTH_SMTP_HOST=
    AUTH_SMTP_PORT=465
    AUTH_SMTP_FROM=
    AUTH_SMTP_USERNAME=
    AUTH_SMTP_PASSWORD=

These are configuration placeholders, not working credentials.

The deployment owner must populate all required values
through a secure deployment secret mechanism.

The email OTP key must be separate from the JWT secret.

Trusted devices must only be enabled after the appropriate
integration tests:

    AUTH_TRUSTED_DEVICES_ENABLED=true

The production application intentionally rejects incomplete
security configuration.

Do not commit credentials or production environment files.

## 13. Database Integration

The backend security extensions depend on the following
database migrations:

| Migration | Purpose |
|---|---|
| 141 | Email verification |
| 142 | Registration and legal consent |
| 143 | Trusted devices |
| 144 | User avatars |
| 145 | Email change challenges |

The database engineer and deployment owner must verify
migration application and preservation of existing data.

Use a dedicated test database for integration testing.

Never use the production database as a test target.

## 14. HTTP Error Handling

The frontend must handle:

- 400: Invalid operation or request.
- 401: Invalid or expired authentication.
- 403: Insufficient permission or security verification.
- 404: Resource not found.
- 409: Conflicting resource state.
- 422: Request validation failure.
- 429: Rate limit exceeded.
- 503: Required service unavailable.

The documented application error format uses an error object
with code, message and optional details.

Exact status codes depend on the endpoint and failure case.

## 15. Testing

Run from the backend directory:

    python -m pytest tests -q -rs --tb=short

Coverage:

    python -m pytest tests --cov=app --cov-report=term-missing
    python -m coverage report --fail-under=85

Linting:

    python -m ruff check app tests

Security linting:

    python -m ruff check app --select S

Dependency consistency:

    python -m pip check

Additional security scanning must include Bandit and pip-audit.

## 16. Integration Responsibilities

### Backend

- Maintain API contracts.
- Enforce authentication and permissions.
- Maintain session and account security.
- Resolve confirmed security defects.
- Provide regression and acceptance evidence.

### Frontend

- Complete the registration and verification flow.
- Restore authentication after reload.
- Render MFA enrollment information securely.
- Connect account settings and notifications.
- Verify admin page navigation.
- Handle API errors and challenge responses.

### Database

- Verify migrations.
- Verify data preservation.
- Validate RLS and tenant isolation.
- Provide a dedicated integration database.

### DevOps

- Configure HTTPS.
- Provide production secrets.
- Configure real SMTP.
- Configure authorized external provider credentials.
- Verify deployment and readiness.
- Maintain backup and recovery evidence.

### QA

- Execute all mandatory acceptance cases.
- Verify cross-tenant and unauthorized access rejection.
- Run browser integration tests.
- Verify security and regression results.

## 17. Known Release Limitations

- Current backend line coverage: 69.44%.
- Required backend coverage: 85%.
- 25 PostgreSQL tests remain skipped in the local environment.
- Real SMTP and Google Authenticator verification remain pending.
- Remaining static security findings require review.
- Frontend integration has not been fully accepted.
- The platform-wide super-admin role is outside the current
  company-scoped administration implementation.

## 18. Release Status

Backend local regression is successful.

Final production and integrated acceptance remain pending.

See:

    backend/FINAL_ACCEPTANCE_REPORT.md

for the mandatory acceptance matrix and release gates.
