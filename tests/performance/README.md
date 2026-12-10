# QA-02-F performance scripts — staging only

Prerequisites: M5-approved disposable HTTPS staging origin, H-14 routes, H-15 seeded QA company and document, k6 installed; 20 dedicated QA Manager accounts (same test tenant, financial permission, no forced MFA), 30 short-lived dedicated upload-account tokens for burst. Never use production or real data. Do not commit secrets. Set `QA_STAGING_APPROVED=1`, `QA_BASE_URL` and `QA_APPROVED_STAGING_ORIGIN` to the same approved origin, `QA_DOCUMENT_ID`, and `QA_ACCOUNTS_JSON` (array of objects with `email` and `password`); burst also needs `QA_BURST_TOKENS_JSON` (30 tokens). Use dedicated staging accounts prepared by M3/M5; do not bypass security in production. Login load is included in mixed and soak; agree on rate-limit effects with M5, do not relax production limits.

Run each separately from repository root; capture commit, dataset version, VM size, warm-up and test timestamps. Do not run the tests concurrently with each other unless a planned resilience drill calls for it.

```
k6 run --summary-export=mixed.json tests/performance/mixed-read.js
k6 run --summary-export=burst.json tests/performance/upload-burst.js
k6 run --summary-export=soak.json tests/performance/soak.js
```

Burst uses 30 distinct fictional EN/AR/bilingual invoice files and one iteration per VU. Record 30 unique returned IDs and independently verify persisted jobs and terminal status; a successful HTTP status alone does not prove zero lost jobs. Duplicate detection and terminal statuses need H-09/H-14 confirmation. Processing durations are upload-to-PENDING_REVIEW end-to-end, including queue and polling overhead; additionally measure single-document processing without burst contention against §6.12. No performance results are claimed until run on the target VM. Monitor memory/CPU and restart drill with M5. Keep exports outside Git until redacted.
