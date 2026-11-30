# DocFlow AI — PostgreSQL Integration

## Overview

This integration connects the DocFlow AI Backend
and Frontend to the PostgreSQL database designed
by the Database Engineering team.

The integration preserves the existing
Sprint 1 authentication and document demo code.

---

## Source and Ownership

### Database Engineer

Responsible for:

- PostgreSQL database schema
- Database migrations
- Database constraints and indexes
- Database validation tests
- Database documentation

The original migrations must be imported
from the reviewed database branch.

### Backend Developer

Responsible for:

- PostgreSQL authentication repository
- Company and employee persistence
- Document upload API
- Document listing API
- Document download API
- Backend integration tests

### Frontend Developers

Responsible for:

- API integration
- Live document upload interface
- Live documents list
- Loading and error states
- Search, filtering and pagination

---

## Authentication Storage Modes

The application supports two storage modes.

### Memory Mode

Use:

AUTH_STORAGE=memory

This mode uses the existing in-memory repository.

Data is not persistent after a backend restart.

### PostgreSQL Mode

Use:

AUTH_STORAGE=postgres

This mode uses the PostgreSQL authentication
repository and requires the database schema
to be migrated successfully.

---

## Frontend Document Modes

### Demo Mode

Use:

VITE_DOCUMENTS_MODE=demo

Displays the existing Sprint 1 mock documents.

### Live Mode

Use:

VITE_DOCUMENTS_MODE=live

Connects the upload and documents pages
to the PostgreSQL-backed Backend APIs.

---

## PostgreSQL Setup

1. Start PostgreSQL 16 using the team's
   Docker Compose configuration or a
   compatible local PostgreSQL instance.

2. Configure local database credentials.

3. Create the development database.

4. Run the reviewed Database Engineer
   migrations using dbmate.

5. Run the approved integration migration
   for document timestamps, if required.

6. Configure the Backend DATABASE_URL.

7. Set AUTH_STORAGE=postgres.

---

## Backend Environment

Example configuration:

    APP_ENV=development
    AUTH_STORAGE=postgres

    DATABASE_URL=postgresql+psycopg://docflow:YOUR_PASSWORD@localhost:5432/docflow

    JWT_SECRET=YOUR_UNIQUE_LOCAL_SECRET
    JWT_EXPIRATION_HOURS=8

    ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

Store actual credentials in the local .env file.

Never commit real secrets.

---

## Frontend Environment

Example configuration:

    VITE_API_BASE_URL=http://127.0.0.1:8000
    VITE_DOCUMENTS_MODE=live

Store these values in frontend/.env.local.

Restart the frontend development server
after changing environment variables.

---

## Backend Development Commands

From the backend directory:

    py -3.12 -m venv .venv

    .venv\Scripts\python.exe -m pip install -r requirements.txt

    .venv\Scripts\python.exe -m pytest -q

    .venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

---

## Frontend Development Commands

From the frontend directory:

    npm ci

    npm run typecheck

    npm run build

    npx vitest run --environment jsdom

    npm run dev -- --host 127.0.0.1

---

## Integration Verification

### Authentication

- Register a company.
- Log in as the Admin.
- Create an Employee.
- Restart the Backend.
- Log in again using the same credentials.
- Verify that user data persisted.

### Document Upload

- Log in to the workspace.
- Navigate to Upload Document.
- Upload a supported file.
- Confirm the API returns UPLOADED.
- Open the Documents page.
- Confirm the document is listed.
- Reload the page.
- Confirm that the document remains stored.

### Tenant Isolation

- Create two separate companies.
- Upload documents as users from each company.
- Verify that users only see their own company's documents.
- Verify that cross-company downloads are rejected.

---

## Security Notes

- JWT secrets must remain private.
- Database passwords must remain private.
- Never commit .env or frontend/.env.local.
- Every API request must validate authentication.
- Database queries must enforce company isolation.
- Document downloads must only access authorized files.

---

## Current Limitations

The current integration stores original documents.

The following features are not integrated yet:

- Real OCR execution
- AI extraction pipelines
- Extraction data persistence
- Invoice-to-PO matching
- Duplicate detection
- Document review and approval
- Dashboard database analytics
- PDF page-count validation

These features will be implemented
in later integration stages.

---

## Team Handoff

Before merging this integration into the team branch:

1. Obtain Database Engineer approval.
2. Verify PostgreSQL migrations.
3. Run Backend tests.
4. Run Frontend tests.
5. Verify authentication persistence.
6. Verify document upload and listing.
7. Confirm role and tenant isolation.
8. Request code review through a Pull Request.

Do not merge unverified database changes
directly into main.