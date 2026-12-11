# BE-02-K — Durable processing queue

## Runtime contract

PostgreSQL migrations 107 and 110 supply processing_jobs and tenant-scoped claim functions. Upload and reprocess enqueue within the document transaction. The separate worker claims due jobs, uses a unique lease token and renews the lease periodically. Successful persistence and job completion share a transaction. Failed attempts are requeued with 5, 10, 20 seconds exponential delay (maximum 300 seconds); the default three attempts end in DEAD and expose manual review. Recovery uses tenant-scoped SQL with lease rechecks and backoff rather than the migration's immediate-requeue helper. The worker processes one job at a time per process. Multiple workers may be deployed, subject to real concurrency verification.

## Run (from backend)

Configure AUTH_STORAGE=postgres, DATABASE_URL for a restricted application login, the required migrations including extraction v2, and AI_PROCESSING_MODE=real for production. Do not use fake AI in production. Supply authorized tenant UUIDs explicitly:

```powershell
python -m app.services.processing_worker --company <tenant-uuid> --poll-seconds 2 --lease-seconds 120
```

Repeat --company for additional tenants. Start separately from FastAPI. Tenant discovery and process supervision are deployment integration work; no bypass-RLS login is required or recommended. Existing stalled documents without jobs require an authorized reprocess or a separately reviewed backfill.

## Validation

Run `python -m pytest tests/test_processing_jobs.py -q` and `python -m pytest -q`. Local mocks exercise contracts and callbacks, not real database locks. The permission-protected `/processing/metrics` endpoint exposes per-tenant job counts (see OpenAPI). Before production acceptance, verify with migrated PostgreSQL and restricted application credentials: upload atomicity, concurrent claims, rollback of completion, restart recovery, stale lease rejection, retry timing, DEAD fallback and cross-tenant isolation. Update older database tests expecting immediate extraction to explicitly run a worker. Worker configuration and supervision belong to deployment integration. No AI engine, database migration or Docker changes are included.
