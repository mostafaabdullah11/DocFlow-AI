# DocFlow AI - Railway Staging Deployment

Deployment date: 2026-12-23
Environment: staging
Deployed source commit: 56a1938

## Deployment URL

https://frontend-staging-958d915c.up.railway.app

## Infrastructure

| Service | Status |
|---|---|
| PostgreSQL | Online |
| Database bootstrap | Completed |
| FastAPI backend | Online |
| React/Nginx frontend | Online |
| Background worker | Online |

## Database

- All 53 migrations successfully applied.
- Zero pending migrations.
- Persistent PostgreSQL volume.
- Restricted backend and worker database roles.
- Private database networking.
- SSL-required database connections.

## Deployment Configuration

- Backend port: 8000.
- Frontend port: 8080.
- Worker command: python -m app.worker --concurrency 1
- Backend healthcheck: /ready
- Frontend healthcheck: /health
- Healthcheck timeout: 300 seconds.
- Frontend proxies API requests through private networking.
- Runtime credentials managed through Railway variables.

## Verified Workflows

- Frontend health endpoint.
- Backend readiness endpoint.
- PostgreSQL connectivity and schema readiness.
- Company registration and authentication.
- Company owner dashboard.
- Document upload and invoice extraction.
- Gmail OAuth authorization.

## Staging Limitations

- Email OTP verification temporarily disabled.
- Application uses testing environment configuration.
- LLM processing disabled.
- Railway free-tier resource limitations.
- Database backup and restore verification pending.
- Full end-to-end regression testing pending.

## Security

- No credentials committed to Git.
- Backend and database remain privately networked.
- Secure cookies enabled.
- Separate restricted database roles.
- Staging deployment is not approved for production data.
