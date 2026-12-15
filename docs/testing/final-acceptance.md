# Final project acceptance checklist (assignment §20)

Maintained by M6. State on **2026-12-15**. All six members sign at IM5 (§Sign-off).
Status values: **Met** (evidence linked), **Partial** (some evidence, gap named),
**Not met** (measured below target), **NOT RUN** (activity has not happened).
A box is ticked only when the status is *Met*.

## A. AI and intelligence

| Item | Status | Evidence / gap |
|---|---|---|
| F-01 ranker + calibration, ablation, no D0 regression | Met | `docs/research/ai-evaluation-report.md` RQ1/RQ2; reproduction `docs/testing/ai-verification.md` |
| F-02 Arabic end to end; `ara` in all images | Not met | AR overall 60.9 %; `ara` pack missing (DEF2-01) |
| F-03 evidence or `NO_EVIDENCE`; highlighting in UI | Met | RQ3; `ExtractionEvidencePanel`, `reasonCodes.test.ts` |
| F-04 copilot 13 intents EN/AR, citations, permissions | Partial | D8 intent 0.95; answer/citation check on D8 open (DEF2-04) |
| F-05 anomalies A1–A8, HIGH escalates | Met | RQ4; `test_business_completion.py` |
| F-06 duplicate kinds with explanations | Met | RQ5; E2E duplicate spec (2026-12-04) |
| F-07 spend + forecast with interval, insufficient data | Met | RQ7; `test_forecast_minimum_history_and_negative_months` |
| F-08 ranked PO suggestions, supplier insights | Met | RQ6; `test_final_integrity_v2.py` |

## B. Security and management

| Item | Status | Evidence / gap |
|---|---|---|
| F-09 roles, matrix test green, UI reflects | Met | `tests/security/test_rbac_matrix.py`, `test_rbac_behaviour.py` (R1/DEF2-02 Low open) |
| F-10 employee + company management | Met | `backend/tests/test_be02e_*.py`, `test_rbac_behaviour.py` |
| F-11 profiles and settings | Met | `database/tests/test_user_profile_security_v2.py`, frontend tests |
| F-12 TOTP + recovery codes, enforced for Owner/Admin | Met | `tests/security/test_sessions_mfa.py` (incl. single-use recovery) |
| F-13 tokens, rotation, reuse, sessions, lockout, CSRF, rate limits | Partial | app level Met (`test_sessions_mfa.py`); proxy rate limits need the VM |
| F-14 audit append-only, hash chain, viewer, export | Met | `tests/integration/test_audit_and_jobs.py`, `test_input_safety.py` |
| F-15 approval policy | Met | `tests/integration/test_approval_v2.py` |
| F-16 RLS, `docflow_app`, DB-level cross-tenant failure | Met | `database/tests/test_company_isolation.py`, `tests/security/test_isolation_v2.py` |

## C. Frontend and business

| Item | Status | Evidence / gap |
|---|---|---|
| F-17 design system, themes, responsive, WCAG AA | Partial | `docs/frontend/quality.md`; axe/Lighthouse NOT RUN |
| F-18 dashboards, six reports, CSV/XLSX | Met | `database/tests/test_analytics_views_v2.py`, QA export tests |
| F-19 notifications N1–N10 | Met | `backend/tests/test_business_completion.py` |
| F-20 filters, bulk, archive, comments, timeline | Met | `test_business_completion.py`, `test_rbac_behaviour.py` |
| F-21 durable queue, no job lost on restart | Met | `test_final_integrity_v2.py` job tests; `test_mail_ingestion_scale_qa02.py` (restart) |
| F-22 analytics views, demo + perf datasets, demo-reset < 2 min | Partial | `test_demo_seed.py`; reset timing not measured |

## D. Integration

| Item | Status | Evidence / gap |
|---|---|---|
| Handoffs H-01…H-20 confirmed | NOT RUN | receivers' confirmations not recorded |
| Gates IM1–IM5 | Partial | IM3-level suites green; IM4/IM5 need E2E, staging, UAT |
| AI contract v2, OpenAPI drift, migration rebuild | Met | `tests/contract/test_openapi_production.py`; `database/tests/test_migrations.py`; migration 141 up→down→up |
| No mocks in production configuration | Partial | defaults reviewed in `docs/devops/release.md`; verify on the VM |
| Carry-over items 1–14 closed | Partial | item 8 (traceability) closed via baseline adoption; item 9 (UAT) open |

## E. Security

| Item | Status | Evidence / gap |
|---|---|---|
| Threat model + ASVS L1; every High mitigated | Partial | `docs/security/`; ASVS 2.1.7 Gap (DEF2-07, Medium) |
| ZAP 0 High | NOT RUN | needs staging |
| Trivy, pip-audit, npm audit, gitleaks | Partial | gitleaks (offline, working tree): clean except 3 test-fixture false positives; Trivy/pip-audit/npm audit and history scan are CI tasks |
| TLS ≥ A, headers, ports, `/metrics` not public | Partial | config in `docs/devops/security-hardening.md`; `/metrics` token-protected (404 without token); public check needs the VM |
| No secrets in repo; inventory + rotation | Partial | `docs/devops/secrets-inventory.md` updated; working-tree gitleaks scan clean; git-history scan in CI |
| Logs/audit free of secrets and content | Met | `tests/security/test_input_safety.py`, structured-log tests in `backend/tests/test_observability.py` |

## F. Testing and quality

