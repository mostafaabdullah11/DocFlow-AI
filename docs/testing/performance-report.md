# Performance, load and resilience report (QA-02-F)

| | |
|---|---|
| Date | 2026-12-15 |
| Status | **Load tests NOT RUN**: k6 scripts are ready, but no staging/production VM was available and k6 is not installed on the development machine. A **local single-client baseline** and the component measurements of M1 and M2 are reported below. They are lower bounds and do **not** prove the §6.12 targets, which are defined for 20 concurrent users on the production VM. |

## 1. Targets (§6.12) and current evidence

| Target | Evidence available | Verdict |
|---|---|---|
| API reads p95 < 500 ms at 20 concurrent users on the production VM | Local single client: p95 36–51 ms (§3) | **Pending** (run `mixed_read.js` on the VM) |
| Copilot p95 < 1.5 s | Local single client: p95 75 ms; NLU alone p95 16 ms (RQ8) | **Pending** under load |
| 1-page searchable PDF processed p95 ≤ 5 s | PDF read p95 0.28 s + extraction p95 0.034 s (M2, `ai-eval/results/final/performance.json`); local upload+process median 1.5 s | Likely met; **pending** on the VM |
| 1-page scan/photo p95 ≤ 20 s | Scan read p95 2.58 s (M2); local max 4.3 s for PNG photo upload+process | Likely met; **pending** on the VM |
| 30-document burst processed ≤ 10 min, 0 lost | `upload_burst.js` ready | **NOT RUN** |
| < 1 % non-4xx errors under load | Local baseline: 0 errors in 275 requests | **Pending** under load |
| Soak: 5 users × 60 min, memory growth ≤ 10 %, no errors | `soak.js` ready | **NOT RUN** |
| Resilience: restart worker/backend/DB during load, no lost jobs | Durable-queue behaviour tested functionally (`tests/integration/test_audit_and_jobs.py`, `backend/tests/test_processing_jobs.py`) | **NOT RUN** under load |
| Database queries ≤ 100 ms (lists) / ≤ 200 ms (dashboards) | M1, `EXPLAIN ANALYZE` on 10,521 documents as `docflow_app`: all ≤ 4.14 ms (`database/README.md` H.5) | **Met** (DB level) |

## 2. Scripts (`tests/performance/`)

| Script | Scenario | Thresholds encoded |
|---|---|---|
| `mixed_read.js` | 20 VUs × 10 min: document list with filter, detail, evidence, dashboard, analytics overview, copilot (EN + AR) | `http_req_failed < 1 %`, reads p95 < 500 ms, copilot p95 < 1.5 s |
| `upload_burst.js` | 30 VUs × 1 upload each (text PDFs, scans, photos; Arabic files via `ARABIC_FILES`), polls until processed | 30 processed, 0 lost, max time < 10 min |
| `soak.js` | 5 VUs × 60 min, re-login every 10 min (15-minute tokens) | 0 failed requests, reads p95 < 500 ms |
| `local_baseline.py` | In-process, single client, disposable `*_test` DB | none (measurement only) |

Run (staging, a dedicated load-test company, a MANAGER or EMPLOYEE account without TOTP):

```bash
k6 run -e BASE_URL=https://staging.example/api -e QA_EMAIL=... -e QA_PASSWORD=... \
       --summary-export=perf-mixed.json tests/performance/mixed_read.js
```

Note: the copilot allows 30 questions per user per minute and returns HTTP 429
beyond that. With 20 VUs on one account, `mixed_read.js` exceeds this on purpose
unless several load-test accounts are used. Either spread the VUs over ≥ 3 accounts
or read the copilot results as a rate-limit test.

## 3. Local single-client baseline (measured)

Environment: Windows 11 laptop, Python 3.13 `.venv`, PostgreSQL 18.6 disposable
cluster on localhost, application in-process (`TestClient`, no network, no TLS), one
company with 10 processed invoices, 50 samples per endpoint after one warm-up
(25 for the copilot, below its rate limit). Command:
`python tests/performance/local_baseline.py --documents 10 --samples 50 --out perf-local.json`.

| Endpoint | p50 ms | p95 ms | max ms | n | errors |
|---|---:|---:|---:|---:|---:|
| `GET /documents` (page 1, 20) | 30.8 | 50.3 | 64.3 | 50 | 0 |
| `GET /documents/{id}` | 29.2 | 44.6 | 56.8 | 50 | 0 |
| `GET /documents/{id}/evidence` | 29.2 | 41.5 | 59.1 | 50 | 0 |
| `GET /dashboard/v2` | 28.8 | 51.4 | 53.4 | 50 | 0 |
| `GET /analytics/overview` | 19.5 | 36.2 | 42.6 | 50 | 0 |
| `POST /copilot/query` | 61.2 | 75.1 | 89.9 | 25 | 0 |

Upload plus in-process extraction (alternating searchable PDF and PNG photo, 10
documents): median 1.50 s, max 4.27 s.

A first run with 50 copilot samples produced 21 HTTP 429 responses. That is the
copilot rate limit (30 per user per minute) working as designed, and the script was
changed to stay below it.

## 4. Component measurements by other members (cited)

| Component | Measurement | Source |
|---|---|---|
| PDF text read | p50 0.086 s, p95 0.281 s (n=58) | `ai-eval/results/final/performance.json` (M2) |
| Scan OCR read | p50 2.04 s, p95 2.58 s (n=33) | same |
| Extraction (full profile) | p50 0.022 s, p95 0.034 s (n=91) | same |
| Mail classification | p95 6.65 ms | `rq10_mail.json` |
| Semantic matching | p95 20.2 ms | `rq11_semantic_matching.json` |
| DB queries under RLS | ≤ 4.14 ms on 10,521 documents | `database/README.md` H.5 (M1) |
| `ai_store_extraction()` | median 4.46 ms, p95 6.30 ms | same |

## 5. Graphs

The k6 runs export `--summary-export` JSON. Graphs (latency over time, RPS, error
rate) come from the Grafana "Application" dashboard during the run
(`docs/devops/monitoring.md`), and screenshots go into this section. There are no
graphs yet because no load run has taken place.

## 6. Defects and observations

| Id | Observation | Owner |
|---|---|---|
| PERF-1 | The backend exports no latency histogram, so p95 per route cannot be monitored in production (only the k6 run measures it). | M3 (BE-02-O) |
| PERF-2 | The copilot rate limit is per user; load tests must use several accounts. Not a defect. | — |
