# DocFlow AI — REST API Contract

## Project Information

**Project:** DocFlow AI
**API Version:** 0.1.0
**Backend:** Python + FastAPI
**Frontend:** React + TypeScript
**Database:** PostgreSQL 16
**Document Status:** Draft — Pending Team Review

**Primary Owner:** Backend Team
**Consumers:** Frontend Team and QA Team

---

# 1. API Overview

DocFlow AI provides REST APIs for an
AI-powered document processing system.

The platform supports:

- Company registration.
- User authentication.
- Employee management.
- Document uploading.
- AI/OCR document processing.
- Financial validation.
- Duplicate invoice detection.
- Purchase order matching.
- Human review.
- Document approval.
- Data export.
- Dashboard statistics.

This document defines the contract
between the Backend and Frontend teams.

The Frontend must use these contracts
when implementing API clients and mocks.

---

# 2. Base URL

## Local Development

```text
http://localhost:8000
```

## Alternative Local Address

```text
http://127.0.0.1:8000
```

## API Documentation

```text
GET /docs
GET /redoc
GET /openapi.json
```

## API Versioning

Current version:

```text
0.1.0
```

There is currently no `/api/v1` URL prefix.

Adding a URL prefix requires agreement
between the Backend and Frontend teams.

---

# 3. General API Rules

## 3.1 Data Format

JSON is used for standard API requests
and responses.

Request header:

```http
Content-Type: application/json
```

File uploads will use:

```http
Content-Type: multipart/form-data
```

## 3.2 Field Naming

All JSON fields use snake_case.

Examples:

```text
company_id
full_name
access_token
is_active
created_at
page_size
```

## 3.3 Identifiers

Database entity identifiers use UUIDs.

Example:

```text
550e8400-e29b-41d4-a716-446655440001
```

## 3.4 Date and Time

Datetime values use ISO 8601
with timezone information.

Example:

```text
2026-10-27T10:00:00Z
```

## 3.5 Optional Fields

Optional fields may contain null.

Example:

```json
{
  "created_at": null
}
```

## 3.6 Password Security

Passwords must never appear in API responses.

Password hashes must never be sent
to the Frontend.

---

# 4. Authentication

DocFlow AI uses JWT Bearer Authentication.

Protected endpoints require:

```http
Authorization: Bearer <access_token>
```

## 4.1 JWT Configuration

| Property | Value |
|---|---|
| Token Type | Bearer |
| Algorithm | HS256 |
| Default Expiration | 8 hours |
| Issuer | docflow-ai |
| Audience | docflow-ai-api |

JWT claims include:

- sub
- company_id
- role
- jti
- token_type
- iss
- aud
- iat
- nbf
- exp

The Backend must verify the token signature,
expiration, issuer, audience, and required claims.

For protected operations, the Backend must
also verify the user's current database record.

---

# 5. User Roles

The system supports two user roles.

| Role | Description |
|---|---|
| ADMIN | Company administrator |
| EMPLOYEE | Regular company employee |

## ADMIN Permissions

An ADMIN can:

- Access their company account.
- Create employees.
- List company users.
- Access authorized company documents.

## EMPLOYEE Permissions

An EMPLOYEE can:

- Access their own account.
- Use document features permitted by
  the applicable business rules.

Employees cannot:

- Create company users.
- Access administrator-only APIs.
- Access another company's data.

The Backend is responsible for enforcing
permissions independently of the Frontend.

---

# 6. Standard Error Response — Contract v2

All API errors use the same JSON envelope:

```json
{
  "error": {
    "code": "ERROR_CODE",
    "message": "Human-readable error message.",
    "details": null
  }
}
```

## Error Fields

| Field | Type | Description |
|---|---|---|
| `error.code` | string | Stable, machine-readable error identifier |
| `error.message` | string | Human-readable message safe for clients |
| `error.details` | object or null | Optional structured, safe details; the field is always present in error responses |

When no additional information is available, `details` is `null`.
Frontend clients should branch on `error.code`, not on the human-readable message.

## HTTP Error Codes