| Item | Status | Evidence / gap |
|---|---|---|
| All suites green | Partial | DB 165, AI 1,193 (+10 skips), backend 1,251, QA 166, frontend 446 all pass (`test-report.md` v2); E2E/accessibility/infrastructure NOT RUN this cycle |
| Coverage gates | Not met | backend 73 % (DEF2-09); frontend not measured (DEF2-08) |
| Performance targets on production-sized env | NOT RUN | local baseline only (`performance-report.md`) |
| Cross-browser subset | NOT RUN | — |
| Traceability 100 %, no blocked rows | Met | `traceability.md` v2, `email-to-order-traceability.md` |
| 0 open Critical/High | Met | defect log in `test-report.md` v2 |
| UAT ≥ 6, success ≥ 85 %, SUS ≥ 70 | NOT RUN | kit in `uat-results.md` v2 |

## G. Deployment and operations

| Item | Status | Evidence / gap |
|---|---|---|
| Production + staging over HTTPS, CD from tag | NOT RUN | no VM (`docs/devops/remaining-gates.md` B/C) |
| Post-deploy smoke, rollback verified | NOT RUN | — |
| Monitoring live, alerts tested | Partial | production config + 6 dashboards + 11 alerts in `devops/monitoring/`; delivery NOT RUN |
| Nightly encrypted off-site backups, restore, DR | Partial | local restore drill; backup freshness metric and alerts added; off-site schedule NOT RUN |
| Branch protection, workflows green | NOT RUN | GitHub settings out of scope for this local pass |
| OBS-01 resolved; `devops/tests` in CI | NOT RUN | needs Docker |
| Runbooks usable by another member | Partial | `docs/devops/release.md`, `monitoring.md`, `connectors.md` written; walkthrough by a second member NOT RUN |

## H. Documentation and UML

| Item | Status | Evidence / gap |
|---|---|---|
| READMEs current | Partial | `database/README.md` updated to migration 141; others not re-reviewed |
| `docs/api.md` + OpenAPI cover every endpoint | Met | `docs/openapi.production.json` (156 paths, 170 operations) + contract test |
| Database docs | Met | `database/README.md` (ERD, mapping, RLS, migrations, H.6) |
| AI docs | Met | `docs/ai/`, `docs/research/` |
| Backend/frontend/DevOps docs | Partial | DevOps docs added this cycle; `docs/deployment.md` still depends on the VM |
| UML regenerated (`make diagrams`) | NOT RUN | — |
| User manual v2 with screenshots | NOT RUN | — |

## I. Research

| Item | Status | Evidence / gap |
|---|---|---|
| Methodology frozen; manifests unchanged | Met | `ai-verification.md` §2 |
| RQ1–RQ8 generated; RQ9 from UAT | Partial | RQ1–RQ8 generated; RQ9 NOT RUN |
| Statistics, ablation, ≥ 20 analysed errors, limitations | Met | `ai-evaluation-report.md` |
| Independently reproduced by M6 | Met | identical on 13 result files |
| Every public number traced | Met | `docs/ugrf/evidence-pack.md` |

## J. UGRF demonstration

| Item | Status | Evidence / gap |
|---|---|---|
| Abstract, paper, poster, slides, Q&A final and submitted | Partial | drafts: `docs/ugrf/abstract.md`, `paper.md`, `qa-preparation.md`; poster/slides not started |
| Demo script final; three rehearsals | Partial | `docs/ugrf/demo-script.md`; rehearsals NOT RUN |
| Production demo reset + pre-demo check | NOT RUN | — |
| Offline kit verified without internet | NOT RUN | `docs/ugrf/offline-demo.md` checklist |
| Demo accounts, authenticator on two phones | NOT RUN | accounts in `database/README.md` H.6 |
| Event roles assigned | NOT RUN | — |

## K. Closure

| Item | Status |
|---|---|
| All six assignments meet their DoD | Partial — see the completion report `docs/UGRF_TASK_COMPLETION_REPORT.md` |
| Release recommendation GO, signed | **NO-GO** for `v1.0.0` today (see `release-readiness.md` v2) |
| No open blocker | Blockers: VM/deployment, UAT, external access, Arabic OCR pack, coverage |

## L. Email-to-order (F-31 … F-45)

| Item | Status | Evidence / gap |
|---|---|---|
| F-31 connectors in one UX, labelled if unverified | Partial | MOCK_VERIFIED; `external-access-readiness.md` |
| F-32 historical + incremental, safe ingestion, no duplicate posting on replay | Met | `test_mail_ingestion_scale_qa02.py` |
| F-33/F-34 classification, evidence, nulls, no macros | Met | RQ10; `test_extended_sources.py`; `test_intel_mail_copilot.py` |
| F-35 ETA read-only or pending; no write endpoints | Met | `test_eta_readonly_qa02.py` (36) |
| F-36 explainable ranking, ambiguity → review, audited | Met | RQ11; `test_business_completion.py` matching tests |
| F-37/F-45 allocations, revisions, credits, no double count, impact preview | Met | `reconciliation-invariants.md` |
| F-38 four independent statuses | Met | `test_four_independent_po_lifecycles` |
| F-39 PO versions and compensation | Met | `test_order_intelligence.py`, `test_order_provenance.py` |
| F-40/F-41 dashboards, balances, alerts | Partial | component/API tests; browser E2E NOT RUN |
| F-42 credentials, consent, RLS, inert content | Met | `test_mail_oauth.py`, `test_input_safety.py`, `test_isolation_v2.py` |
| F-43/F-44 cross-layer tests, research outcomes | Partial | RQ10/11/12/14 measured; RQ13 and cross-layer E2E NOT RUN |
| Final gate: offline/sandbox vs live distinguished | Met | `external-access-readiness.md`, `evidence-pack.md` §3 |

## Sign-off

| Member | Signature | Date |
|---|---|---|
| M1 | | |
| M2 | | |
| M3 | | |
| M4 | | |
| M5 | | |
| M6 | | |
