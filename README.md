# DocFlow AI

AI-powered processing of invoices and purchase orders for small and medium
companies: upload a PDF or image, extract the data with OCR, validate the
numbers, detect duplicates, compare invoices with purchase orders, review and
approve, then export to CSV or Excel.

**Status (2026-12-04):** integrated MVP running locally (React frontend,
FastAPI backend, PostgreSQL 16, offline AI/OCR). Automated suites pass — see
[`docs/testing/test-report.md`](docs/testing/test-report.md). Production
deployment is **not done yet** ([`docs/deployment.md`](docs/deployment.md)).

## Architecture

![Component architecture](docs/diagrams/component-architecture.png)

| Part | Technology | Folder | Docs |
|---|---|---|---|
| Frontend | React 19, TypeScript, Vite, Vitest | `frontend/` | [frontend/README.md](frontend/README.md), [docs/frontend/](docs/frontend/architecture.md), [User Manual](docs/user-manual.md) |
| Backend | FastAPI, SQLAlchemy, psycopg, PyJWT, Argon2 | `backend/` | [backend/README.md](backend/README.md), [docs/api.md](docs/api.md), [docs/backend/](docs/backend/architecture.md) |
| AI/OCR | PyMuPDF text extraction, Tesseract (pytesseract), OpenCV preprocessing, rules extractor (optional Gemini LLM, disabled by default) | `ai/`, `ai-eval/` | [docs/ai/](docs/ai/architecture.md) |
| Database | PostgreSQL 16, dbmate migrations | `database/` | [docs/database/](docs/database/data-dictionary.md) |
| DevOps | Docker Compose, Nginx, GitHub Actions | `compose.yaml`, `Makefile`, `devops/`, `.github/` | [docs/devops/](docs/devops/local-setup.md) |
| QA | pytest integration/security, Playwright E2E | `tests/`, `test-data/` | [tests/README.md](tests/README.md), [docs/testing/](docs/testing/test-plan.md) |

Diagrams: [`docs/diagrams/`](docs/diagrams/README.md).

## Quick start (Docker)

```bash
cp .env.example .env
# Set POSTGRES_PASSWORD, JWT_SECRET and MFA_ENCRYPTION_KEY in .env.
# Generate JWT_SECRET: python -c "import secrets; print(secrets.token_urlsafe(48))"
# Generate MFA_ENCRYPTION_KEY: python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
make up                   # or: docker compose -p docflow-ai up -d --build
make status
```

* Frontend: http://127.0.0.1:8080
* API documentation: http://127.0.0.1:8000/docs
* Readiness: `make health`

Full guide and troubleshooting: [docs/devops/local-setup.md](docs/devops/local-setup.md).
Running the backend and frontend without Docker: [backend/README.md](backend/README.md),
[frontend/README.md](frontend/README.md).

## Tests

| Suite | Command |
|---|---|
| Database | `DOCFLOW_TEST_DATABASE_URL=postgres://…/docflow_ai_test python -m pytest database/tests` |
| AI/OCR | `python -m pytest -q ai/tests` (or `make ai-test`) |
| Backend | `cd backend && ruff check . && python -m pytest -q` |
| Frontend | `cd frontend && npm run lint && npm test && npm run build` |
| QA integration + security | `DOCFLOW_TEST_DATABASE_URL=… python -m pytest tests/integration tests/security` |
| E2E (Playwright) | see [tests/README.md](tests/README.md) |
| Smoke test (running stack) | `bash devops/scripts/smoke-test.sh` |

No test calls a paid or external AI service.

## Team ownership

| Member | Responsibility | Primary folders |
|---|---|---|
| M1 | PostgreSQL database, migrations, seed data, database tests | `database/`, `docs/database/` |
| M2 | OCR, extraction, structured JSON, AI tests and evaluation | `ai/`, `ai-eval/`, `docs/ai/` |
| M3 | FastAPI backend, business logic, authentication, backend tests | `backend/`, `docs/backend/`, `docs/api.md` |
| M4 | React frontend, UI, component tests, User Manual | `frontend/`, `docs/frontend/`, `docs/user-manual.md` |
| M5 | Docker, CI/CD, deployment, backups, infrastructure tests | `.github/`, `devops/`, `compose.yaml`, `docs/devops/` |
| M6 | Independent integration, E2E and security testing, reporting | `tests/`, `test-data/`, `docs/testing/` |

## Branches

* `main` — releases (tagged `v0.x` / `v1.0`).
* `development` / `dev` — integration branches.
* Feature branches are merged into the integration branch through reviewed
  pull requests with green CI ([docs/devops/ci-cd.md](docs/devops/ci-cd.md)).

## Security

Never commit `.env`, credentials, API keys, real customer documents or
production data. Use only fictional documents for tests and demos.