| Status | Meaning | Error Codes |
|---|---|---|
| 400 | Bad Request | `BAD_REQUEST` |
| 401 | Unauthorized | `AUTHENTICATION_FAILED`, `UNAUTHORIZED` |
| 403 | Forbidden | `PERMISSION_DENIED`, `FORBIDDEN` |
| 404 | Not Found | `RESOURCE_NOT_FOUND`, `NOT_FOUND` |
| 405 | Method Not Allowed | `METHOD_NOT_ALLOWED` |
| 409 | Conflict | `RESOURCE_CONFLICT`, `CONFLICT`, `DATABASE_CONFLICT` |
| 413 | File Too Large | `FILE_TOO_LARGE` |
| 415 | Unsupported Media Type | `INVALID_FILE_TYPE`, `UNSUPPORTED_FILE_TYPE` |
| 422 | Validation Error | `VALIDATION_ERROR`, `INVALID_DOCUMENT_TYPE`, `TOO_MANY_PAGES` |
| 429 | Too Many Requests | `TOO_MANY_REQUESTS` |
| 500 | Internal Server Error | `INTERNAL_SERVER_ERROR`, `DATABASE_ERROR`, `DOCUMENT_PROCESSING_FAILED` |
| 503 | Service Unavailable | `SERVICE_UNAVAILABLE`, `DATABASE_UNAVAILABLE`, `DATABASE_SCHEMA_ERROR`, `AI_SERVICE_ERROR` |

The exact error code depends on the exception raised.

## Example: Invalid Credentials

HTTP 401

```json
{
  "error": {
    "code": "AUTHENTICATION_FAILED",
    "message": "Invalid email or password.",
    "details": null
  }
}
```

## Example: Permission Denied

HTTP 403

```json
{
  "error": {
    "code": "PERMISSION_DENIED",
    "message": "Administrator privileges are required.",
    "details": null
  }
}
```

## Example: Duplicate Email

HTTP 409

```json
{
  "error": {
    "code": "RESOURCE_CONFLICT",
    "message": "Email address is already registered.",
    "details": null
  }
}
```

## Example: Invalid Input

HTTP 422

```json
{
  "error": {
    "code": "VALIDATION_ERROR",
    "message": "The request contains invalid or missing data.",
    "details": {
      "issues": [
        {
          "field": "body.quantity",
          "type": "int_parsing"
        }
      ]
    }
  }
}
```

For request validation errors, `details.issues` is an array of entries with:

- `field`: dot-separated location of the invalid body, query, path, or other parameter.
- `type`: machine-readable Pydantic validation error type.

Client-supplied invalid values and raw exception context are not included in these details.

## OpenAPI Error Contract

The shared response schema is `APIError`, containing an `APIErrorDetail` object.
OpenAPI documents standard `422` validation errors and default error responses where applicable.

```text
GET /openapi.json
GET /docs
GET /redoc
```

## Security Rule

Public API errors must never expose passwords, tokens, secret configuration,
private document contents, raw invalid input values, internal stack traces,
database queries, or connection credentials.
Unexpected server failures return generic client-facing messages; diagnostics
belong in protected server logs.

---

# 7. Health Check API

## GET /health

### Description

Check whether the Backend application
is running.

### Authentication

Not required.

### Request

```http
GET /health
```

### Success Response

HTTP 200

```json
{
  "status": "ok"
}
```

### Important

This endpoint reports application liveness.

It does not guarantee that PostgreSQL
or the AI service is available.

---

# 8. Company Registration API

## POST /auth/register-company

### Description

Register a new company and create
its first administrator account.

### Authentication

Not required.

### Request Headers

```http
Content-Type: application/json
```

### Request Body

```json
{
  "company_name": "ABC Trading",
  "admin_full_name": "Ahmed Ali",
  "email": "admin@abc.com",
  "password": "ExamplePassword123!"
}
```

### Request Fields

| Field | Type | Required |
|---|---|---|
| company_name | string | Yes |
| admin_full_name | string | Yes |
| email | email string | Yes |
| password | string | Yes |

### Validation Rules

