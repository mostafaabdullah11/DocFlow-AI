# UGRF task completion report (M1–M6, QA-02 focus)

Date: 2026-12-15 · Branch `dev` (base `c9a154f`) · All changes are local and uncommitted.
Version control is left to the team: no commits, pushes, deployments or uploads were made.

## 1. What was checked

Each of the six final assignments (DB-02, AI-02, BE-02, FE-02, OPS-02, QA-02) was compared
with the repository: code, tests, documents, and the acceptance checklist in §20 of the
assignment. Where something was missing and could be completed on a local machine, it was
implemented and tested. Where it needs people, external accounts or infrastructure, it is
marked **NOT RUN**, with a prepared kit; no result was invented.

## 2. Audit findings per member

| Member | Finding at the start | Action in this pass |
|---|---|---|
| M1 — Database (DB-02) | Complete and tested (140 DB tests). Monitoring had no safe way to read queue and login health under FORCE RLS. Database docs are consolidated in `database/README.md`, so they are not missing. | Added migration `141_monitoring_queue_stats.sql` (additive; up→down→up verified) and 3 tests; updated `database/README.md` and `docs/database/README.md` |
| M2 — AI (AI-02) | Complete; RQ8 could not be verified because the independent copilot set (an M4/M6 duty) did not exist | Wrote the independent D8 set (100 EN/AR questions, hashed); gate PASS 0.95; full reproduction identical; added an update note to the AI evaluation report |
| M3 — Backend (BE-02) | Complete; no production OpenAPI export; no API-level test for recovery-code single use | Added `backend/scripts/export_openapi.py`, `docs/openapi.production.json` and a contract test; added the recovery-code test |
| M4 — Frontend (FE-02) | Evidence panel showed raw reason codes; no measured quality report | Added `reasonCodes.ts` (all 44 codes) and 5 tests, wired into `ExtractionEvidencePanel`; wrote `docs/frontend/quality.md` with measured lint/type/build/bundle numbers |
| M5 — DevOps (OPS-02) | Monitoring was a blackbox starter only; several required documents were missing | Production monitoring overlay, Prometheus/Alertmanager/blackbox/exporter configs, 6 Grafana dashboards, 11 alerts, backup-freshness metric in the backup script; `monitoring.md`, `connectors.md`, `security-hardening.md`, `images.md`, `release.md`; secrets inventory (+7 rows); `remaining-gates.md` updated |
| **M6 — QA (QA-02)** | **Essentially not started for v2:** only the QA-01 suites (49 integration, 20 security, 5 E2E) and v1 documents existed. None of QA-02-A … QA-02-U had been done. | Implemented as listed in §3 |

## 3. QA-02 work completed

| Sub-task | Delivered | Result |
|---|---|---|
| A Requirements baseline | `docs/testing/requirements-v2.md` (F-xx.y IDs); `docs/requirements/baseline-signoff.md` (unsigned); `traceability.md` v2 with no blocked rows | done; signatures pending |
| B Test plan, environment | `test-plan.md` v2 (levels, environments, gates from §6.12, severity, regression); `test-environment.md` v2 | done |
| C Integration expansion | `tests/integration/test_approval_v2.py`, `test_audit_and_jobs.py` | pass |
| D Security and isolation | `tests/security/test_rbac_matrix.py` + `rbac_matrix.json`, `test_rbac_behaviour.py`, `test_sessions_mfa.py`, `test_isolation_v2.py`, `test_input_safety.py` | pass |
| E Threat model | `docs/security/threat-model.md` (STRIDE T1–T20, residual risks), `asvs-checklist.md` | done; ZAP NOT RUN |
| F Performance | `tests/performance/` k6 scripts (mixed read, upload burst, soak) and `local_baseline.py`; `performance-report.md` | local baseline measured; k6 NOT RUN (not installed, no staging) |
| G E2E / accessibility | — | **NOT RUN**: E2E-06 … E2E-22 not automated (no composed stack here) |
| H UAT + explainability | `uat-results.md` v2 kit (Latin square, SUS), `docs/research/usability-study.md` | NOT RUN (needs ≥ 6 participants) |
| I AI verification | `docs/testing/ai-verification.md`; independent D8 set; 30-prediction hand-review sheet | reproduction identical; D8 PASS; hand review NOT RUN |
| J Research package | `docs/ugrf/abstract.md` (231 words), `paper.md` draft, `qa-preparation.md` (30 Q&A), `evidence-pack.md` | drafts; poster/slides not started |
| K Demo | `docs/ugrf/demo-script.md` (storyline, accounts, fallback ladder) | rehearsals NOT RUN |
| L Defects, reports | `test-report.md` v2 (defect log DEF2-01 … DEF2-11), `release-readiness.md` v2, `final-acceptance.md` | done |
| M Provider contracts | `tests/integration/test_mail_ingestion_scale_qa02.py` (1,000 messages / 100 threads, crash, restart, 429 retry, replay, incremental, isolation, disconnect); `provider-contract-report.md` | pass (simulated) |
| N Untrusted data | `test_input_safety.py` (prompt injection, formulas, XSS); existing extended-source tests cited | pass |
| O ETA read-only | `tests/integration/test_eta_readonly_qa02.py` (36 tests: no write path, URL allow-list, window, pagination, duplicates, cancel/reject/credit, tax-ID mismatch, *Valid* never pays) | pass |
| P Hybrid matching | RQ11 verified by reproduction; cited in traceability | pass |
| Q Ledger invariants | `database/tests/test_ledger_properties_qa02.py` (22 tests, 20 seeded property sequences, independent raw recomputation); `reconciliation-invariants.md` | pass |
| R Lifecycles / alerts | existing DB/backend tests mapped in `email-to-order-traceability.md` | pass |
| S Browser + UAT for orders | `ugrf-expanded-uat.md` (session kit) | NOT RUN |
| T Source security | covered by C/D/M/O suites + threat model T12/T17/T18 | pass |
| U Research acceptance | `email-to-order-traceability.md`, `external-access-readiness.md` | RQ10/11/12/14 measured; RQ13 NOT RUN |

