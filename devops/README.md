# devops

Infrastructure scripts and infrastructure tests for DocFlow AI (owner: DevOps, OPS-01).

| Path | Purpose |
|---|---|
| `scripts/migrate.sh`, `scripts/migrate.ps1` | Run dbmate migrations against the Compose database (`make db-up`, `make db-test-up`, …) |
| `scripts/smoke-test.sh` | Post-deployment smoke test: health, readiness/database, frontend, auth, upload + processing, OCR runtime, logs. Exit code ≠ 0 means the deployment must be investigated. |
| `scripts/backup.sh` | `pg_dump` custom-format backup with verification, checksum and retention (direct URL or Compose mode) |
| `scripts/restore.sh` | Restore into an empty `_test`/`_restore` database and print record counts |
| `tests/test_infrastructure.py`, `tests/test_database.sh` | Docker-based infrastructure tests (require Docker) |

Documentation:

- Local setup: [`docs/devops/local-setup.md`](../docs/devops/local-setup.md)
- Docker architecture: [`docs/devops/docker-architecture.md`](../docs/devops/docker-architecture.md)
- CI/CD: [`docs/devops/ci-cd.md`](../docs/devops/ci-cd.md)
- Backup and recovery: [`docs/devops/backup-recovery.md`](../docs/devops/backup-recovery.md)
- Rollback: [`docs/devops/rollback.md`](../docs/devops/rollback.md)
- Production deployment (blocked): [`docs/deployment.md`](../docs/deployment.md)

## Smoke test

```bash
BACKEND_URL=http://127.0.0.1:8000 FRONTEND_URL=http://127.0.0.1:8080 \
  bash devops/scripts/smoke-test.sh
```

Without `SMOKE_EMAIL`/`SMOKE_PASSWORD` the script registers a uniquely named
fictional company per run — use that only on local, test or staging
databases. Failure conditions: any endpoint unreachable or returning an
unexpected status, `/ready` not reporting a connected and migrated database,
a valid PDF not reaching `PENDING_REVIEW` within `SMOKE_TIMEOUT` seconds, OCR
returning no text for the sample image, or logs not accessible.

Result on 2026-12-04 against the local stack (uvicorn + Vite + PostgreSQL test
database): **11 passed, 0 failed**. With the backend stopped/unreachable the
script reported failures and exited with code 1.
