# Requirements v2 — proposed baseline

Source: [master plan](../UGRF_FINAL_TASK_ASSIGNMENTS.md), §§4–14; [QA-01 checklist](requirements-checklist.md) remains part of the proposed baseline (v2 supersedes conflicting v1 behavior). The approved SRS is absent from this snapshot; no FR IDs are invented. IDs below are QA verification groups; linked source sections remain normative. Pending team/supervisor approval.

| ID | Feature | Source | Acceptance behavior | Planned verification |
|---|---|---|---|---|
| F-01.1 | Layout-aware extraction and calibration | AI-02-B/D; BE-02-J; §7.2 | Word boxes and LTR/RTL order | QA-02-I; QA-02-C |
| F-01.2 | Layout-aware extraction and calibration | AI-02-B/D; BE-02-J; §7.2 | per-field logistic ranker with JSON weights and margin fallback | QA-02-I; QA-02-C |
| F-01.3 | Layout-aware extraction and calibration | AI-02-B/D; BE-02-J; §7.2 | four ablations | QA-02-I; QA-02-C |
| F-01.4 | Layout-aware extraction and calibration | AI-02-B/D; BE-02-J; §7.2 | calibrated and raw confidence, R6 at 0.80 | QA-02-I; QA-02-C |
| F-01.5 | Layout-aware extraction and calibration | AI-02-B/D; BE-02-J; §7.2 | EN ≥95%, AR ≥85%, D0 header 100% and row F1 ≥94.4% | QA-02-I; QA-02-C |
| F-01.6 | Layout-aware extraction and calibration | AI-02-B/D; BE-02-J; §7.2 | ECE ≤0.05 and high-confidence errors ≤1% | QA-02-I; QA-02-C |
| F-02.1 | Bilingual OCR | AI-02-C; DB-02-F; FE-02-G; OPS-02-A | Detect en/ar/mixed | QA-02-C; E2E-11 |
| F-02.2 | Bilingual OCR | AI-02-C; DB-02-F; FE-02-G; OPS-02-A | eng/ara/ara+eng selection and measured Arabic model choice | QA-02-C; E2E-11 |
| F-02.3 | Bilingual OCR | AI-02-C; DB-02-F; FE-02-G; OPS-02-A | normalization of Arabic letters, digits, separators and reversed text | QA-02-C; E2E-11 |
| F-02.4 | Bilingual OCR | AI-02-C; DB-02-F; FE-02-G; OPS-02-A | Gregorian Arabic dates, currencies, labels and RTL line items | QA-02-C; E2E-11 |
| F-02.5 | Bilingual OCR | AI-02-C; DB-02-F; FE-02-G; OPS-02-A | persist and display language and original values | QA-02-C; E2E-11 |
| F-03.1 | Evidence and explanations | AI-02-E; DB-02-F; BE-02-J; FE-02-G; §6.7; §7.2 | Evidence page, normalized bbox, text, method and reason codes for fields and rows | QA-02-C; QA-02-I; E2E-11; QA-02-H |
| F-03.2 | Evidence and explanations | AI-02-E; DB-02-F; BE-02-J; FE-02-G; §6.7; §7.2 | missing evidence explicitly NO_EVIDENCE | QA-02-C; QA-02-I; E2E-11; QA-02-H |
| F-03.3 | Evidence and explanations | AI-02-E; DB-02-F; BE-02-J; FE-02-G; §6.7; §7.2 | v2 additive contract and persisted corrections | QA-02-C; QA-02-I; E2E-11; QA-02-H |
| F-03.4 | Evidence and explanations | AI-02-E; DB-02-F; BE-02-J; FE-02-G; §6.7; §7.2 | click/focus overlay with keyboard alternative | QA-02-C; QA-02-I; E2E-11; QA-02-H |
| F-03.5 | Evidence and explanations | AI-02-E; DB-02-F; BE-02-J; FE-02-G; §6.7; §7.2 | ≥98% evidence and ≥90% IoU≥0.5 | QA-02-C; QA-02-I; E2E-11; QA-02-H |
| F-03.6 | Evidence and explanations | AI-02-E; DB-02-F; BE-02-J; FE-02-G; §6.7; §7.2 | counterbalanced study | QA-02-C; QA-02-I; E2E-11; QA-02-H |
| F-04.1 | Bilingual financial copilot | AI-02-J; BE-02-N; FE-02-K; §6.10 | All 13 intents in EN and AR, slots and low-confidence fallback below 0.6 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 |
| F-04.2 | Bilingual financial copilot | AI-02-J; BE-02-N; FE-02-K; §6.10 | parameterized whitelisted queries, no generated SQL or LLM | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 |
| F-04.3 | Bilingual financial copilot | AI-02-J; BE-02-N; FE-02-K; §6.10 | permissions, tenant scoping and rate limits | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 |
| F-04.4 | Bilingual financial copilot | AI-02-J; BE-02-N; FE-02-K; §6.10 | citations, period, currency and calculation note | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 |
| F-04.5 | Bilingual financial copilot | AI-02-J; BE-02-N; FE-02-K; §6.10 | in-memory UI with deep links | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 |
| F-04.6 | Bilingual financial copilot | AI-02-J; BE-02-N; FE-02-K; §6.10 | ≥90% intent/answer, each language ≥85%, 100% citations and zero leakage | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 |
| F-05.1 | Anomaly detection | AI-02-G; DB-02-G; BE-02-L; FE-02-H; §6.9 | Signals A1–A8 with exact defaults and evidence | QA-02-C; QA-02-I; E2E-13 |
| F-05.2 | Anomaly detection | AI-02-G; DB-02-G; BE-02-L; FE-02-H; §6.9 | risk score min(100,40H+20M+10L) and level boundaries 25/60 | QA-02-C; QA-02-I; E2E-13 |
| F-05.3 | Anomaly detection | AI-02-G; DB-02-G; BE-02-L; FE-02-H; §6.9 | authorized resolution with note and escalation | QA-02-C; QA-02-I; E2E-13 |
| F-05.4 | Anomaly detection | AI-02-G; DB-02-G; BE-02-L; FE-02-H; §6.9 | overall F1 ≥0.80 and clean FPR ≤5% | QA-02-C; QA-02-I; E2E-13 |
| F-06.1 | Duplicate detection | AI-02-F; DB-02-G; BE-02-L; FE-02-H | Same SHA-256 | QA-02-C; QA-02-I; E2E-12 |
| F-06.2 | Duplicate detection | AI-02-F; DB-02-G; BE-02-L; FE-02-H | supplier similarity ≥0.90 plus normalized number | QA-02-C; QA-02-I; E2E-12 |
| F-06.3 | Duplicate detection | AI-02-F; DB-02-G; BE-02-L; FE-02-H | dHash distance ≤6 or text Jaccard ≥0.90 | QA-02-C; QA-02-I; E2E-12 |
| F-06.4 | Duplicate detection | AI-02-F; DB-02-G; BE-02-L; FE-02-H | probable duplicate same supplier/total ±0.01/date window | QA-02-C; QA-02-I; E2E-12 |
| F-06.5 | Duplicate detection | AI-02-F; DB-02-G; BE-02-L; FE-02-H | scored explanation and permission-controlled comparison/decision | QA-02-C; QA-02-I; E2E-12 |
| F-06.6 | Duplicate detection | AI-02-F; DB-02-G; BE-02-L; FE-02-H | recall and precision ≥0.90, recall above baseline | QA-02-C; QA-02-I; E2E-12 |
| F-07.1 | Forecast and spending | AI-02-I; BE-02-M; DB-02-I; FE-02-J | Last-value, 3-month average, Holt | QA-02-C; QA-02-I; E2E-17 |
| F-07.2 | Forecast and spending | AI-02-I; BE-02-M; DB-02-I; FE-02-J | rolling origin sMAPE/MAE | QA-02-C; QA-02-I; E2E-17 |
| F-07.3 | Forecast and spending | AI-02-I; BE-02-M; DB-02-I; FE-02-J | ≥6 months or INSUFFICIENT_DATA | QA-02-C; QA-02-I; E2E-17 |
| F-07.4 | Forecast and spending | AI-02-I; BE-02-M; DB-02-I; FE-02-J | 3-month point and 80% interval | QA-02-C; QA-02-I; E2E-17 |
| F-07.5 | Forecast and spending | AI-02-I; BE-02-M; DB-02-I; FE-02-J | chosen method no worse than baseline | QA-02-C; QA-02-I; E2E-17 |
| F-07.6 | Forecast and spending | AI-02-I; BE-02-M; DB-02-I; FE-02-J | currency-separated spending analytics | QA-02-C; QA-02-I; E2E-17 |
| F-08.1 | PO suggestions and suppliers | AI-02-H; DB-02-G/I; BE-02-L/M; FE-02-H/J | Supplier normalization and match ≥0.92 | QA-02-C; QA-02-I; E2E-14/17 |
| F-08.2 | PO suggestions and suppliers | AI-02-H; DB-02-G/I; BE-02-L/M; FE-02-H/J | weighted PO ranking and top 3 with line alignment | QA-02-C; QA-02-I; E2E-14/17 |
| F-08.3 | PO suggestions and suppliers | AI-02-H; DB-02-G/I; BE-02-L/M; FE-02-H/J | strong score ≥0.90 and gap ≥0.15, human confirmation always | QA-02-C; QA-02-I; E2E-14/17 |
| F-08.4 | PO suggestions and suppliers | AI-02-H; DB-02-G/I; BE-02-L/M; FE-02-H/J | supplier KPIs and price changes | QA-02-C; QA-02-I; E2E-14/17 |
| F-08.5 | PO suggestions and suppliers | AI-02-H; DB-02-G/I; BE-02-L/M; FE-02-H/J | top-1 ≥90% and top-3 ≥98% | QA-02-C; QA-02-I; E2E-14/17 |
| F-09.1 | Four roles and permissions | §6.1–6.2; DB-02-A; BE-02-A; FE-02-C | Exactly one active OWNER, migration backfill | QA-02-D; E2E-08/21 |
| F-09.2 | Four roles and permissions | §6.1–6.2; DB-02-A; BE-02-A; FE-02-C | role permission matrix and /auth/me | QA-02-D; E2E-08/21 |
| F-09.3 | Four roles and permissions | §6.1–6.2; DB-02-A; BE-02-A; FE-02-C | server enforcement, 403 PERMISSION_DENIED and audit | QA-02-D; E2E-08/21 |
| F-09.4 | Four roles and permissions | §6.1–6.2; DB-02-A; BE-02-A; FE-02-C | UI route guards and hidden unauthorized actions | QA-02-D; E2E-08/21 |
| F-10.1 | User/company management | DB-02-A/D; BE-02-E; FE-02-D | Owner/Admin hierarchy, role and approval limit, user search/create/edit/deactivate/reactivate/reset | QA-02-C/D; E2E-08 |
| F-10.2 | User/company management | DB-02-A/D; BE-02-E; FE-02-D | one-time temporary password and forced change | QA-02-C/D; E2E-08 |
| F-10.3 | User/company management | DB-02-A/D; BE-02-E; FE-02-D | cannot change own role or deactivate last Owner | QA-02-C/D; E2E-08 |
| F-10.4 | User/company management | DB-02-A/D; BE-02-E; FE-02-D | ownership transfer with password and MFA | QA-02-C/D; E2E-08 |
| F-10.5 | User/company management | DB-02-A/D; BE-02-E; FE-02-D | settings and N10/session revocation | QA-02-C/D; E2E-08 |
| F-11.1 | Profile and settings | DB-02-B; BE-02-E; FE-02-D | Name, phone, theme persistence | QA-02-C; E2E-06/07/20 |
| F-11.2 | Profile and settings | DB-02-B; BE-02-E; FE-02-D | change password | QA-02-C; E2E-06/07/20 |
| F-11.3 | Profile and settings | DB-02-B; BE-02-E; FE-02-D | MFA and session security UI | QA-02-C; E2E-06/07/20 |
| F-11.4 | Profile and settings | DB-02-B; BE-02-E; FE-02-D | notification preferences with N9 locked on | QA-02-C; E2E-06/07/20 |
| F-12.1 | Two-factor authentication | §6.5; BE-02-B; DB-02-B; FE-02-C | TOTP 6 digits, 30 s, ±1 step and replay protection | QA-02-C/D; E2E-06 |
| F-12.2 | Two-factor authentication | §6.5; BE-02-B; DB-02-B; FE-02-C | encrypted secret, QR and 10 hashed single-use recovery codes | QA-02-C/D; E2E-06 |
| F-12.3 | Two-factor authentication | §6.5; BE-02-B; DB-02-B; FE-02-C | regenerate and reset authorization | QA-02-C/D; E2E-06 |
| F-12.4 | Two-factor authentication | §6.5; BE-02-B; DB-02-B; FE-02-C | 5-minute one-use MFA token and 5-attempt limit | QA-02-C/D; E2E-06 |
| F-12.5 | Two-factor authentication | §6.5; BE-02-B; DB-02-B; FE-02-C | privileged restriction until enrollment | QA-02-C/D; E2E-06 |
| F-13.1 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | Argon2, ≥12 chars, common-password and email exclusion | QA-02-C/D; E2E-07/22 |
| F-13.2 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | 15-minute in-memory JWT with sid | QA-02-C/D; E2E-07/22 |
| F-13.3 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | rotating hashed refresh, reuse revokes, cookie flags and CSRF | QA-02-C/D; E2E-07/22 |
| F-13.4 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | idle 30 min/absolute 8 h | QA-02-C/D; E2E-07/22 |
| F-13.5 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | revoke on security changes, logout and logout-all | QA-02-C/D; E2E-07/22 |
| F-13.6 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | 5 failures/15 min lock for 15 min, IP 20/min | QA-02-C/D; E2E-07/22 |
| F-13.7 | Secure sessions | §6.5; BE-02-C; DB-02-B; FE-02-C; OPS-02-F | forced password change and silent refresh | QA-02-C/D; E2E-07/22 |
| F-14.1 | Audit and AAA | DB-02-C; BE-02-D; FE-02-D | Mandatory actions including denied requests with actor/context | QA-02-C/D; E2E-18 |
| F-14.2 | Audit and AAA | DB-02-C; BE-02-D; FE-02-D | append-only per-company hash chain, verify tamper | QA-02-C/D; E2E-18 |
| F-14.3 | Audit and AAA | DB-02-C; BE-02-D; FE-02-D | no secrets or OCR/file data | QA-02-C/D; E2E-18 |
| F-14.4 | Audit and AAA | DB-02-C; BE-02-D; FE-02-D | Owner/Admin filters, CSV and integrity UI | QA-02-C/D; E2E-18 |
| F-15.1 | Approvals | §6.3–6.4; DB-02-D; BE-02-F; FE-02-I | Manager limit default 10000 and dual threshold 50000 with distinct final Admin/Owner | QA-02-C/D; E2E-09/10/13 |
| F-15.2 | Approvals | §6.3–6.4; DB-02-D; BE-02-F; FE-02-I | separation of duties, high risk and foreign currency escalation | QA-02-C/D; E2E-09/10/13 |
| F-15.3 | Approvals | §6.3–6.4; DB-02-D; BE-02-F; FE-02-I | existing preconditions plus unresolved HIGH resolution | QA-02-C/D; E2E-09/10/13 |
| F-15.4 | Approvals | §6.3–6.4; DB-02-D; BE-02-F; FE-02-I | rejection reason ≥10, reopen/edit | QA-02-C/D; E2E-09/10/13 |
| F-15.5 | Approvals | §6.3–6.4; DB-02-D; BE-02-F; FE-02-I | revision conflict and invalidation | QA-02-C/D; E2E-09/10/13 |
| F-15.6 | Approvals | §6.3–6.4; DB-02-D; BE-02-F; FE-02-I | approval queue and reason codes | QA-02-C/D; E2E-09/10/13 |
| F-16.1 | Tenant RLS | §6.6; DB-02-H; BE-02-A | Non-owner docflow_app without BYPASSRLS, docflow_owner migrations | QA-02-D; E2E-21 |
| F-16.2 | Tenant RLS | §6.6; DB-02-H; BE-02-A | transaction-local company context | QA-02-D; E2E-21 |
| F-16.3 | Tenant RLS | §6.6; DB-02-H; BE-02-A | ENABLE and FORCE RLS on tenant tables | QA-02-D; E2E-21 |
| F-16.4 | Tenant RLS | §6.6; DB-02-H; BE-02-A | narrow SECURITY DEFINER auth/job functions | QA-02-D; E2E-21 |
| F-16.5 | Tenant RLS | §6.6; DB-02-H; BE-02-A | cross-company IDOR and bypassed-filter proof | QA-02-D; E2E-21 |
| F-17.1 | UI and accessibility | FE-02-A/B; §6.12 | Tokenized light/dark/system theme before paint | QA-02-G; E2E-20 |
| F-17.2 | UI and accessibility | FE-02-A/B; §6.12 | reusable accessible controls and role-aware navigation | QA-02-G; E2E-20 |
| F-17.3 | UI and accessibility | FE-02-A/B; §6.12 | keyboard, visible focus, labels, aria-live and 4.5:1 contrast | QA-02-G; E2E-20 |
| F-17.4 | UI and accessibility | FE-02-A/B; §6.12 | responsive 360px | QA-02-G; E2E-20 |
| F-17.5 | UI and accessibility | FE-02-A/B; §6.12 | zero serious/critical axe in both themes | QA-02-G; E2E-20 |
| F-18.1 | Dashboards and reports | DB-02-I; BE-02-M; FE-02-F/J | Role-aware my work, approval queue and analytics | QA-02-C; E2E-17 |
| F-18.2 | Dashboards and reports | DB-02-I; BE-02-M; FE-02-F/J | per-currency KPIs, trends, risks and separate validation-error/low-confidence counts | QA-02-C; E2E-17 |
| F-18.3 | Dashboards and reports | DB-02-I; BE-02-M; FE-02-F/J | six reports with filters, CSV/XLSX and print | QA-02-C; E2E-17 |
| F-18.4 | Dashboards and reports | DB-02-I; BE-02-M; FE-02-F/J | numbers match fixtures | QA-02-C; E2E-17 |
| F-19.1 | Notifications | §6.8; DB-02-E; BE-02-G; FE-02-E | N1–N10 recipient mapping and same-transaction writes | QA-02-C; E2E-10/15 |
| F-19.2 | Notifications | §6.8; DB-02-E; BE-02-G; FE-02-E | preferences except N9 | QA-02-C; E2E-10/15 |
| F-19.3 | Notifications | §6.8; DB-02-E; BE-02-G; FE-02-E | unread count polling 30s, hidden-tab pause, deep links and read/all-read | QA-02-C; E2E-10/15 |
| F-19.4 | Notifications | §6.8; DB-02-E; BE-02-G; FE-02-E | high-priority toasts | QA-02-C; E2E-10/15 |
| F-20.1 | Document management | §6.3; DB-02-E; BE-02-H; FE-02-F | Advanced filters, sorting, pagination and saved URL state | QA-02-C/D; E2E-19 |
| F-20.2 | Document management | §6.3; DB-02-E; BE-02-H; FE-02-F | soft archive/restore not APPROVED | QA-02-C/D; E2E-19 |
| F-20.3 | Document management | §6.3; DB-02-E; BE-02-H; FE-02-F | author-only plain-text comments | QA-02-C/D; E2E-19 |
| F-20.4 | Document management | §6.3; DB-02-E; BE-02-H; FE-02-F | scoped timeline | QA-02-C/D; E2E-19 |
| F-20.5 | Document management | §6.3; DB-02-E; BE-02-H; FE-02-F | bulk max 100 and per-item results | QA-02-C/D; E2E-19 |
| F-21.1 | Durable processing | DB-02-E; BE-02-K; OPS-02-A | PostgreSQL job table and SKIP LOCKED claim | QA-02-C/F |
| F-21.2 | Durable processing | DB-02-E; BE-02-K; OPS-02-A | independent worker, retries, recovery of stuck jobs | QA-02-C/F |
| F-21.3 | Durable processing | DB-02-E; BE-02-K; OPS-02-A | DEAD → manual entry | QA-02-C/F |
| F-21.4 | Durable processing | DB-02-E; BE-02-K; OPS-02-A | restarts without lost jobs | QA-02-C/F |
| F-22.1 | Analytics and datasets | DB-02-I/J; AI-02-A; §7.3 | Company/currency scoped views | QA-02-C/F/I |
| F-22.2 | Analytics and datasets | DB-02-I/J; AI-02-A; §7.3 | deterministic fictional demo and performance datasets | QA-02-C/F/I |
| F-22.3 | Analytics and datasets | DB-02-I/J; AI-02-A; §7.3 | reusable document renderer and normalized ground truth | QA-02-C/F/I |
| F-22.4 | Analytics and datasets | DB-02-I/J; AI-02-A; §7.3 | verify seeds and counts | QA-02-C/F/I |
| F-23.1 | Deployment and CD | OPS-02-A/B/C/G/H | Compose images including Arabic OCR and separate worker | QA-02-B/L; OPS smoke evidence |
| F-23.2 | Deployment and CD | OPS-02-A/B/C/G/H | staging and production HTTPS | QA-02-B/L; OPS smoke evidence |
| F-23.3 | Deployment and CD | OPS-02-A/B/C/G/H | GHCR and SSH CD, smoke, automatic rollback | QA-02-B/L; OPS smoke evidence |
| F-23.4 | Deployment and CD | OPS-02-A/B/C/G/H | RC and final release tags | QA-02-B/L; OPS smoke evidence |
| F-23.5 | Deployment and CD | OPS-02-A/B/C/G/H | reviewed PR and green CI | QA-02-B/L; OPS smoke evidence |
| F-24.1 | Monitoring | OPS-02-D; BE-02-O; §6.12 | Prometheus/Grafana and exporters | QA-02-F; OPS monitoring evidence |
| F-24.2 | Monitoring | OPS-02-D; BE-02-O; §6.12 | protected metrics, dashboards and alert thresholds/runbooks | QA-02-F; OPS monitoring evidence |
| F-24.3 | Monitoring | OPS-02-D; BE-02-O; §6.12 | restart/load alerts | QA-02-F; OPS monitoring evidence |
| F-24.4 | Monitoring | OPS-02-D; BE-02-O; §6.12 | UGRF week uptime ≥99% | QA-02-F; OPS monitoring evidence |
| F-25.1 | Backup and recovery | OPS-02-E; DB-02-J; §6.12 | Nightly encrypted off-site backup with checksum, retention 7 daily/4 weekly/3 monthly | QA-02-F/L; OPS restore evidence |
| F-25.2 | Backup and recovery | OPS-02-E; DB-02-J; §6.12 | pre-migration backup | QA-02-F/L; OPS restore evidence |
| F-25.3 | Backup and recovery | OPS-02-E; DB-02-J; §6.12 | weekly restore verifies RLS/functions/audit | QA-02-F/L; OPS restore evidence |
| F-25.4 | Backup and recovery | OPS-02-E; DB-02-J; §6.12 | drilled RPO ≤24h and RTO ≤1h | QA-02-F/L; OPS restore evidence |
| F-26.1 | Security hardening | OPS-02-F; BE-02-O; QA-02-E | Host and container hardening, restricted networks and security headers | QA-02-D/E |
| F-26.2 | Security hardening | OPS-02-F; BE-02-O; QA-02-E | edge auth limits | QA-02-D/E |
| F-26.3 | Security hardening | OPS-02-F; BE-02-O; QA-02-E | Trivy, pip-audit, npm audit and gitleaks | QA-02-D/E |
| F-26.4 | Security hardening | OPS-02-F; BE-02-O; QA-02-E | STRIDE, ASVS 4.0 L1 subset and staging ZAP | QA-02-D/E |
| F-26.5 | Security hardening | OPS-02-F; BE-02-O; QA-02-E | zero open Critical/High | QA-02-D/E |
| F-27.1 | Performance | §6.12; AI-02-K; DB-02-K; BE-02-O; FE-02-B; OPS-02-I | Read p95 <500ms at 20 VUs, copilot <1.5s | QA-02-F/G |
| F-27.2 | Performance | §6.12; AI-02-K; DB-02-K; BE-02-O; FE-02-B; OPS-02-I | searchable PDF ≤5s and scan ≤20s p95 | QA-02-F/G |
| F-27.3 | Performance | §6.12; AI-02-K; DB-02-K; BE-02-O; FE-02-B; OPS-02-I | 30 documents ≤10min zero lost | QA-02-F/G |
| F-27.4 | Performance | §6.12; AI-02-K; DB-02-K; BE-02-O; FE-02-B; OPS-02-I | non-4xx errors <1% | QA-02-F/G |
| F-27.5 | Performance | §6.12; AI-02-K; DB-02-K; BE-02-O; FE-02-B; OPS-02-I | soak 5 VUs 60min ≤10% memory growth no errors | QA-02-F/G |
| F-27.6 | Performance | §6.12; AI-02-K; DB-02-K; BE-02-O; FE-02-B; OPS-02-I | Lighthouse performance ≥80/accessibility ≥90, JS ≤350KB gzip | QA-02-F/G |
| F-28.1 | Automated QA | QA-02-B/C/D/G/L; §6.12 | All integration/security groups and endpoint-role-tenant matrix | QA-02-B/C/D/G/L |
| F-28.2 | Automated QA | QA-02-B/C/D/G/L; §6.12 | retain E2E-01–05 and add 06–22 | QA-02-B/C/D/G/L |
| F-28.3 | Automated QA | QA-02-B/C/D/G/L; §6.12 | Chromium full, Firefox/WebKit smoke, axe light/dark | QA-02-B/C/D/G/L |
| F-28.4 | Automated QA | QA-02-B/C/D/G/L; §6.12 | backend and AI ≥85%, intelligence ≥90%, frontend ≥75% | QA-02-B/C/D/G/L |
| F-28.5 | Automated QA | QA-02-B/C/D/G/L; §6.12 | zero lint errors | QA-02-B/C/D/G/L |
| F-28.6 | Automated QA | QA-02-B/C/D/G/L; §6.12 | 3 consecutive retry-free E2E runs IM4/IM5 | QA-02-B/C/D/G/L |
| F-29.1 | UAT and usability | QA-02-H; §7.2 RQ3/RQ9 | ≥6 non-team participants across four roles with consent | QA-02-H |
| F-29.2 | UAT and usability | QA-02-H; §7.2 RQ3/RQ9 | 4 documents each, 2 highlight on and 2 off counterbalanced | QA-02-H |
| F-29.3 | UAT and usability | QA-02-H; §7.2 RQ3/RQ9 | record times/errors, SUS mean/SD, task success and defects | QA-02-H |
| F-29.4 | UAT and usability | QA-02-H; §7.2 RQ3/RQ9 | SUS ≥70 and success ≥85%, no Critical/High | QA-02-H |
| F-30.1 | Research and UGRF | §7; QA-02-I/J/K/L; FE-02-M | Fictional data and frozen SHA-256 splits by template | QA-02-I/J/K/L |
| F-30.2 | Research and UGRF | §7; QA-02-I/J/K/L; FE-02-M | independent eval-final, 30 manual predictions and held-out D8 | QA-02-I/J/K/L |
| F-30.3 | Research and UGRF | §7; QA-02-I/J/K/L; FE-02-M | results and sources, abstract, 4–6 page paper, poster, slides, 30 Q&A, evidence pack | QA-02-I/J/K/L |
| F-30.4 | Research and UGRF | §7; QA-02-I/J/K/L; FE-02-M | three rehearsals and production/offline/video/screenshots fallback | QA-02-I/J/K/L |
| F-30.5 | Research and UGRF | §7; QA-02-I/J/K/L; FE-02-M | signed go/no-go | QA-02-I/J/K/L |