- Company name: 2–150 characters.
- Admin full name: 2–150 characters.
- Email must be valid.
- Password: 8–128 characters.
- Email matching is case-insensitive.
- Email must be unique.

### Success Response

HTTP 201 Created

```json
{
  "company": {
    "id": "550e8400-e29b-41d4-a716-446655440001",
    "name": "ABC Trading",
    "created_at": "2026-10-27T10:00:00Z"
  },
  "admin_user": {
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "company_id": "550e8400-e29b-41d4-a716-446655440001",
    "full_name": "Ahmed Ali",
    "email": "admin@abc.com",
    "role": "ADMIN",
    "is_active": true,
    "created_at": "2026-10-27T10:00:00Z"
  }
}
```

### Error Responses

| Status | Description |
|---|---|
| 409 | Email already registered |
| 422 | Invalid registration data |
| 500 | Internal server error |

### Backend Requirements

The Backend must:

1. Validate input.
2. Check email uniqueness.
3. Hash the password.
4. Create the company.
5. Create the first Admin.
6. Return company and Admin information.

The real database implementation must
create the company and Admin in one
atomic transaction.

### Frontend Requirements

The registration page must provide:

- Company name.
- Admin full name.
- Email.
- Password.
- Confirm password.
- Validation messages.
- Loading state.
- Success state.
- Error state.

Confirm password is validated by the
Frontend and is not included in this API request.

---

# 9. Login API

## POST /auth/login

### Description

Authenticate a company user and return
a signed JWT access token.

### Authentication

Not required.

### Request Body

```json
{
  "email": "admin@abc.com",
  "password": "ExamplePassword123!"
}
```

### Request Fields

| Field | Type | Required |
|---|---|---|
| email | email string | Yes |
| password | string | Yes |

### Success Response

HTTP 200 OK

```json
{
  "access_token": "example.jwt.token",
  "token_type": "bearer",
  "user": {
    "id": "550e8400-e29b-41d4-a716-446655440002",
    "company_id": "550e8400-e29b-41d4-a716-446655440001",
    "full_name": "Ahmed Ali",
    "email": "admin@abc.com",
    "role": "ADMIN",
    "is_active": true,
    "created_at": "2026-10-27T10:00:00Z"
  }
}
```

The example token is a placeholder,
not a real signed JWT.

### Error Responses

| Status | Description |
|---|---|
| 401 | Invalid credentials or inactive account |
| 422 | Invalid request data |
| 500 | Internal server error |

### Backend Requirements

The Backend must:

1. Find the user by email.
2. Verify the password hash.
3. Verify account activation.
4. Create a JWT.
5. Return the token and user profile.

### Frontend Requirements

The Login page must:

- Validate required fields.
- Display loading state.
- Prevent duplicate submissions.
- Display authentication errors.
- Handle successful login.
- Update authentication state.
- Redirect to the appropriate page.

---

# 10. Current User API

## GET /auth/me

### Description

Return the currently authenticated
user's public profile.

### Authentication

Required.

### Request Headers

```http
Authorization: Bearer <access_token>
```

### Success Response

