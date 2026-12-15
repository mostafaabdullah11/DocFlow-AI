# DocFlow AI — Requirements baseline v2 (QA-02-A, H-06)

Version 2.0, 2026-12-15. The approved SRS (FR-01 … FR-30) is still not in the
repository. Following QA-02-A, the team adopts **this document**, i.e.
`requirements-checklist.md` plus the feature IDs F-01 … F-45 from the UGRF
assignment, as the requirement baseline. Sign-off is recorded in
`docs/requirements/baseline-signoff.md` (pending signatures). If the SRS is later
supplied, its FR IDs are added as a column in `traceability.md` and the F-IDs stay valid.

Sub-requirement IDs are `F-xx.y`. Each one is testable. *Verification* names the
proving suite; results are in `traceability.md` (v2).

## AI and intelligence

| ID | Requirement | Verification |
|---|---|---|
| F-01.1 | Header fields on held-out English documents ≥ 95 % accurate | AI eval RQ1 (`ai-eval/results/final/rq1_extraction.json`) |
| F-01.2 | Calibrated confidence: ECE ≤ 0.05; ≤ 1 % wrong values at confidence ≥ 0.80 | RQ2 |
| F-01.3 | No regression on D0 (header 100 %, row F1 ≥ 94.4 %) | `ai-eval/d0_gate.py`, `ai/tests` |
| F-02.1 | Arabic and bilingual documents extracted; Arabic held-out ≥ 85 % | RQ1 Arabic group, `ai/tests/test_arabic_ocr*.py` |
| F-02.2 | Arabic text displayed right-to-left with correct digits | `frontend` RTL tests, `ai/tests/test_intel_core.py` |
| F-03.1 | Every extracted value carries evidence (page, box) when present in the document | RQ3 evidence rate |
| F-03.2 | Evidence boxes overlap the true region (IoU ≥ 0.5 for ≥ 90 %) | RQ3 IoU |
| F-03.3 | Reviewer sees the evidence highlighted on the page with a reason text | `frontend/src/components/workspace/ExtractionEvidencePanel` tests, `reasonCodes.test.ts` |
| F-04.1 | Copilot answers EN and AR questions; intent accuracy ≥ 90 % on an independent held-out set | `docs/testing/ai-verification.md` (D8) |
| F-04.2 | Copilot is read-only, tenant-scoped, permission-aware and rate-limited | `backend/tests/test_live_copilot_api.py`, `tests/security/test_input_safety.py` |
| F-04.3 | Answers cite their source rows; no invented numbers | `ai/tests/test_intel_mail_copilot.py::test_answers_are_grounded_no_invented_numbers` |
| F-05.1 | Anomaly F1 ≥ 0.80 with clean false-positive rate ≤ 5 % | RQ4 |
| F-05.2 | High risk blocks approval until reviewed | `backend/tests/test_business_completion.py::test_high_risk_blocks_approval_until_reviewed` |
| F-06.1 | Duplicate recall ≥ 0.90 at precision ≥ 0.90 (incl. re-scans) | RQ5 |
| F-06.2 | Duplicates resolved with a note, side-by-side | `tests/e2e/test_duplicate_workflow.spec.ts`, `tests/integration/test_business_workflow.py` |
| F-07.1 | Forecast method never worse than the baseline | RQ7 |
| F-07.2 | Minimum history enforced; insufficient data reported | `test_business_completion.py::test_forecast_minimum_history_and_negative_months` |
| F-08.1 | PO suggestion top-1 ≥ 90 %, top-3 ≥ 98 % | RQ6 |
| F-08.2 | Suggestions never post a match without a human decision | `database/tests/test_final_integrity_v2.py::test_ai_candidates_never_create_decisions_or_postings` |

## Security and management

