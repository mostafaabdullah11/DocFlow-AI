# DocFlow AI — Local PostgreSQL Setup

## Prerequisites
- Docker Desktop
- Docker Compose
- Git

## Environment Setup

1. Clone the repository.
2. Copy `.env.example` to `.env`.
3. Set your local PostgreSQL credentials.

Required variables:

```dotenv
POSTGRES_DB=docflow_db
POSTGRES_USER=docflow_user
POSTGRES_PASSWORD=your_local_password
```

Never commit `.env` or real credentials.

## Start the Database

```bash
docker compose up -d db
```

## Verify Database Health

```bash
docker compose ps
```

The database should report `healthy`.

## Database Connection

For pgAdmin, DBeaver, or another local PostgreSQL client:

- Host: `127.0.0.1`
- Port: `5432`
- Database: Value of `POSTGRES_DB`
- Username: Value of `POSTGRES_USER`
- Password: Value of `POSTGRES_PASSWORD`

## Stop the Database

```bash
docker compose down
```

The persistent volume is retained.

Do not use `docker compose down -v` unless intentionally removing data from a disposable environment.

## Troubleshooting

Check database logs:

```bash
docker compose logs db
```

Check the container status:

```bash
docker compose ps
```

## Verification Results

- PostgreSQL 16 started successfully.
- Container health check passed.
- SQL connection succeeded.
- Test data persisted after container restart.

---

# Complete Local Application Stack

The sections above cover PostgreSQL only. This section starts the whole
application with Docker Compose. Architecture details:
[docker-architecture.md](docker-architecture.md).

## Prerequisites

- Docker Desktop (or Docker Engine) with Compose v2
- Git
- GNU Make (optional; every `make` target is a `docker compose` command shown in the `Makefile`)

## 1. Clone and configure

```bash
git clone <repository-url> docflow-ai
cd docflow-ai
cp .env.example .env
```

Edit `.env`: set `POSTGRES_PASSWORD` and a random `JWT_SECRET` of at least
32 bytes (for example `python -c "import secrets; print(secrets.token_urlsafe(48))"`).
Set `MFA_ENCRYPTION_KEY` to a generated Fernet key before testing MFA:
`python -c "import base64,secrets; print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"`.
Keep the key stable for the database containing existing MFA enrollments.
Never commit `.env` or any secret environment file.

## 2. Start, stop and inspect

| Action | Command |
|---|---|
| Build and start everything | `make up` (`docker compose -p docflow-ai up -d --build`) |
| Status / health | `make status` |
| Readiness | `make health` (backend `/ready`) |
| Logs | `make logs`, `make logs-backend`, `make logs-frontend`, `make logs-db` |
| Stop (keep data) | `make stop` or `make down` |

Open `http://127.0.0.1:8080` (frontend) and `http://127.0.0.1:8000/docs`
(API documentation).

## 3. Migrations and seed data

- Migrations run automatically through the `migrate` service before the backend starts.
- Manual: `make db-up`, `make db-status`.
- Disposable test database: `make db-test-up`, `make db-test-rollback`.
- Demo/business scenarios (fictional data, test database only): `make db-seed`.

## 4. Running tests

| Suite | Command |
|---|---|
| AI/OCR (isolated container) | `make ai-test` |
| Backend (inside the container) | `make backend-test` |
| Frontend (build container) | `make frontend-test` |
| Smoke test against the running stack | `bash devops/scripts/smoke-test.sh` |
| QA integration/security and E2E | see [`tests/README.md`](../../tests/README.md) |

## 5. Troubleshooting

| Symptom | Check |
|---|---|
| `Set POSTGRES_DB in .env` (or similar) | `.env` is missing or incomplete |
| `backend` unhealthy | `make logs-backend`; `/ready` returns 503 when the database is unreachable or migrations are incomplete |
| `migrate` exited with an error | `docker compose logs migrate`; fix the migration, then `make up` |
| Port already in use | change `BACKEND_PORT`, `FRONTEND_PORT` or `POSTGRES_PORT` in `.env` |
| Frontend shows a workspace connection error | backend not ready or `VITE_DOCUMENTS_MODE` does not match the backend storage |
| Cannot connect from pgAdmin to `127.0.0.1:5432` | see the note on the internal network in [docker-architecture.md](docker-architecture.md) |

> The full Compose stack was **not executed** during the 2026-12-04 review
> because Docker was not available on the review machine.
