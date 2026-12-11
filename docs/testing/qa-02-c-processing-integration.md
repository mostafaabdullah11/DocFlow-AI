# QA-02-C tranche 4 — durable processing (F-21)

Status: draft tests, NOT RUN against integrated v2. Sources: master plan §6.12,
DB-02-E, DB-02-H, BE-02-K and QA-02-C/F; migration 107/110 on the supplied DB branch.

| Case | Requirement | Test |
|---|---|---|
| PROC-V2-01 | F-21.1/2 | Upload creates a durable queued row; independent worker extracts a real PDF |
| PROC-V2-02 | F-21.1/2 | Reprocessing creates a distinct job and completes |
| PROC-V2-03 | F-21.1 | Two transactions cannot claim the same row; abandoned claim recovered |
| PROC-V2-04 | F-21.2/4 | Worker startup recovers a simulated stale lease without duplicating the job |
| PROC-V2-05 | F-21.3 | Exhausted stale lease becomes DEAD; failed document remains manually editable |

## Execution prerequisites

Dedicated disposable migrated `_test` PostgreSQL database; restricted app login,
RLS; integrated v2 auth and worker; no external workers or concurrent test runs
against this database; local fixtures and real offline OCR dependencies. Recreate
this isolated database between runs if an earlier run left unfinished jobs. Never
run against staging/production. Set `QA02_QUEUE_EXCLUSIVE=1` only after confirming
exclusive use. The suite starts a local worker process and terminates it on exit.

```bash
python -m pytest tests/integration/qa02_processing_v2.py --collect-only -q
QA02_QUEUE_EXCLUSIVE=1 python -m pytest tests/integration/qa02_processing_v2.py -v -rs
```

The supplied dev snapshot lacks migrations 107/110 and the v2 worker. Runtime
results remain blocked; passing collection is not passing integration. The DB
branch's `jobs_claim_next` and `jobs_requeue_stuck` functions require tenant
context; confirm how the worker discovers tenants without bypassing RLS with M1/M3.
The draft API shapes and worker environment require confirmation at handoff.
Worker stderr is not retained by these tests; reproduce startup failures locally
with sanitized logs. Current stale lease tests inject the database state rather
than killing a process during OCR; actual mid-job process/container interruption,
retry/backoff timing, graceful shutdown, concurrent workers, and load metrics
remain outstanding (QA-02-C/F). No measured resilience or performance claim yet.
