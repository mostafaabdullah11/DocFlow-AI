# DocFlow AI — Requirements Traceability Matrix (v2, QA-02-A)

Execution date: 2026-12-15. Requirements: `requirements-v2.md` (F-01 … F-30 with
F-xx.y sub-requirements) and, for F-31 … F-45, `email-to-order-traceability.md`.
The SRS is no longer a blocker: the baseline is adopted under QA-02-A (sign-off
pending in `docs/requirements/baseline-signoff.md`). Defect IDs refer to the
defect log in `test-report.md` (v2).

Result values: **Verified** (automated proof passes), **Verified (component)**
(unit/component proof only; browser E2E missing), **Partly verified** (some
sub-requirements open), **Not verified** (needs a human, external or
infrastructure activity that has not happened).

| Req | Sub-requirements | Proof (suite → tests) | Latest result (2026-12-15) | Defects | Result |
|---|---|---|---|---|---|
| F-01 | .1 .2 .3 | AI eval RQ1/RQ2 + `ai/tests` | EN header 97.0 %; ECE 0.035, 0/260 high-confidence errors; D0 100 %; reproduction identical | — | Verified |
| F-02 | .1 .2 | RQ1 Arabic, `ai/tests/test_arabic_ocr*.py` | Arabic 60.9 % (text PDFs 98.9 %, scans 34.6 %) — gate 85 % not met | DEF2-01 | Partly verified |
| F-03 | .1 .2 .3 | RQ3, `ExtractionEvidencePanel`, `reasonCodes.test.ts` | evidence 100 %, IoU ≥ 0.5 95.2 %; reason texts for all 44 codes | — | Verified (user study NOT RUN, see F-29) |
| F-04 | .1 .2 .3 | D8 independent set, `test_live_copilot_api.py`, `test_input_safety.py` | D8 intent gate 0.95 (EN 0.96, AR 0.94); read-only, rate limit 30/min, grounded answers (unit); D8 answer/citation check open | DEF2-04 | Partly verified |
| F-05 | .1 .2 | RQ4, `test_business_completion.py` | F1 0.933, clean FPR 1.95 %; high risk blocks approval | — | Verified |
| F-06 | .1 .2 | RQ5, E2E duplicate spec, QA business workflow | recall 0.990, precision 1.0 | — | Verified |
| F-07 | .1 .2 | RQ7, `test_business_completion.py` | worse than baseline on 0/30 series | — | Verified |
| F-08 | .1 .2 | RQ6, `test_final_integrity_v2.py` | top-1 98.9 %, top-3 100 %; no automatic posting | — | Verified |
| F-09 | .1 .2 | `tests/security/test_rbac_matrix.py`, `test_rbac_behaviour.py`, `backend/tests/test_permission_matrix.py` | all pass | DEF2-02 | Verified |
| F-10 | .1 .2 | `backend/tests/test_be02e_*.py`, `test_auth_api.py`, `test_rbac_behaviour.py` | all pass | — | Verified |
| F-11 | .1 | `database/tests/test_user_profile_security_v2.py`, frontend settings tests | all pass | — | Verified (component) |
| F-12 | .1 .2 .3 | `tests/security/test_sessions_mfa.py` (incl. recovery code single-use), `backend/tests/test_mfa_service.py` | all pass | — | Verified |
| F-13 | .1 .2 .3 | `test_sessions_mfa.py`, `database/tests/test_user_sessions_v2.py`, `test_api_security.py` | all pass | — | Verified |
| F-14 | .1 .2 | `tests/integration/test_audit_and_jobs.py`, `test_input_safety.py`, `backend/tests/test_live_audit.py` | tamper detected at the first broken row; CSV safe | — | Verified |
| F-15 | .1 .2 .3 | `tests/integration/test_approval_v2.py`, `backend/tests/test_live_approval_api.py` | all six reason codes exercised | — | Verified |
| F-16 | .1 .2 | `database/tests/test_company_isolation.py`, `tests/security/test_isolation_v2.py`, E2E isolation spec | all pass | — | Verified |
| F-17 | .1 .2 | `docs/frontend/quality.md`, 446 frontend tests | lint 0, tsc 0, initial JS 213.5 KB gzip; axe NOT RUN | DEF2-05, DEF2-08 | Partly verified |
| F-18 | .1 .2 | `database/tests/test_analytics_views_v2.py`, `test_dashboard.py`, QA export tests | all pass | — | Verified |
| F-19 | .1 | `backend/tests/test_business_completion.py` | all pass | — | Verified |
| F-20 | .1 | `test_rbac_behaviour.py`, `test_business_completion.py` | all pass | — | Verified |
| F-21 | .1 .2 | `database/tests/test_final_integrity_v2.py`, `test_monitoring_queue_stats.py`, `test_audit_and_jobs.py` | all pass | — | Verified |
| F-22 | .1 | `database/tests/test_demo_seed.py` | pass | — | Verified |
| F-23 | .1 | `docs/devops/release.md` | no VM available | — | Not verified |
| F-24 | .1 | `devops/monitoring/*.production.*` (parsed and structure-checked) | configured; delivery not proven (no Docker/VM here) | DEF2-03 | Not verified |
| F-25 | .1 | `docs/devops/backup-recovery.md`, backup freshness metric + alerts | local restore drill passed earlier (OPS-02-E); off-site schedule not proven | — | Partly verified |
| F-26 | .1 .2 | threat model, ASVS (26 Pass, 9 review, 3 pending, 1 gap), security suites | 0 open Critical/High; ZAP and dependency audits NOT RUN | DEF2-02, DEF2-06, DEF2-07 | Partly verified |
| F-27 | .1 | `docs/testing/performance-report.md` | local p95 36–75 ms; k6 NOT RUN | DEF2-03 | Partly verified |
| F-28 | .1 | `test-report.md` v2 | all automated suites pass; E2E-06 … E2E-22 not automated | — | Partly verified |
| F-29 | .1 | `uat-results.md` v2 | kit ready; sessions NOT RUN | — | Not verified |
| F-30 | .1 | `docs/ugrf/` | documents drafted; rehearsals NOT RUN | — | Partly verified |
| F-31 … F-45 | see `email-to-order-traceability.md` | | F-31, F-35 mock-verified (live access pending); F-40 component only; F-44 partial; the other 11 verified | — | see linked file |

