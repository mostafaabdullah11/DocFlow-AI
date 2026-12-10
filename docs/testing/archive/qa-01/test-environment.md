# DocFlow AI — Test Environment

## Environment used for the 2026-12-04 execution

| Item | Value |
|---|---|
| Code | branch `dev`, base commit `a478bd3` plus the uncommitted review changes |
| OS | Windows 11 Pro (10.0.26200) |
| Python | 3.13 (project `.venv` for AI tests; separate virtual environment for backend/QA) |
| Node.js | 24.19.0 |
| PostgreSQL | 18 (local disposable cluster on `127.0.0.1:55432`, trust authentication, no real data). Databases: `docflow_ai_test` (DB/backend/QA tests), `docflow_e2e_test` (E2E + smoke), `docflow_restore_test` (restore test). All migrated with the 17 project migrations. |
| Tesseract | installed locally (OCR tests and smoke OCR check passed) |
| Browser | Playwright Chromium |
| Backend for E2E | `uvicorn app.main:app` on `127.0.0.1:8000`, `APP_ENV=testing`, `AUTH_STORAGE=postgres`, `AI_PROCESSING_MODE=real`, `DOCFLOW_ENABLE_LLM=0`, empty `GEMINI_API_KEY`, random test-only `JWT_SECRET` |
| Frontend for E2E | Vite dev server on `127.0.0.1:5173`, `VITE_DOCUMENTS_MODE=live` |
| Docker | **not available** — Compose, image builds and `devops/tests` not executed |

The project targets PostgreSQL 16 (Docker image and CI). PostgreSQL 18 was
used locally only because it was the installed server; CI runs the same
suites on PostgreSQL 16.

## CI environment

GitHub Actions `ubuntu-latest`, Python 3.12, Node from `frontend-ci.yml`,
`postgres:16` service container, `tesseract-ocr` + `tesseract-ocr-eng`,
dbmate v2.37.0. See [docs/devops/ci-cd.md](../../../devops/ci-cd.md).

## Reusable fixtures

| Fixture | File | Purpose |
|---|---|---|
| `database_url` | `tests/conftest.py` | Reads `DOCFLOW_TEST_DATABASE_URL`; skips with "NOT RUN" when unset; refuses non-`_test` databases |
| `client` | `tests/conftest.py` | FastAPI `TestClient` configured for PostgreSQL + real AI, LLM off, random JWT secret |
| `db` | `tests/conftest.py` | Direct psycopg connection for database-level assertions |
| `tenant`, `other_tenant` | `tests/conftest.py` | Two independent fictional companies |
| `Tenant` helpers | `tests/qa_support.py` | register/login, upload, save, review, approve, checks, export |
| E2E helpers | `tests/e2e/fixtures/helpers.ts` | API registration, UI login, client-side navigation, upload, wait for extraction |

## Setup instructions

See [tests/README.md](../../../../tests/README.md) for the exact commands.