| ID | Requirement | Verification |
|---|---|---|
| F-09.1 | Owner/Admin/Manager/Employee permission matrix enforced on every endpoint | `tests/security/test_rbac_matrix.py` + `rbac_matrix.json`, `test_rbac_behaviour.py` |
| F-09.2 | Denied actions are audited | `test_rbac_behaviour.py` (DENIED audit row) |
| F-10.1 | Admins invite, deactivate and change roles; ownership transfer only by the Owner | `backend/tests/test_be02e_*.py`, `test_rbac_behaviour.py` |
| F-10.2 | First login forces a password change | `backend/tests/test_be02e_accounts.py` |
| F-11.1 | Profile, theme and notification preferences persist per user | `database/tests/test_user_profile_security_v2.py`, frontend settings tests |
| F-12.1 | TOTP enrolment and 2-step login; privileged roles must use 2FA | `tests/security/test_sessions_mfa.py`, `backend/tests/test_mfa_service.py` |
| F-12.2 | Recovery codes are single-use | `test_sessions_mfa.py` |
| F-12.3 | TOTP step replay refused; challenge burned after 5 wrong codes | `test_sessions_mfa.py` |
| F-13.1 | Refresh-token rotation; reuse revokes the family and is audited | `test_sessions_mfa.py` |
| F-13.2 | Session list, single revoke and logout-all | `test_sessions_mfa.py`, `database/tests/test_user_sessions_v2.py` |
| F-13.3 | Account lockout after repeated failures, audited | `test_sessions_mfa.py`, `tests/security/test_api_security.py` |
| F-14.1 | Audit log is append-only and hash-chained; verification detects tampering | `tests/integration/test_audit_and_jobs.py` |
| F-14.2 | Audit export (CSV) is safe against formula injection | `tests/security/test_input_safety.py` |
| F-15.1 | Approval limits, two-level approval, separation of duties, reason codes | `tests/integration/test_approval_v2.py`, `backend/tests/test_live_approval_api.py` |
| F-15.2 | Stale revision or progress is a conflict | `test_approval_v2.py::test_stale_revision_and_stale_progress_are_conflicts` |
| F-15.3 | Rejection requires a 10–500 character reason; reopen supported | `test_approval_v2.py` |
| F-16.1 | Row-level security isolates every tenant table (FORCE RLS) | `database/tests/test_company_isolation.py`, `test_final_integrity_v2.py` |
| F-16.2 | No API path returns another company's data | `tests/security/test_isolation_v2.py`, `tests/e2e/test_company_isolation.spec.ts` |

## Frontend and business

| ID | Requirement | Verification |
|---|---|---|
| F-17.1 | Lint 0 errors, type check 0 errors, build succeeds, initial JS ≤ 350 KB gzip | `docs/frontend/quality.md` |
| F-17.2 | Dark mode on main pages; accessibility 0 serious/critical (axe) | frontend tests (theme); axe run NOT RUN |
| F-18.1 | Dashboards and analytics read reconciled database views | `database/tests/test_analytics_views_v2.py`, `test_dashboard.py` |
| F-18.2 | Reports export CSV and XLSX | `tests/integration/test_business_workflow.py` |
| F-19.1 | In-app notifications with preferences, deduplicated | `backend/tests/test_business_completion.py::test_notifications_preferences_and_security`, `test_risk_alerts_are_deduplicated` |
| F-20.1 | Archive/restore, comments, timeline, bulk reprocess | `test_rbac_behaviour.py`, `test_business_completion.py::test_work_queue_comments_and_bulk` |
| F-21.1 | Durable job queue: lease, retry with backoff, DEAD after max attempts | `database/tests/test_final_integrity_v2.py` (job tests), `tests/integration/test_audit_and_jobs.py` |
| F-21.2 | Queue state observable by monitoring without bypassing RLS for content | `database/tests/test_monitoring_queue_stats.py` |
| F-22.1 | Deterministic demo dataset (2 companies, 400 invoices, 120 POs) and perf dataset | `database/tests/test_demo_seed.py` |

## DevOps and quality

| ID | Requirement | Verification |
|---|---|---|
| F-23.1 | Production on HTTPS with continuous deployment and rollback | `docs/devops/release.md` — VM proof pending |
| F-24.1 | Host, container, DB, app and availability metrics with alert delivery | `devops/monitoring/*.production.*`, `docs/devops/monitoring.md` — VM proof pending |
| F-25.1 | Scheduled, encrypted, off-site backups; restore drilled; freshness alerted | `docs/devops/backup-recovery.md`, `alerts.production.yml` (BackupTooOld) |
| F-26.1 | Threat model and ASVS checklist maintained; 0 open Critical/High | `docs/security/threat-model.md`, `asvs-checklist.md` |
| F-26.2 | Security headers, hardened containers, dependency and secret scanning | `docs/devops/security-hardening.md`; scans are CI tasks |
| F-27.1 | p95 API latency targets met under representative load | `docs/testing/performance-report.md` (local baseline; k6 NOT RUN) |
| F-28.1 | All suites pass; E2E scenarios E2E-01 … E2E-22 automated | `docs/testing/test-report.md` v2 |
| F-29.1 | UAT with ≥ 6 participants: success ≥ 85 %, SUS ≥ 70 | `docs/testing/uat-results.md` v2 (NOT RUN) |
| F-30.1 | UGRF abstract, paper, poster, slides, Q&A, evidence pack, demo script and three rehearsals | `docs/ugrf/` |

## Expansion F-31 … F-45

Sub-requirements and proofs for F-31 … F-45 are in `email-to-order-traceability.md`,
`provider-contract-report.md` and `reconciliation-invariants.md` (invariants I-1 … I-15
serve as F-37.x / F-39.x / F-45.x).
