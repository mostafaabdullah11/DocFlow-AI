# Test environment v2 — QA-02-B

Snapshot inspected: dev `07950cb`. Historical environment/evidence is archived; current runtime values below are requirements or pending handoffs, not deployed services verified by QA.

| Environment | Configuration / owner | Status |
|---|---|---|
| Local | Python 3.12+, Node per frontend lockfile, PostgreSQL 16, Tesseract eng+ara; isolated migrated `_test` DB | Setup pending |
| CI | GitHub Actions, composed stack, coverage and browser reports, M5 | Confirm green run and required checks |
| Staging | HTTPS URL from H-04; dedicated fictional tenants and scan authorization | URL pending |
| Production | M5 RC and final URL; dedicated smoke/demo companies only | H-17 pending |

Local tests: follow [tests/README.md](../../tests/README.md). Set DOCFLOW_TEST_DATABASE_URL to a disposable migrated `_test` database; use docflow_app after RLS handoff; migrations use docflow_owner. Keep DOCFLOW_ENABLE_LLM=0, GEMINI_API_KEY empty, secrets injected and never committed. Existing fixtures enforce `_test`; revise fixtures with M3/M1 for v2 roles and sessions. Confirm Tesseract `--list-langs` includes eng/ara. Playwright full Chromium and smoke Firefox/WebKit; use staging/production only through dedicated authorized test accounts.

## Test accounts and data

Create unique fictional companies A/B, each with Owner, Admin, Manager (limit 10000), Employee; additional approver, inactive account, MFA-enrolled and forced-change accounts; secrets from local environment/CI secret store. Use per-participant demo clones for UAT. Record identifiers (not credentials) in execution log. D0 regression and D1–D8 manifests per §7.3; H-15 demo/performance seeds pending. No real documents. Record version/commit, migration revision, OCR model, browser, dataset hash, time, environment and report link per run.

## Open handoffs

H-03 final OpenAPI and examples, H-04 URLs/CI, H-07 RLS role, H-09 auth APIs, H-15 data, H-16 selectors, H-17 production and H-18 research results. Do not mark unavailable evidence passed.
