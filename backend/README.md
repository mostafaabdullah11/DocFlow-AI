
## Final Backend Release Documentation

- [Final Acceptance Report](FINAL_ACCEPTANCE_REPORT.md)
- [Final Backend Handoff](FINAL_BACKEND_HANDOFF.md)
- [Security Release Checklist](SECURITY_RELEASE_CHECKLIST.md)
- [OpenAPI Contract](../docs/openapi.json)

The final handoff documents the current production configuration
requirements and supersedes earlier staged configuration guidance.

Local backend regression has passed.
Integrated acceptance and production approval remain pending.




# Final release runtime notes

## Staged step-up and recovery



When AUTH_EMAIL_VERIFICATION_REQUIRED=true, password changes require
mfa_code from the authenticator as well as the current password.

POST /auth/mfa/reset/setup returns a five-minute encrypted setup token
bound to the authenticated session and current factor.

The old factor remains active until POST /auth/mfa/reset confirms
password, current_code (TOTP or unused recovery code),
new_code and reset_token.

Reset revokes prior sessions, challenges and trusted devices and returns
replacement recovery codes. Store them securely; they are returned once.

Recovery sign-in revokes older sessions in the staged flow.

Loss of both authenticator and recovery codes requires a separate approved
identity-proofing process; email alone must not reset MFA.

Do not enable the staged flags before PostgreSQL and security integration tests.

## Staged trusted devices

Migration 143 stores hashes of browser credentials.

Keep AUTH_TRUSTED_DEVICES_ENABLED=false until step-up authentication,
frontend and PostgreSQL security tests are complete.

Requires AUTH_EMAIL_VERIFICATION_REQUIRED=true and secure cookies over HTTPS.

After password and successful TOTP, POST /auth/login/mfa accepts
trust_device=true.

Trust expires after 30 days without extension.

A changed client IP or User-Agent requires MFA.

Recovery codes cannot enroll trusted devices.

GET /auth/devices lists devices.

DELETE /auth/devices/{id} revokes trust, not sessions.

Existing session revocation endpoints remain available.

Account security changes invalidate trust in the database.

## Staged company registration

Apply migrations 141 and 142 on an isolated test database before testing.

Keep AUTH_EMAIL_VERIFICATION_REQUIRED=false until the frontend and security
integration tests are ready.

Publish approved terms and privacy text into legal_documents as separate
versioned rows; exactly one current row per kind.

Never reuse a version for changed content.
No policy text is seeded automatically.

GET /auth/legal/documents returns the current policies when the feature is on.

POST /auth/register-company then requires consent with terms_version,
privacy_version and accepted=true.

The company and owner remain pending.

Log in with the registered password to receive an email challenge; finish
email verification and MFA through the existing challenge routes.

Successful MFA activates the company and owner in the token transaction.

Legacy accounts are not backfilled as consented.

Consent renewals, incomplete registration cleanup and trusted devices are
separate work items.

## Staged email verification

Migration 141 adds verification state and single-use email challenges.

The feature is disabled by default to preserve existing login clients.

When enabled with PostgreSQL and SMTP over implicit TLS, `/auth/login`
issues a password-bound email challenge for unverified users.

Repeat login with valid credentials after 60 seconds to replace the code.

Submit `challenge_token` and `code` to `POST /auth/email/verify`, then
complete the existing MFA challenge through `POST /auth/login/mfa`.

No access JWT is issued by the email endpoint.

Existing sessions are revoked on verification.

Do not enable this feature in production before PostgreSQL, SMTP,
frontend and legacy-account recovery tests, and before the remaining security requirements are implemented.

Existing users are not auto-verified.


The backend supports persistent authentication,
tenant isolation and durable processing workers.

Automatic worker discovery requires approval
of the database interface documented in:

    docs/backend/worker-discovery-handoff.sql

Start a worker with automatic discovery after
the required database configuration:

    python -m app.worker

Explicit company selection remains supported:

    python -m app.worker --company COMPANY_UUID

Generate the live OpenAPI contract:

    python export_openapi.py --mode postgres

Testing and deployment verification remain pending.

---

# DocFlow AI — Backend

> FastAPI Backend | Integrated MVP (PostgreSQL + AI/OCR) | Status verified 2026-12-04

DocFlow AI is an AI-powered document processing platform designed to manage invoices and purchase orders.

The Backend provides authentication, company and employee management, document upload and storage, AI/OCR processing, financial validation, duplicate detection, invoice–PO matching, review and approval, CSV/Excel export and dashboard statistics through REST APIs.

Detailed documentation:

- Architecture: [`docs/backend/architecture.md`](../docs/backend/architecture.md)
- Business rules: [`docs/backend/business-rules.md`](../docs/backend/business-rules.md)
- Security: [`docs/backend/security.md`](../docs/backend/security.md)
- API contract: [`docs/api.md`](../docs/api.md)
- UML diagrams: [`docs/diagrams/`](../docs/diagrams/README.md)

