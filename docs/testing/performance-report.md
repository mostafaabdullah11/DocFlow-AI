# QA-02-F — performance and resilience evidence

## 2026-12-11 execution update — BLOCKED / NOT RUN

Scripts `mixed-read.js`, `upload-burst.js`, `soak.js` and shared `common.js` present. `k6 version` returned command not found. The performance README requires M5-approved disposable HTTPS staging, H-14/H-15, 20 dedicated manager accounts and 30 short-lived upload tokens for burst; these prerequisites were not confirmed. No local load run was substituted for the production-sized target VM. M3/M5 to provide the approved environment/accounts and monitoring; M6 to run the documented scripts separately and preserve redacted summaries. No latency, throughput, job-loss, memory or resilience claims.

Status: scripts drafted; NOT RUN. H-14/H-15 and M5 staging/production-like VM required. See tests/performance/README.md. No graphs or measured values yet.

| Scenario | Target | Measured | Status |
|---|---|---|---|
| Mixed read, 20 VUs 10 min | list/detail/dashboard p95 <500 ms, copilot p95 <1500 ms, non-4xx errors <1% | — | NOT RUN |
| 30-document burst | all finish ≤10 min; zero lost or duplicated jobs | — | NOT RUN |
| Single searchable/scanned PDF | p95 ≤5s/20s | — | NOT RUN |
| Soak, 5 VUs 60 min | no errors; memory growth ≤10% | — | NOT RUN |
| Resilience | no lost jobs; recover; alerts fire | — | NOT RUN |

Resilience protocol: with M5, snapshot staging and establish baseline; start a controlled synthetic workload; record document/job IDs; restart worker, backend, then DB in separate trials; verify job claims/terminal states and exact counts, alerts and recovery time; capture Prometheus/Grafana graphs with UTC timestamps; abort on instability and restore if needed. No restarts outside designated staging. Report regression issues to M1/M2/M3/M5. Attach k6 summaries, p95 plots, memory start/end/peak and logs after redaction. Production target confirmation is a separate approved read-mostly run, not this destructive drill.
