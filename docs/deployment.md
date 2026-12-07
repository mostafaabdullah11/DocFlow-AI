# DocFlow AI — Production Deployment

## Status

**Production deployment: BLOCKED / NOT DONE (2026-12-04).**

No hosting provider has been selected, no production URL exists, HTTPS is not
configured and no deployment secrets are available. Nothing in this document
claims a live deployment. The application has been verified only on a local
stack (see [testing/test-report.md](testing/test-report.md)).

Decisions needed from the team (owner: DevOps, approval: team lead):

1. Hosting provider for containers (for example a VM with Docker Compose, or a
   container platform) and for PostgreSQL 16 (managed service recommended for
   automated backups).
2. Production domain and TLS certificate source.
3. Location of production secrets (hosting secret store + GitHub environment
   secrets).

## Target architecture

See [diagrams/deployment.png](diagrams/deployment.png) and
[devops/docker-architecture.md](devops/docker-architecture.md):

* `frontend` (Nginx, static SPA) is the only public entry point; it proxies
  `/api/` to the backend.
* `backend` (FastAPI + Tesseract) runs with `AUTH_STORAGE=postgres`,
  `AI_PROCESSING_MODE=real`, `DOCFLOW_ENABLE_LLM=0`.
* PostgreSQL 16 is not exposed publicly.

## Required environment variables

| Variable | Production value |
|---|---|
| `APP_ENV` | `production` |
| `DEBUG` | `false` |
| `DATABASE_URL` / `POSTGRES_*` | production database (secret) |
| `JWT_SECRET` | random value of at least 32 bytes (secret) |
| `JWT_EXPIRATION_HOURS` | `8` |
| `ALLOWED_ORIGINS` | the production HTTPS origin only |
| `MAX_UPLOAD_SIZE`, `MAX_PDF_PAGES` | `10485760`, `10` |
| `AI_PROCESSING_MODE` | `real` |
| `DOCFLOW_ENABLE_LLM` | `0` unless the team approves an external LLM and its cost |

## Deployment procedure (Docker Compose host)

```bash
git checkout <release tag>
cp .env.example .env              # fill in production secrets on the server only
bash devops/scripts/backup.sh     # pre-deployment backup (BACKUP_MODE=compose)
docker compose up -d --build      # migrate runs automatically before backend starts
docker compose ps                 # all services healthy
FRONTEND_URL=https://<domain> BACKEND_URL=https://<domain>/api \
  SMOKE_EMAIL=<dedicated smoke account> SMOKE_PASSWORD=<secret> \
  bash devops/scripts/smoke-test.sh
```

A failed smoke test means the deployment is unsuccessful: investigate with
`make logs-backend` and roll back ([devops/rollback.md](devops/rollback.md)).

## HTTPS

Terminate TLS at the hosting platform's load balancer or a reverse proxy in
front of the `frontend` container (for example Caddy or Nginx with Let's
Encrypt) and redirect HTTP to HTTPS. **Not configured** — depends on the
hosting decision.

## Health checks

| Endpoint | Meaning |
|---|---|
| `GET /health` | Process is up |
| `GET /ready` | Database reachable and all migrations applied (503 otherwise) |
| `GET /` on the frontend | Nginx serves the SPA |

## Known limitations

* Background extraction is not a durable queue; a restart during processing
  requires a reprocess.
* Single backend instance assumed (processing concurrency is limited in-process).
* OCR is CPU-bound; size the host accordingly.