HTTP 200 OK

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440002",
  "company_id": "550e8400-e29b-41d4-a716-446655440001",
  "full_name": "Ahmed Ali",
  "email": "admin@abc.com",
  "role": "ADMIN",
  "is_active": true,
  "created_at": "2026-10-27T10:00:00Z"
}
```

### Error Responses

| Status | Description |
|---|---|
| 401 | Missing, invalid or expired token |
| 500 | Internal server error |

### Security Requirements

The Backend must validate:

- JWT signature.
- Token expiration.
- User existence.
- Account activation.
- Company membership.
- Current user role.

---

# 11. Create Employee API

## POST /users

### Description

Create a new employee inside
the authenticated Admin's company.

### Authentication

Required.

### Authorization

ADMIN only.

### Request Headers

```http
Authorization: Bearer <access_token>
Content-Type: application/json
```

### Request Body

```json
{
  "full_name": "Sara Hassan",
  "email": "sara@abc.com",
  "password": "ExamplePassword123!"
}
```

### Request Fields

| Field | Type | Required |
|---|---|---|
| full_name | string | Yes |
| email | email string | Yes |
| password | string | Yes |

### Important

The request must not contain:

- company_id
- role
- is_active

The Backend assigns:

```text
company_id = authenticated user's company
role = EMPLOYEE
is_active = true
```

### Success Response

HTTP 201 Created

```json
{
  "id": "550e8400-e29b-41d4-a716-446655440003",
  "company_id": "550e8400-e29b-41d4-a716-446655440001",
  "full_name": "Sara Hassan",
  "email": "sara@abc.com",
  "role": "EMPLOYEE",
  "is_active": true,
  "created_at": "2026-10-27T10:30:00Z"
}
```

### Error Responses

| Status | Description |
|---|---|
| 401 | Authentication required |
| 403 | Admin permission required |
| 409 | Email already registered |
| 422 | Invalid employee data |
| 500 | Internal server error |

### Security Requirements

The Backend must:

1. Authenticate the requesting user.
2. Verify ADMIN role.
3. Determine the company from trusted user data.
4. Validate employee information.
5. Hash the password.
6. Create the employee.
7. Return a safe UserResponse.

The Frontend must never determine
the employee's company ownership.

---

# 12. List Company Users API

## GET /users

### Description

Return a paginated list of users
belonging to the authenticated
administrator's company.

### Authentication

Required.

### Authorization

ADMIN only.

### Query Parameters

| Parameter | Type | Default | Validation |
|---|---|---|---|
| page | integer | 1 | >= 1 |
| page_size | integer | 20 | 1–100 |

### Example Request

```http
GET /users?page=1&page_size=20
Authorization: Bearer <access_token>
```

### Success Response

HTTP 200 OK

```json
{
  "items": [
    {
      "id": "550e8400-e29b-41d4-a716-446655440002",
      "company_id": "550e8400-e29b-41d4-a716-446655440001",
      "full_name": "Ahmed Ali",
      "email": "admin@abc.com",
      "role": "ADMIN",
      "is_active": true,
      "created_at": "2026-10-27T10:00:00Z"
    },
    {
      "id": "550e8400-e29b-41d4-a716-446655440003",
      "company_id": "550e8400-e29b-41d4-a716-446655440001",
      "full_name": "Sara Hassan",
      "email": "sara@abc.com",
      "role": "EMPLOYEE",
      "is_active": true,
      "created_at": "2026-10-27T10:30:00Z"
    }
  ],
  "total": 2,
  "page": 1,
  "page_size": 20
}
```

### Response Fields

| Field | Type | Description |
|---|---|---|
| items | array | User records |
| total | integer | Total matching users |
| page | integer | Current page |
| page_size | integer | Records per page |

### Error Responses

| Status | Description |
|---|---|
| 401 | Authentication required |
| 403 | Admin permission required |
| 422 | Invalid pagination |
| 500 | Internal server error |

### Security Requirements

Only users belonging to the authenticated
administrator's company may be returned.

---

# 13. Frontend Integration Agreement

The Frontend must use a centralized
API communication layer.

Recommended file:

```text
frontend/src/services/apiClient.ts
```

The Frontend must not place API requests
directly inside every UI component.

## API Base URL

Development:

```text
http://localhost:8000
```

Configured through:

```text
VITE_API_BASE_URL
```

## Authentication Header

Protected requests must include:

```http
Authorization: Bearer <access_token>
```

## Error Handling

The Frontend must handle:

- 401: Authentication required.
- 403: Insufficient permissions.
- 404: Resource not found.
- 409: Conflicting operation.
- 413: File too large.
- 415: Unsupported file format.
- 422: Invalid input.
- 500: Server error.
- 503: Service unavailable.

## UI States

All relevant pages must support:

- Loading.
- Success.
- Error.
- Empty state where applicable.

---

# 14. Document, Workflow, Export and Dashboard APIs

Implemented in `backend/app/api/workspace.py` and `backend/app/api/workflow.py`
(mounted through `workspace.router`). All endpoints below require
`Authorization: Bearer <token>` and operate **only on the caller's company**.
A document ID belonging to another company returns **404**.
Interactive schemas: `GET /docs` (Swagger) and `GET /openapi.json`.

## 14.1 Endpoint summary

| Method | Endpoint | Role | Success | Purpose |
|---|---|---|---|---|
| POST | /documents | any | 201 `WorkspaceDocument` | Upload (multipart: `document_type`=`INVOICE`\|`PO`, `file`) and start background extraction |
| GET | /documents | any | 200 `WorkspaceList` | List with `page` (≥1), `page_size` (1–100, default 5), `search`, `document_type`, `status`, `date_from`, `date_to`, `bucket` (`processed`\|`review`\|`duplicates`\|`warnings`) |
| GET | /documents/{id} | any | 200 `WorkspaceDocument` | Metadata + extraction (fields, items, confidences, warnings) |
| GET | /documents/{id}/file | any | 200 original bytes | Download original (`no-store`, `nosniff`) |
| GET | /documents/{id}/preview/{page} | any | 200 PNG | Rendered page preview |
| GET | /documents/{id}/status | any | 200 `{status, updated_at, …}` | Processing status for polling (fields as returned by `PostgresWorkflow.status`) |
| GET | /documents/{id}/ocr-text | any | 200 | Read-only extracted/OCR text |
| POST | /documents/{id}/process | any | 202 | Start processing of an `UPLOADED` document |
| POST | /documents/{id}/reprocess | any | 202 | Re-run extraction (allowed after completion or a stalled attempt > 20 min) |
| PUT | /documents/{id}/data | any | 200 `WorkspaceDocument` | Save verified data: `{revision, data, note}` |
| POST | /documents/{id}/review | any | 200 `WorkspaceDocument` | Mark reviewed: `{revision}` |
| POST | /documents/{id}/approve | **ADMIN** | 200 `WorkspaceDocument` | Approve: `{revision}` |
| GET | /documents/{id}/checks | any | 200 `{issues, duplicates}` | Validation issues and duplicate flags |
| POST | /documents/{id}/checks/refresh | any | 200 `{issues, duplicates}` | Re-run validation and duplicate checks |
| GET | /documents/{id}/issues | any | 200 `ValidationIssue[]` | Validation issues only |
| POST | /issues/{issue_id}/acknowledge | any | 200 `ValidationIssue` | Acknowledge an ERROR: `{note}` (required) |
| GET | /documents/{id}/duplicate-flags | any | 200 `DuplicateFlag[]` | Duplicate flags only |
| POST | /duplicate-flags/{flag_id}/resolve | any | 200 `DuplicateFlag` | `{resolution: CONFIRMED\|DISMISSED, note}` (note required) |
| GET | /documents/{id}/po-candidates | any | 200 | POs from the same supplier |
| POST | /matches | any | 201 | Compare: `{revision, invoice_document_id, po_document_id}` |
| GET | /documents/{id}/matches | any | 200 | Stored comparisons (with `stale` flag) |
| DELETE | /documents/{id}/matches/{match_id} | any | 200 | Remove a stored comparison: body `{revision}` |
| POST | /exports | any | 200 file | `{format: csv\|xlsx, date_from?, date_to?, supplier?, document_type?}` — approved documents only |
| GET | /dashboard | any | 200 `DashboardCounts` | `uploaded, processed, awaiting_review, approved, potential_duplicates, with_warnings` |
| POST | /dev/fixtures | ADMIN | 200 | Development-only demo data; returns 404 unless `APP_ENV=development` **and** in-memory storage |

## 14.2 Editable data (`PUT /documents/{id}/data`)

```json
{
  "revision": "2026-10-20T10:15:00.123456+00:00",
  "note": "Verified against the paper original",
  "data": {
    "number": "INV-2026-001",
    "supplier_name": "ABC Supplies",
    "business_date": "2026-10-20",
    "currency": "EGP",
    "subtotal": "3000.00",
    "tax_amount": "420.00",
    "discount_amount": "0.00",
    "total_amount": "3420.00",
    "items": [
      {"description": "Laptop", "quantity": "2", "unit_price": "1500.00", "line_total": "3000.00"}
    ]
  }
}
```

Unknown fields are rejected (422). `currency` must be three letters. `note` is
1–500 characters. Subtotal/tax/discount apply to invoices only.

## 14.3 Document errors

| Status | When |
|---|---|
| 401 | Missing, expired or invalid token |
| 403 | Employee calls an ADMIN-only endpoint |
| 404 | Unknown document/issue/flag/match ID, or it belongs to another company |
| 409 `CONFLICT` | Stale `revision`; document is `APPROVED`/`DUPLICATE` (read-only); approval rule not met (see `docs/backend/business-rules.md` §5) |
| 413 | File larger than `MAX_UPLOAD_SIZE` (10 MB) |
| 415 | Extension/MIME not PDF, JPEG or PNG |
| 422 | Corrupt or spoofed content, empty file, encrypted PDF, more than `MAX_PDF_PAGES` (10) pages, invalid input, missing required note |

## Supported Document Types

```text
INVOICE
PO
```

## Supported File Formats

```text
PDF
JPG
JPEG
PNG
```

## File Limits

```text
Maximum file size: 10 MB
Maximum PDF pages: 10
```

---

# 15. Development and Mocking Policy

Sprint 1 uses API-first development.

The Frontend must not wait for
the real database or AI system.

## Backend

The Backend currently prepares:

- FastAPI architecture.
- Authentication schemas.
- Authentication services.
- Fake authentication repository.
- JWT security.
- REST API routes.

## Frontend

The Frontend prepares:

- React application.
- Routing.
- Shared components.
- API client.
- TypeScript models.
- Mock responses.
- Login UI.
- Registration UI.
- Document UI foundations.

## Integration Rule

The Frontend may use mock data,
but the mock response shape must match
the approved API contract.

Changing an agreed field name,
data type, or response structure
requires team review.

---

# 16. Current Implementation Status

Status verified on 2026-12-04 on the `dev` branch with a local PostgreSQL
test database (see `docs/testing/test-report.md`).

| Feature | Status | Evidence |
|---|---|---|
| Health and readiness (`/health`, `/ready`) | Implemented, tested | backend `test_health.py`, smoke test |
| Registration, login, current user | Implemented, tested | backend auth tests, `tests/integration/test_auth_integration.py` |
| Create / list users (ADMIN) | Implemented, tested | backend tests, QA integration |
| PostgreSQL integration | Implemented, tested | backend PostgreSQL tests (381 backend tests passed) |
| Document upload, list, search, file, preview | Implemented, tested | `test_document_processing.py`, `test_api_security.py` |
| AI/OCR processing (real mode, LLM disabled) | Implemented, tested | `test_document_processing.py`, smoke test OCR check |
| Validation, duplicates, matching | Implemented, tested | `test_business_workflow.py` |
| Review, approval, export, dashboard | Implemented, tested | `test_business_workflow.py`, Playwright E2E |
| Frontend integration | Implemented, tested | 5 Playwright E2E scenarios passed |
| Production deployment | **Not done — BLOCKED** | see `docs/deployment.md` |

Contract approval by the Backend, Frontend and QA owners (section 18) is a
team sign-off and is **not** implied by this table.

---

# 17. Handoff Requirements

Before the Backend team hands an API
package to the Frontend team:

1. The API contract must be reviewed.
2. Request and response fields must be agreed.
3. Error responses must be documented.
4. Authentication requirements must be documented.
5. Mock examples must be available.
6. The responsible developer must provide tests.
7. Known limitations must be recorded.
8. The receiving developer must confirm compatibility.

---

# 18. Review and Approval

## Backend Developer

- Confirm endpoint names.
- Confirm Pydantic schemas.
- Confirm security rules.
- Confirm error response structure.

## Frontend Developer

- Confirm TypeScript compatibility.
- Confirm required UI fields.
- Confirm mock response shapes.
- Confirm error-handling requirements.

## QA Engineer

- Review expected status codes.
- Review validation scenarios.
- Review authorization scenarios.
- Prepare independent API test cases.

## Contract Status

```text
DRAFT — PENDING APPROVAL
```

The contract becomes approved
after Backend, Frontend, and QA review.

---

# End of API Contract