---

# v1 (QA-01, 2026-12-04) — history

Execution date: 2026-12-04. Requirement IDs are the functional areas defined
in [requirements-checklist.md](requirements-checklist.md).

> **SRS mapping BLOCKED:** the approved SRS defining FR-01 … FR-30 is not in the
> repository, so the `FR` column cannot be filled without inventing
> requirement text. When the SRS is provided, add the FR IDs to the first
> column; the test mapping below stays valid.

| Requirement | FR (SRS) | Description | Test cases | Execution | Defects | Result |
|---|---|---|---|---|---|---|
| REQ-AUTH-1 | blocked | Company registration with admin | TC-AUTH-01..03, TC-E2E-01 | 4/4 passed | — | Verified |
| REQ-AUTH-2 | blocked | Login, 8-hour JWT, inactive users rejected | TC-AUTH-04, 05, 08, TC-SEC-01..04 | 7/7 passed | — | Verified |
| REQ-AUTH-3 | blocked | Admin/employee roles | TC-AUTH-06, 07, TC-SEC-05 | 3/3 passed | — | Verified |
| REQ-ISO-1 | blocked | Company data isolation | TC-ISO-01..03, TC-DUP-04, TC-MATCH-04, TC-EXP-04, TC-E2E-05 | 7/7 passed | — | Verified |
| REQ-UP-1 | blocked | Upload PDF/JPG/PNG for INVOICE/PO | TC-UP-01, 02, 04, TC-SEC-08 (10 pages accepted) | 4/4 passed | — | Verified |
| REQ-UP-2 | blocked | Reject invalid/oversized/malicious uploads | TC-SEC-06 (×5), 07, 08, 09 | 8/8 passed | — | Verified |
| REQ-AI-1 | blocked | PDF text and OCR extraction with confidence | TC-UP-01, 03, TC-DOC-02, AI suite (926 passed) | passed | — | Verified on synthetic documents only |
| REQ-AI-2 | blocked | Failed extraction handled, manual entry | TC-PROC-02, TC-APP-07, TC-E2E-04 | 3/3 passed | — | Verified |
| REQ-PROC-1 | blocked | Status polling and reprocessing | TC-PROC-01 | 1/1 passed | — | Verified |
| REQ-VAL-1 | blocked | Financial validation R1–R6 | TC-VAL-01..07, TC-DASH-02, TC-E2E-01 | 9/9 passed | — | Verified |
| REQ-VAL-2 | blocked | Acknowledgement of errors | TC-VAL-08, TC-APP-05 | 2/2 passed | — | Verified |
| REQ-DUP-1 | blocked | Duplicate detection | TC-DUP-01..03, TC-E2E-02 | 4/4 passed | — | Verified |
| REQ-DUP-2 | blocked | Duplicate decision workflow | TC-DUP-05, 06, TC-E2E-02 | 3/3 passed | — | Verified |
| REQ-MATCH-1 | blocked | Invoice–PO matching | TC-MATCH-01..03, TC-E2E-03 | 4/4 passed | — | Verified |
| REQ-REV-1 | blocked | Review and approval rules | TC-APP-01..06, TC-E2E-01, TC-E2E-04 | 8/8 passed | — | Verified |
| REQ-REV-2 | blocked | Optimistic concurrency | TC-APP-08 | 1/1 passed | — | Verified |
| REQ-DOC-1 | blocked | Search, filters, pagination | TC-DOC-01 | 1/1 passed | — | Verified |
| REQ-EXP-1 | blocked | CSV/XLSX export | TC-EXP-01..05, TC-E2E-01 | 6/6 passed | DEF-04 (fixed) | Verified |
| REQ-DASH-1 | blocked | Dashboard statistics | TC-DASH-01, 02, TC-ISO-03 | 3/3 passed | — | Verified |
| NFR-SEC-1/2 | blocked | Authentication security, input handling | TC-SEC-01..13 | passed | — | Verified |
| NFR-PRIV-1 | blocked | No external AI calls by default | AI suite network guard | passed | — | Verified |
| NFR-OPS-1 | blocked | Health, smoke, backup/restore | TC-OPS-01..04 | 4/4 passed | — | Verified locally |
| NFR-OPS-2 | blocked | Docker stack, production deployment | TC-OPS-05, 06 | not run / blocked | — | **Not verified** |
| NFR-USE-1 | blocked | Usability (UAT) | UAT session | not run | — | **Not verified** |

Defect IDs refer to the defect list in [test-report.md](test-report.md).