> Sections 6–12 below keep the original Sprint 1 authentication guide; they remain accurate for the authentication endpoints.

---

## 1. Project Information

**Project:** DocFlow AI

**Component:** Backend

**Framework:** FastAPI

**Language:** Python

**Recommended Python Version:** 3.12

**Storage:** PostgreSQL (`AUTH_STORAGE=postgres`); in-memory repositories remain for unit tests

**AI processing:** `AI_PROCESSING_MODE=real` (offline rules/OCR; external LLM disabled by default)

**Production deployed:** No — hosting is not configured (see `docs/deployment.md`)

### Main Responsibilities

The Backend is responsible for:

- Company registration.
- Administrator account creation.
- User authentication.
- JWT access tokens.
- Employee account creation.
- Role-based authorization.
- Company-level data isolation.
- Input validation.
- Standardized API errors.
- Database session management.
- Future document-processing APIs.
- Integration with PostgreSQL.
- Integration with the AI/OCR module.

---

## 2. Technology Stack

| Technology | Purpose |
|---|---|
| Python | Programming language |
| FastAPI | REST API framework |
| Pydantic | Data validation |
| Pydantic Settings | Configuration management |
| PyJWT | Authentication tokens |
| pwdlib / Argon2 | Secure password hashing |
| SQLAlchemy | Database session management |
| psycopg | PostgreSQL driver |
| Uvicorn | ASGI server |
| Pytest | Automated testing |
| HTTPX | API testing |

---

## 3. Project Architecture

The Backend follows a layered architecture.

```text
Frontend
    |
    v
FastAPI Routes
    |
    v
Pydantic Schemas
    |
    v
Business Services
    |
    v
Repository Interface
    |
    +--------------------------+
    |                          |
    v                          v
Memory repositories      PostgreSQL repositories
(unit tests / demo)      (AUTH_STORAGE=postgres)
```

### API Layer

Location:

`app/api/`

Responsibilities:

- Receive HTTP requests.
- Resolve dependencies.
- Validate incoming request data.
- Call the service layer.
- Return API responses.

### Service Layer

Location:

`app/services/`

Responsibilities:

- Implement business logic.
- Authenticate users.
- Check permissions.
- Enforce company isolation.
- Coordinate repository operations.

### Repository Layer

Location:

`app/repositories/`

Responsibilities:

- Store and retrieve data.
- Provide a consistent data-access interface.
- Allow switching between fake and real database storage.

### Core Layer

Location:

`app/core/`

Responsibilities:

- Configuration.
- Security.
- JWT authentication.
- Dependency injection.
- Error handling.
- Pagination.

### Database Layer

Location:

`app/db/`

Responsibilities:

- Database engine creation.
- Database session creation.
- Transaction rollback.
- Connection cleanup.

---

## 4. Backend Folder Structure

```text
backend/
│
├── app/
│   │
│   ├── __init__.py
│   ├── main.py
│   │
│   ├── api/
│   │   ├── auth.py
│   │   └── users.py
│   │
│   ├── core/
│   │   ├── config.py
│   │   ├── dependencies.py
│   │   ├── exceptions.py
│   │   └── security.py
│   │
│   ├── db/
│   │   └── session.py
│   │
│   ├── repositories/
│   │   └── auth_repository.py
│   │
│   ├── schemas/
│   │   └── auth.py
│   │
│   ├── services/
│   │   └── auth_service.py
│   │
│   ├── integrations/
│   │
│   └── models/
│
├── tests/
│   ├── test_health.py
│   ├── test_auth_schemas.py
│   ├── test_auth_repository.py
│   ├── test_auth_service.py
│   ├── test_auth_api.py
│   ├── test_security.py
│   ├── test_config.py
│   ├── test_exceptions.py
│   ├── test_dependencies.py
│   └── test_db_session.py
│
├── requirements.txt
└── README.md
```

---

> The tree above is the Sprint 1 layout. The current code also contains
> `api/workspace.py`, `api/workflow.py`, the document/workflow schemas, the
> PostgreSQL workspace/workflow repositories, the AI adapters and the
> processing, file, validation, duplicate, matching and export services — see
> `docs/backend/architecture.md`.

## 5. Implemented API Endpoints

Authentication and user endpoints:

| Method | Endpoint | Authentication |
|---|---|---|
| GET | `/` | Public |
| GET | `/health` | Public |
| POST | `/auth/register-company` | Public |
| POST | `/auth/login` | Public |
| GET | `/auth/me` | Required |
| POST | `/users` | ADMIN |
| GET | `/users` | ADMIN |

Document, workflow, export and dashboard endpoints (`/documents…`,
`/issues…`, `/duplicate-flags…`, `/matches`, `/exports`, `/dashboard`,
`/ready`) are listed in section 14 of the API contract.

