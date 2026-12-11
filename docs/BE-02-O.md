# BE-02-O — Backend observability, application security and performance

## Scope
- Process-local HTTP status-family counts and elapsed-time aggregates. Internal `/internal/metrics` is excluded from public OpenAPI and disabled unless `INTERNAL_METRICS_TOKEN` is configured. Use a dedicated secret delivered by deployment; never place it in source control.
- Independent processing worker emits allowlisted JSON events for attempts, success, retries, DEAD and lost leases. Worker metrics are process-local, not included in API process counters; deployment must collect structured logs across processes.
- JSON formatter deliberately drops arbitrary messages and exception text. Uvicorn access logs are disabled. Deployment must separately verify third-party handlers, reverse proxy and infrastructure logs.
- Explicit CORS origins, security headers and bounded request buffering. HTTPS responses receive HSTS. Swagger/ReDoc are exempt from the strict default CSP to preserve their functionality. Existing MIME, signature, PDF page and image pixel checks remain in place. This is not malware scanning or a replacement for proxy request/time/concurrency limits. Early middleware errors may lack CORS headers; unhandled server errors outside middleware require deployment-level header coverage.
- Workspace list keeps a bounded page and count query; removes unnecessary business joins when not searching and uses half-open UTC timestamp bounds rather than casting each stored timestamp to a date. Adds tenant transaction context for list reads. Actual index selection depends on deployed schema and statistics. Substring search and deep OFFSET remain potential bottlenecks.

## Reproduce
From backend with the project virtual environment activated:

```powershell
python -m pytest tests/test_observability.py -q -s
python -m pytest -q
```

The local health benchmark prints 50 in-process TestClient request samples, p50/p95/max. It measures application overhead, not production throughput, network latency, AI inference or database latency. No performance threshold is claimed. Record the actual printed output in the PR.

## PostgreSQL performance acceptance (pending)
With a restricted application role, deployed migrations, representative synthetic tenant data and an authorized tenant UUID, set the transaction-local `app.company_id`. Use `EXPLAIN (ANALYZE, BUFFERS)` on the document list/count queries and processing_jobs status aggregation in a test environment; record query plans, row counts and latency without document values. Compare before/after UTC date predicate and join removal. Run concurrent upload/worker and RLS tests. Do not run performance probes against customer data. Database runtime, live worker aggregation and infrastructure limits remain integration checks; no database plan or speedup is claimed here.