## 4. Measured results (2026-12-15)

| Suite | Result |
|---|---|
| Database (`database/tests`) | 165 passed |
| AI (`ai/tests`) | 1,193 passed, 10 skipped (6 need the Tesseract `ara` pack, 3 live Gemini tests off by design, 1 documented case); 0 outbound network attempts |
| Backend (`backend/tests`, with the test database) | 1,251 passed, 0 skipped |
| QA (`tests/integration`, `tests/security`, `tests/contract`) | 166 passed (one setup error caused by the laptop sleeping 15:07–19:21 passed on immediate rerun) |
| Frontend (`vitest`) | 446 passed; lint 0, tsc 0, build OK; initial JS 213.5 KB gzip |
| Backend coverage | 73 % lines (target 85 %) |
| AI reproduction | identical on 13 result files; D8 0.95 (EN 0.96, AR 0.94) |
| Secret scan (gitleaks 8.30.1, offline, working tree) | 0 real secrets; 3 false positives in test fixtures |

Every database run used a disposable PostgreSQL 18.6 cluster (`docflow_qa2_test`). No real
or production database was touched.

## 5. Open items and blockers

| Item | Why open | Owner |
|---|---|---|
| Staging/production VM, HTTPS, CD, rollback, monitoring delivery, off-site backups | no VM; Docker not installed on this machine | M5 |
| ZAP, Trivy, pip-audit, npm audit, git-history secret scan | need staging/CI (dependency audits would contact external services) | M5/M6 |
| k6 load, burst, soak | k6 not installed; needs staging | M5/M6 |
| E2E-06 … E2E-22, cross-browser, axe, Lighthouse | need a composed stack | M6/M4 |
| UAT, usability study, expanded UAT, AI hand review, demo rehearsals | need people | M6, all |
| Live/sandbox Gmail, Microsoft 365, IMAP, ETA | no authorised accounts (EXTERNAL_ACCESS_PENDING) | M3/M5 |
| Arabic OCR pack in images; RQ1 Arabic below gate | runtime image lacks `ara` | M5/M2 |
| Backend coverage 73 % < 85 %; frontend coverage tool missing | more tests needed; `@vitest/coverage-v8` not installed (no installs made) | M3/M4 |
| ASVS 2.1.7 breached-password check; 422-before-403 (R1); no latency histogram | backend changes | M3 |
| CODEOWNERS, branch protection, Issues/board | GitHub settings; outside this local pass | M5/M6 |
| PostgreSQL 16 compatibility run | no PostgreSQL 16 server available: **pending**, not passed | M1 |
| Baseline and final-acceptance signatures | need each member | all |

Release recommendation (QA): **NO-GO for `v1.0.0`** until the items above are closed;
**conditional GO for the UGRF demo** on the offline kit after three rehearsals, with every
connector presented as simulated (`docs/testing/release-readiness.md` v2).

## 6. Files

**New:** `database/migrations/141_monitoring_queue_stats.sql`;
`database/tests/test_monitoring_queue_stats.py`, `test_ledger_properties_qa02.py`;
`tests/integration/test_approval_v2.py`, `test_audit_and_jobs.py`, `test_eta_readonly_qa02.py`,
`test_mail_ingestion_scale_qa02.py`; `tests/security/test_rbac_matrix.py`, `rbac_matrix.json`,
`test_rbac_behaviour.py`, `test_sessions_mfa.py`, `test_isolation_v2.py`, `test_input_safety.py`;
`tests/contract/`; `tests/performance/`; `backend/scripts/export_openapi.py`;
`docs/openapi.production.json`; `frontend/src/utils/reasonCodes.ts` + test;
`ai-eval/datasets/D8_independent/`; `devops/monitoring/*.production.yml`,
`compose.monitoring.production.yaml`, `postgres-exporter-queries.yml`, `probe-targets.example.yml`,
`grafana/`; `docs/security/`; `docs/devops/monitoring.md`, `connectors.md`, `security-hardening.md`,
`images.md`, `release.md`; `docs/frontend/quality.md`; `docs/testing/ai-verification.md`,
`performance-report.md`, `reconciliation-invariants.md`, `provider-contract-report.md`,
`external-access-readiness.md`, `email-to-order-traceability.md`, `ugrf-expanded-uat.md`,
`requirements-v2.md`, `final-acceptance.md`; `docs/requirements/baseline-signoff.md`;
`docs/research/usability-study.md`; `docs/ugrf/abstract.md`, `paper.md`, `qa-preparation.md`,
`evidence-pack.md`, `demo-script.md`; this report.

**Modified:** `frontend/src/components/workspace/ExtractionEvidencePanel.tsx`;
`devops/scripts/run-encrypted-backup-scheduled.sh` (optional backup-freshness metric);
`database/README.md`; `docs/database/README.md`; `docs/devops/secrets-inventory.md`,
`remaining-gates.md`; `docs/research/ai-evaluation-report.md` (RQ8 update note);
`docs/testing/test-plan.md`, `test-environment.md`, `test-report.md`, `traceability.md`,
`release-readiness.md`, `uat-results.md` (v2 sections prepended; v1 kept below as history).

No existing migration was rewritten, no test was weakened or removed, and no evaluation
results in `ai-eval/results/` were overwritten.