The complete API contract is located at:

`../docs/api.md`

---

## 6. Company Registration

### Endpoint

```http
POST /auth/register-company
```

### Request

```json
{
  "company_name": "ABC Trading",
  "admin_full_name": "Ahmed Ali",
  "email": "admin@example.com",
  "password": "ExamplePassword123!"
}
```

### Expected Success

HTTP Status:

`201 Created`

The Backend:

1. Validates company information.
2. Checks whether the email already exists.
3. Hashes the administrator password.
4. Creates the company.
5. Creates the first ADMIN user.
6. Returns company and administrator information.

Passwords and password hashes must never appear in API responses.

---

## 7. Login

### Endpoint

```http
POST /auth/login
```

### Request

```json
{
  "email": "admin@example.com",
  "password": "ExamplePassword123!"
}
```

### Expected Success

HTTP Status:

`200 OK`

The response includes:

- `access_token`
- `token_type`
- `user`

### Authentication Header

Protected endpoints require:

```http
Authorization: Bearer <ACCESS_TOKEN>
```

---

## 8. Current User

### Endpoint

```http
GET /auth/me
```

### Authentication

Required.

The Backend validates:

- JWT signature.
- Token expiration.
- Token issuer.
- Token audience.
- User existence.
- User activity status.
- Company ownership.
- Current user role.

A valid request returns the authenticated user's public information.

---

## 9. Employee Management

### Create Employee

```http
POST /users
```

Required role:

`ADMIN`

Request:

```json
{
  "full_name": "Sara Employee",
  "email": "sara@example.com",
  "password": "EmployeePass123!"
}
```

The Backend automatically assigns:

- The `EMPLOYEE` role.
- The authenticated administrator's company ID.

The client cannot choose another company or assign the ADMIN role.

### List Company Users

```http
GET /users?page=1&page_size=20
```

Required role:

`ADMIN`

The response includes:

- `items`
- `total`
- `page`
- `page_size`

Only users belonging to the authenticated company may be returned.

---

## 10. Standard Error Responses

All API errors follow this structure:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable error message."
  }
}
```

### HTTP Status Codes

| Status | Description |
|---|---|
| 400 | Bad Request |
| 401 | Unauthorized |
| 403 | Forbidden |
| 404 | Not Found |
| 409 | Conflict |
| 413 | File Too Large |
| 415 | Unsupported File Type |
| 422 | Validation Error |
| 429 | Too Many Requests |
| 500 | Internal Server Error |
| 503 | Service Unavailable |

The Frontend should use status codes and error codes to display appropriate messages.

---

## 11. Environment Configuration

Application settings are managed in:

`app/core/config.py`

The example environment file is located at the project root:

`.env.example`

A local `.env` file must be created at the same location.

### Example

```dotenv
APP_ENV=development

DEBUG=false

JWT_SECRET=REPLACE_WITH_SECURE_RANDOM_SECRET

JWT_ALGORITHM=HS256

JWT_EXPIRATION_HOURS=8

ALLOWED_ORIGINS=http://localhost:5173

AI_PROCESSING_MODE=fake

LOG_LEVEL=INFO
```

### JWT Secret

A real JWT secret must:

- Be randomly generated.
- Contain at least 32 bytes.
- Not use the example placeholder.
- Never be committed to GitHub.

### Database Configuration

The database connection string uses:

```dotenv
DATABASE_URL=postgresql+psycopg://USER:PASSWORD@localhost:5432/docflow
```

The current Sprint 1 authentication implementation uses an in-memory repository and does not require PostgreSQL to start.

---

## 12. Local Development Setup

The following commands are for the later execution phase.

### Step 1 — Open the Project

Open `DocFlow-AI-main` in VS Code.

### Step 2 — Create the Environment File

Open a PowerShell terminal in the project root.

```powershell
Copy-Item .env.example .env
```

Edit `.env` and configure the local values.

### Step 3 — Open the Backend Directory

```powershell
cd backend
```

### Step 4 — Create a Python Virtual Environment

```powershell
py -3.12 -m venv .venv
```

### Step 5 — Install Dependencies

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

### Step 6 — Start the Backend

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

### Step 7 — Open Swagger

Open:

http://127.0.0.1:8000/docs

### Additional URLs

| Page | URL |
|---|---|
| API Root | http://127.0.0.1:8000 |
| Health Check | http://127.0.0.1:8000/health |
| Swagger UI | http://127.0.0.1:8000/docs |
| ReDoc | http://127.0.0.1:8000/redoc |
| OpenAPI JSON | http://127.0.0.1:8000/openapi.json |

---

## 13. Automated Testing

Backend tests are stored in:

`backend/tests/`

### Run All Tests

From inside the backend directory:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

### Run Authentication API Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_auth_api.py -v
```

