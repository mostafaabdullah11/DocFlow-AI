# Final acceptance checklist — QA-02

## 2026-12-11 checkpoint (not final sign-off)

The composite local snapshot fails the all-green testing gate (34), and Firefox is not green while WebKit is blocked (37). Performance (36), UAT (40: at least six participants for QA-02, task success >=85%, SUS >=70), independent reproduction (58), full accessibility (17), durable worker/restart (21) and all final deployment/security gates remain unverified. A prior QA-01 UAT script for 2–3 participants is not sufficient for QA-02. Current recommendation is NO-GO (67); remaining blockers mean criterion 68 is not met. All untouched Pending rows still require exact release-candidate evidence and reviewer sign-off. See [integration evidence](evidence/qa02-integration-2026-12-11.md).

Master plan §20, transcribed without marking any unverified criterion as passed. Replace Pending only with reviewed evidence for the exact release candidate. Section groups follow the master plan A–K.

| ID | Group | Acceptance criterion | Status | Evidence / reviewer |
|---|---|---|---|---|
| 01 | A | F-01 Layout-aware ranker and calibrated confidence in production; ablation reported; no regression on D0. | Pending | — |
| 02 | A | F-02 Arabic and bilingual invoices/POs (PDF, scan, photo) extracted end to end in production; Tesseract `ara` present in all images. | Pending | — |
| 03 | A | F-03 Every extracted value has evidence (page + box + reasons) or an explicit `NO_EVIDENCE`; highlighting works in the review UI. | Pending | — |
| 04 | A | F-04 Copilot answers all 13 intents in English and Arabic with citations; unsupported questions handled; permission per intent enforced. | Pending | — |
| 05 | A | F-05 Anomaly signals A1–A8 detected, explained, scored; HIGH risk escalates approval; resolution with notes. | Pending | — |
| 06 | A | F-06 Duplicate detection covers same file, same supplier+number (fuzzy), same content (re-scan) and probable duplicates with explanations. | Pending | — |
| 07 | A | F-07 Monthly spend analysis and 3-month forecast with interval, method and backtest error; insufficient-data state. | Pending | — |
| 08 | A | F-08 Ranked PO suggestions with breakdown and line alignment; supplier entity, profiles and price-change insights. | Pending | — |
| 09 | B | F-09 Four roles; permission matrix enforced on every endpoint (matrix test green); UI reflects permissions. | Pending | — |
| 10 | B | F-10 Employee management (create, edit, role/limit, deactivate/reactivate, reset password, reset 2FA) and company settings/ownership transfer. | Pending | — |
| 11 | B | F-11 Profiles and settings (name, phone, theme, password, notification preferences, security page). | Pending | — |
| 12 | B | F-12 TOTP 2FA with recovery codes; enforced for Owner/Admin in production. | Pending | — |
| 13 | B | F-13 15-min access tokens, rotating refresh cookies, reuse detection, idle/absolute expiry, session list/revoke, logout-all, lockout, rate limits (app + proxy), CSRF protection. | Pending | — |
| 14 | B | F-14 Audit log records all mandatory actions; append-only; hash chain verifies; viewer, filters and export for Owner/Admin. | Pending | — |
| 15 | B | F-15 Approval policy: limits, dual approval, separation of duties, high-risk and foreign-currency rules, rejection with reason, revision invalidation. | Pending | — |
| 16 | B | F-16 RLS on all tenant tables; app runs as `docflow_app`; cross-tenant access fails at database level (test evidence). | Pending | — |
| 17 | C | F-17 Consistent design system; light/dark/system themes on every page; responsive ≥ 360 px; WCAG 2.1 AA checks pass. | Not verified | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 18 | C | F-18 Role-aware dashboards; analytics, supplier and six report types with CSV/XLSX export and print view; two separate validation counters. | Pending | — |
| 19 | C | F-19 In-app notifications N1–N10 with preferences, unread count and deep links. | Pending | — |
| 20 | C | F-20 Advanced filters/sorting, bulk actions, archive/restore, comments, activity timeline. | Pending | — |
| 21 | C | F-21 Durable job queue and worker; no job lost on restart (resilience test evidence). | Blocked / not verified | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 22 | C | F-22 Analytics views; deterministic demo dataset; performance dataset; `make demo-reset` < 2 min. | Pending | — |
| 23 | D | All handoffs H-01…H-20 confirmed by their receivers. | Pending | — |
| 24 | D | Milestone gates IM1–IM5 passed with recorded evidence. | Pending | — |
| 25 | D | AI contract v2 tests, OpenAPI drift check and migration rebuild test green. | Pending | — |
| 26 | D | No mocks, fake adapters or demo modes active in the production build/configuration (`AI_MODE=RULES_ONLY` default, real AI adapter, PostgreSQL storage). | Pending | — |
| 27 | D | Carry-over items 1–14 from the task review all closed (Section 3 table, with evidence). | Pending | — |
| 28 | E | Threat model and ASVS L1 checklist complete; every High risk mitigated. | Pending | — |
| 29 | E | ZAP baseline + authenticated API scan: 0 open High. | Pending | — |
| 30 | E | Trivy (fixable Critical/High), pip-audit, npm audit, gitleaks: clean or documented exception approved by M6 and M5. | Pending | — |
| 31 | E | TLS grade ≥ A; HSTS, CSP and other headers verified; only ports 22/80/443 open; DB and `/metrics` not public. | Pending | — |
| 32 | E | No secrets in the repository; secrets inventory and rotation procedure documented. | Pending | — |
| 33 | E | Logs and audit entries contain no passwords, tokens, TOTP secrets or document contents (test evidence). | Pending | — |
| 34 | F | All suites green: database, AI, backend, frontend, integration, security, E2E (3 consecutive runs), accessibility, infrastructure. | Not met (local run) | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 35 | F | Coverage gates met: backend ≥ 85%, `ai/` ≥ 85% (`ai/intelligence/` ≥ 90%), frontend ≥ 75%. | Pending | — |
| 36 | F | Performance targets (Section 6.12) met in load, burst and soak tests on the production-sized environment. | Blocked / not run | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 37 | F | Cross-browser subset green on Firefox and WebKit. | Failed / blocked | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 38 | F | Traceability: 100% of baseline requirements covered; no blocked rows. | Pending | — |
| 39 | F | 0 open Critical/High defects; remaining Medium/Low documented with workarounds. | Pending | — |
| 40 | F | UAT with ≥ 6 participants: task success ≥ 85%, SUS ≥ 70; results documented. | Not run | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 41 | G | Production and staging live over HTTPS; `v1.0.0` deployed by the CD pipeline from a tag. | Pending | — |
| 42 | G | Post-deploy smoke test green on production; automatic rollback verified once. | Pending | — |
| 43 | G | Monitoring dashboards live; each alert tested and received. | Pending | — |
| 44 | G | Nightly encrypted off-site backups running; weekly restore test passing; DR drill RTO ≤ 1 h, RPO ≤ 24 h. | Pending | — |
| 45 | G | Branch protection and required checks active; all workflows green on GitHub. | Pending | — |
| 46 | G | OBS-01 resolved; `devops/tests` pass in CI. | Pending | — |
| 47 | G | Operations runbook, incident response and release/rollback guides usable by a member other than M5 (verified by M6). | Pending | — |
| 48 | H | READMEs (root, backend, frontend, ai, database, devops, tests) current. | Pending | — |
| 49 | H | `docs/api.md` + `docs/openapi.json` cover every endpoint. | Pending | — |
| 50 | H | Database: ERD v2, data dictionary, RLS, audit, performance, migration guide. | Pending | — |
| 51 | H | AI: architecture v2, contract v2, Arabic, reason codes, intelligence, copilot, datasets, evaluation, limitations. | Pending | — |
| 52 | H | Backend: architecture, business rules, security; Frontend: architecture, pages, quality; DevOps: all `docs/devops/` documents; `docs/deployment.md` not blocked. | Pending | — |
| 53 | H | UML/diagrams regenerated with `make diagrams`: use cases per role, class v2, component v2, deployment v2, ERD v2, state v2, sequences (2FA login/refresh, upload→worker→AI v2, two-level approval, copilot), AI pipeline v2, CI/CD v2, monitoring, network, navigation map, threat-model data flow. | Pending | — |
| 54 | H | User manual v2 per role with current light/dark screenshots. | Pending | — |
| 55 | I | Methodology frozen at IM2; test-set manifests unchanged (hash check). | Pending | — |
| 56 | I | RQ1–RQ8 results generated by `make eval-final`; RQ9 from UAT; all gates met or handled per Section 7.2 and reported as measured. | Pending | — |
| 57 | I | Statistical reporting (CIs, McNemar, ECE) and ablation included; ≥ 20 analysed errors; limitations and threats to validity written. | Pending | — |
| 58 | I | Results independently reproduced by M6 with identical numbers. | Not verified | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 59 | I | Every number in the abstract, paper, poster and slides traced to a results file. | Pending | — |
| 60 | J | Abstract, paper, poster, slides and Q&A document final and submitted per UGRF rules. | Pending | — |
| 61 | J | Demo script final; three full rehearsals within time. | Pending | — |
| 62 | J | Production demo environment reset and verified with `predemo-check.sh`. | Pending | — |
| 63 | J | Offline demo kit verified with internet disabled; demo video and slides available offline on two devices. | Pending | — |
| 64 | J | Demo accounts work; Owner authenticator on two phones; recovery codes secured. | Pending | — |
| 65 | J | Event roles assigned (Section 17.6). | Pending | — |
| 66 | K | All six assignments (DB-02, AI-02, BE-02, FE-02, OPS-02, QA-02) meet their Acceptance Criteria and Definition of Done. | Pending | — |
| 67 | K | Release-readiness recommendation: **GO** for `v1.0.0` and the UGRF demonstration, signed by all six members. | NO-GO (interim) | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |
| 68 | K | No remaining required development phase, unassigned responsibility, open blocker or unresolved critical bug. | Not met | [Checkpoint](evidence/qa02-integration-2026-12-11.md) |

Final sign-off: M1–M6 pending. Candidate tag and date pending. See [release readiness](release-readiness.md).
