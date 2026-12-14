# DocFlow AI — Backend & database QA retest report

**Date:** 2026-12-14 | **QA owner:** M6 | **Decision:** NO-GO (release acceptance not met)

**Scope:** Local retest of `origin/dev` at `aa337898fef7b2ee1de21436e8f2ba90db748314`, worktree branch `qa/retest-dev-20261214`. Evidence is based on operator-reported console results and supplied excerpts, not an independently executed CI run. This is a dated supplement to the project-wide QA-02-L report, not a signed acceptance of all QA-02 tasks.

## Environment and controls

- Windows / Git Bash, Python 3.13.14, pytest 9.2.0; PostgreSQL 16 in isolated Docker project `docflow-retest`, `docflow_retest_test`, local port 15433. 47 migrations applied (001–140, non-contiguous numbering).
- Backend local HTTP port 8001; independent suite used in-process FastAPI TestClient with real PostgreSQL. Restricted `docflow_backend` and `docflow_worker_login` runtime accounts; administrative account used only for disposable database setup and evidence queries. Real OCR (Tesseract 5.4, Arabic and English), external LLM disabled. Fictional data only.
- No production testing or change to product security controls reported. QA-only fixture updates: per-test simulated clients, MFA-aware login, CSRF cookie name, tenant-scoped worker subprocess. Old fixture copies retained locally; not intended for Git.

## Measured results

| Execution | Passed | Failed | Skipped | Errors | Notes |
|---|---:|---:|---:|---:|---|
| Database regression | 140 | 0 | 0 | 0 | 35.11 s; all final database cases |
| Backend memory baseline | 1228 | 0 | 23 | 0 | 43.34 s; DB-dependent cases skipped |
| Restricted PostgreSQL backend subset | 7 | 17 | — | 23 | 24 items; 23 teardown errors overlap test outcomes; not additive |
| Independent QA initial round | 111 | 7 | 19 | 104 | 241 items; setup errors, not distinct product defects |
| Independent QA final grouped round | 184 | 37 | 20 | 0 | 241 items; 76.35% of all collected, 83.26% of executed (184/221) |
| Backend memory coverage run | 1227 | 1 | 23 | 0 | 67.41 s; config failure passed on isolated rerun after removing inherited AI_PROCESSING_MODE |

The final grouped QA run supersedes initial/partial QA rounds for suite counts. Do not add overlapping runs or interpret live check counts as pytest items. The restricted PostgreSQL subset remains unresolved: cleanup failed on DELETE field_corrections; direct repositories lacked tenant context in several cases, and durable processing contracts differed. These are fixture/contract hypotheses, not a blanket dismissal of all failures.

### Independent regression by suite

| Suite | Passed | Failed | Skipped | Total |
|---|---:|---:|---:|---:|
| AI | 8 | 2 | 2 | 12 |
| Analytics | 16 | 3 | 0 | 19 |
| Approval | 9 | 7 | 0 | 16 |
| Audit | 15 | 3 | 1 | 19 |
| Auth | 7 | 5 | 0 | 12 |
| Copilot | 65 | 4 | 0 | 69 |
| Intelligence | 24 | 1 | 3 | 28 |
| Management | 11 | 2 | 0 | 13 |
| Notifications | 6 | 4 | 9 | 19 |
| Processing | 0 | 0 | 5 | 5 |
| Security | 23 | 6 | 0 | 29 |
| **Total** | **184** | **37** | **20** | **241** |

### Live checks (separate from pytest totals)

- `/health` and `/ready` returned 200, persistent PostgreSQL ready. Owner registration, MFA challenge and verification, authenticated profile and sessions list succeeded. Refresh rotation and CSRF check passed after cookie-name compatibility update (`docflow_csrf`). Full negative MFA/session matrix not established.
- Independent tenant isolation: 21/21 checks passed (owner document access, exact file bytes, cross-company reads denied both directions, anonymous denied). No claim of universal isolation.
- Valid invoice worker test: three jobs SUCCEEDED on attempt 1, no last_error; all three documents PENDING_REVIEW. Extraction outcomes SUCCESS, SUCCESS, PARTIAL. Database persistence matches adapter output. Scoped worker with restricted login. Four earlier blank PDFs failed direct extraction as expected for those inputs; terminal retry/dead behavior not verified by that run.
- Three real extraction samples: 13/15 field matches (86.67% on these checks only), 3/3 usable outputs. English PDF and English scan 5/5 each; Arabic scan 3/5, missing number INV06316 and currency EGP. No overall AI accuracy or research-gate claim.
- Approval manager within limit (9999.99) passed with scoped real worker; unresolved HIGH anomaly approval failed policy check (see QA-DEF-003).

## Coverage

Memory-mode statement/line measurement: 8,299 covered / 12,061 total = **68.81%**, 3,762 uncovered. Required backend threshold ≥85% (gap 16.19 percentage points). Combined restricted PostgreSQL/backend/worker coverage has not been measured. This measurement cannot establish the required PostgreSQL coverage gate (master §6.12, §16). No final AI/frontend coverage measurement in this retest.

## Failure and skip disposition

See `defect-register.md` for observed defects and candidates, and `test-disposition.md` for all 37 failures and 20 skips. No skipped or blocked test counted as passing. Exclusive queue tests remain NOT RUN (need separate disposable DB and correct worker role); privileged audit tamper test remains NOT RUN (explicit safe opt-in and isolated DB required). Existing live worker checks are not substitutes for the skipped queue cases.

## Evidence index (local operator files; not included)

| Evidence | Local filename under Downloads |
|---|---|
| Database | `retest-database-full-results.txt`, `.xml` |
| Backend baseline | `retest-backend-memory-results.txt`, `.xml` |
| PostgreSQL subset | `retest-postgres-ocr-results.txt`, `.xml` |
| Tenant isolation | `retest-live-tenant-results.txt` |
| AI sample | `retest-real-extraction.txt` |
| Worker prepare | `retest-worker-prepare.txt` plus operator SQL output |
| Independent initial / later rounds | `retest-qa02-full.txt`, `.xml`; `retest-qa02-round2.txt`, `.xml`; rounds 3–4 interrupted/partial |
| Independent final | `qa02-final-retest/qa02_*_v2.txt` and corresponding `.xml` (11 suites) |
| Coverage | `retest-coverage.txt`, `retest-coverage.xml`, `retest-coverage-tests.xml`, `retest-coverage-html/` |
| Approval blocker | Operator SQL query and result recorded in defect register |

Raw logs are not bundled: one supplied pytest traceback contained a test access token. Review/redact JWTs, cookies, secrets, recovery codes and credentials before sharing; revoke exposed test sessions if active. Do not commit `.env`, raw logs, database exports or fixture backup files. Evidence index is a locator, not a claim files were inspected directly or uploaded to GitHub.

## Boundaries

No fresh staging/production smoke, CI pass, full browser matrix, accessibility, load/ZAP, UAT, final AI research reproduction, rehearsal or sign-off is established by this local retest. Existing draft deliverables are not treated as passing evidence. The product remains NO-GO. See `release-readiness.md` for outstanding gates and owner actions.