### Run Security Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_security.py -v
```

### Run Database Session Tests

```powershell
.\.venv\Scripts\python.exe -m pytest tests/test_db_session.py -v
```

### Generate Coverage

```powershell
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing
```

### Current Testing Status

Executed on 2026-12-04 (Windows 11, Python 3.13, PostgreSQL test database):

- `python -m pytest -q` with `DOCFLOW_TEST_DATABASE_URL` set: **381 passed**.
- `ruff check .` (configuration in `backend/ruff.toml`): **All checks passed**.
- Independent QA integration and security suites (`tests/integration`, `tests/security`): **69 passed**.

Without `DOCFLOW_TEST_DATABASE_URL` the PostgreSQL tests are skipped and the
unit tests still run. No test calls Gemini or any external service.

---

## 14. Frontend Integration

The Backend communicates with the Frontend using REST APIs.

### API Base URL

```text
http://localhost:8000
```

For a Vite frontend, the local frontend environment can include:

`frontend/.env.local`

```dotenv
VITE_API_BASE_URL=http://localhost:8000
```

### Integration Sequence

Integrate API features in the following order:

1. Company registration.
2. Login.
3. Current user profile.
4. Employee creation.
5. Employee listing.
6. Document APIs when implemented.

### Frontend Requirements

The Frontend should:

- Send requests using the documented JSON structures.
- Include JWT tokens on protected requests.
- Handle loading states.
- Handle authorization errors.
- Handle validation errors.
- Display user-friendly error messages.
- Avoid exposing passwords or sensitive credentials.

### API-First Development

The Frontend can begin using mock responses before the real Backend endpoints are connected.

When an endpoint becomes available:

1. Verify the API contract.
2. Replace the matching mock response.
3. Test successful requests.
4. Test error responses.
5. Confirm role-based access.
6. Report any mismatches.

---

## 15. Current Limitations

- Background processing uses FastAPI `BackgroundTasks`; it is not a durable
  queue. A document left in `PROCESSING` by a restart can be reprocessed after
  20 minutes.
- No login rate limiting and no token revocation (tokens expire after 8 hours).
- `app/api/documents.py` is an earlier router that is not mounted; the live
  document API is `workspace.py` + `workflow.py`.
- Production deployment, HTTPS and backups on a hosting provider are not
  configured yet (DevOps task, blocked on provider selection).

---

## 16. Team Integration

### Database Team → Backend

Required deliverables:

- Database schema.
- SQL migrations.
- Companies and users tables.
- Foreign keys.
- Unique constraints.
- Seed data.
- Database setup instructions.

### AI Team → Backend

Required deliverables:

- Extraction function.
- Input specification.
- Output JSON schema.
- Failure handling.
- Example input and output.
- Dependencies and tests.

### Backend → Frontend

Required deliverables:

- API contract.
- Endpoint documentation.
- Request examples.
- Response examples.
- Authentication requirements.
- Error structures.
- Running instructions.

### Backend → QA

Required deliverables:

- Test code.
- Test execution results.
- API documentation.
- Known limitations.
- Reproducible issue reports.

---

## 17. Git Workflow

Follow the agreed repository workflow.

### Branches

- `main` — Stable releases.
- `development` — Integration branch.
- `feature/*` — Individual feature branches.

### Pull Requests

Each completed feature should:

1. Be committed to its feature branch.
2. Include necessary documentation.
3. Include relevant tests.
4. Pass its automated tests.
5. Be submitted through a pull request.
6. Be reviewed before merging into `development`.

---

## 18. Sprint 1 Checklist

### Written Components

- [x] FastAPI application structure.
- [x] Configuration management.
- [x] Exception handling.
- [x] Shared dependencies.
- [x] JWT security.
- [x] Password hashing.
- [x] Authentication schemas.
- [x] Authentication service.
- [x] Fake authentication repository.
- [x] Authentication API.
- [x] User management API.
- [x] Database session infrastructure.
- [x] Requirements file.
- [x] API contract draft.
- [x] Initial backend test files.
- [x] Backend README.

### Pending Verification

- [ ] Install dependencies.
- [ ] Execute automated tests.
- [ ] Fix failing tests.
- [ ] Verify endpoints using Swagger.
- [ ] Confirm API responses match documentation.
- [ ] Confirm Frontend integration.
- [ ] Open and review the integration pull request.
- [ ] Obtain receiving-team confirmation.

---

## 19. Current Project Status

**Sprint:** 1

**Backend Foundation:** Written

**Authentication:** Implemented using fake storage

**Database Infrastructure:** Written

**PostgreSQL Integration:** Pending

**AI/OCR Integration:** Pending

**Frontend Integration:** Pending

**Automated Test Execution:** Pending

**Production Ready:** No

---

DocFlow AI — Backend Development