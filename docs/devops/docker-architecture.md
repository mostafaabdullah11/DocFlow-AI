# DocFlow AI — Docker Architecture

Source of truth: [`compose.yaml`](../../compose.yaml). Diagram:
[docker-architecture.png](../diagrams/docker-architecture.png).

## Services

| Service | Image | Built from | Port (host → container) | Purpose |
|---|---|---|---|---|
| `db` | `postgres:16` | official image | `127.0.0.1:${POSTGRES_PORT:-5432} → 5432` | PostgreSQL with all business data and original file bytes |
| `migrate` | `ghcr.io/amacneil/dbmate:2.37.0` | official image | none | One-shot `dbmate --wait up` of `database/migrations` (mounted read-only) |
| `backend` | `docflow-backend:dev` | `backend/Dockerfile` (`python:3.12-slim` + Tesseract OCR, non-root `appuser`) | `127.0.0.1:${BACKEND_PORT:-8000} → 8000` | FastAPI + AI/OCR, `AUTH_STORAGE=postgres`, `AI_PROCESSING_MODE=real`, `DOCFLOW_ENABLE_LLM=0` |
| `frontend` | `docflow-frontend:dev` | `frontend/Dockerfile` (`node:24-alpine` build → `nginx:stable-alpine`) | `127.0.0.1:${FRONTEND_PORT:-8080} → 80` | Static SPA; Nginx proxies `/api/` to the backend |
| `ai-tests` | `docflow-ai-ocr:test` | `ai/Dockerfile` | none, `network_mode: none` | Offline AI/OCR test run; only with `--profile testing` |

All published ports bind to `127.0.0.1` only.

## Networks

| Network | Type | Members |
|---|---|---|
| `application_network` | bridge | `frontend`, `backend` |
| `database_network` | bridge, `internal: true` (no outbound internet) | `db`, `migrate`, `backend` |

The frontend cannot reach PostgreSQL directly.

> **Note (not verified, Docker was unavailable during the 2026-12-04 review):**
> Docker does not normally publish host ports for a container that is attached
> only to an `internal` network. `db` is attached only to `database_network`,
> so the `127.0.0.1:5432` mapping (used by `docs/devops/local-setup.md` for
> pgAdmin/DBeaver and by the host-side test commands) may not be reachable.
> If it is not, attach `db` to an additional non-internal network or run host
> tools through `docker compose exec db …`.

## Startup order and health checks

1. `db` — health check `pg_isready` every 5 s (15 retries).
2. `migrate` — starts when `db` is healthy; must complete successfully.
3. `backend` — starts when `db` is healthy **and** `migrate` completed;
   health check `curl --fail http://127.0.0.1:8000/ready` (database connected
   and schema migrated).
4. `frontend` — starts when `backend` is healthy; health check `wget` on `/`.

## Volumes and persistence

* `postgres_data` → `/var/lib/postgresql/data`. Data survives `docker compose
  down`/restarts. `docker compose down -v` deletes it — use only for disposable
  environments.
* Uploaded documents are stored in PostgreSQL (`documents.file_data`), so no
  separate file volume is needed and a database backup covers the files.

## Environment variables

Defined in `.env` (copy of `.env.example`; never committed). Compose refuses to
start without `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` and
`JWT_SECRET`. Other variables (`APP_ENV`, `LOG_LEVEL`, `JWT_EXPIRATION_HOURS`,
`ALLOWED_ORIGINS`, `MAX_UPLOAD_SIZE`, `MAX_PDF_PAGES`, ports) have defaults.
The frontend's `VITE_API_BASE_URL=/api` and `VITE_DOCUMENTS_MODE=live` are
build arguments.

## Logging

`backend` and `frontend` use the `json-file` driver with rotation
(`max-size 10m`, `max-file 3`). View logs with `make logs`,
`make logs-backend`, `make logs-frontend`, `make logs-db`.
