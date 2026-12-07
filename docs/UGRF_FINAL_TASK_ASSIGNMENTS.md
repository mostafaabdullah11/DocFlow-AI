# DocFlow AI — Final Development Task Assignments (UGRF Release)

## Final Phase: Intelligence, Security, Business Features, Production Deployment, Quality Assurance and UGRF Research Readiness

### Project: DocFlow AI — AI-Powered Intelligent Document Processing System

| Item | Value |
|---|---|
| Document | `docs/UGRF_FINAL_TASK_ASSIGNMENTS.md` |
| Version | 1.0 (planning baseline) |
| Date | 2026-12-04 |
| Baseline code | branch `dev`, commit `bf07394` |
| Inputs | `DocFlow_AI_Claude_All_6_Tasks.md` (DB-01, AI-01, BE-01, FE-01, OPS-01, QA-01), `docs/TASK_REVIEW_REPORT.md`, `docs/testing/*`, the current code | 
| Task IDs | DB-02 (M1), AI-02 (M2), BE-02 (M3), FE-02 (M4), OPS-02 (M5), QA-02 (M6) |
| Phase type | **Final phase.** There is no later development phase. |
| Target event | Undergraduate Research Forum (UGRF): submission, poster/presentation and live demonstration |

---

## 0. How to Use This Document

* Every member reads **Sections 1–8** (shared rules, decisions, contracts and schedule), then **their own assignment** (Sections 9–14), then **Sections 15–19** (integration, quality gates, UGRF plan, risks and routing).
* Section 20 is the **Final Project Acceptance Checklist**. The project is finished only when every box in it is ticked with evidence.
* "Required" means required. **Priority (P0/P1/P2) is the order of execution, not optionality.** No item in Sections 9–14 may be skipped or postponed.
* Every feature has exactly one **Feature Owner** who is accountable for it working end to end, even when several members build parts of it.
* Shared decisions in Section 6 are binding for all members. Changing one requires the change-control process in Section 15.3.

---

## 1. Purpose and the Final-Phase Rule

The original development phase (DB-01 … QA-01) is complete and verified (Section 2). This document plans the **final development phase**. It turns DocFlow AI from a working course project into a **complete, secure, deployed, research-evaluated product** for UGRF.

**The final-phase rule:**

> When M1, M2, M3, M4, M5 and M6 have completed every task in this document, integrated their deliverables and met every acceptance criterion, DocFlow AI is a finished product. It is ready for UGRF submission and live demonstration. No further development phase, integration step or unassigned responsibility remains.

To make this rule achievable:

1. Large features have been cut down to a **realistic, testable MVP scope** (Section 5.1). Each MVP is complete in itself; it is not a first slice of something larger.
2. Things that are not essential for the product or the research are **explicitly excluded** (Section 5.2), so nobody spends time on them and reviewers can see they were considered.
3. All carry-over items from the task review are assigned (Section 3).
4. Integration is scheduled as explicit milestones with named receivers (Sections 7 and 15), not left to the end.
5. Section 7.6 gives a fallback for every critical-path item, so that a single blocked member cannot stop the release.

---

## 2. Verified Starting Point (Baseline)

The final phase builds on the following implemented and tested system. Do not rebuild these components; extend them.

| Component | What exists (commit `bf07394`) | Verified evidence (2026-12-04) |
|---|---|---|
| Database (M1) | PostgreSQL 16 schema, 17 dbmate migrations (`001`–`092`), composite company foreign keys, `v_dashboard_counts`, seed scenarios, ERD and data dictionary | 43/43 tests; rollback/rebuild 43 + 43 |
| AI/OCR (M2) | `ai.pipeline.process_document`, PyMuPDF text + Tesseract OCR (`eng`), preprocessing, rules extractor, line items, confidence, optional Gemini (RULES_ONLY default, HYBRID/GEMINI_ONLY opt-in), 21-document synthetic evaluation, stress evaluation (105 degraded documents) | 926 passed, 4 justified skips; header accuracy 100% (151/151), row F1 94.4%, 0 high-confidence wrong values |
| Backend (M3) | FastAPI; `/auth/*`, `/users`, workspace and workflow routers (upload, status, OCR text, preview, checks R1–R6, issues, duplicates, PO candidates/matches, review, approval, dashboard, exports); JWT (8 h, held in memory by the frontend); Argon2 (`pwdlib`); roles ADMIN/EMPLOYEE; revision-based optimistic concurrency; FastAPI BackgroundTasks for processing | 381 tests; ruff clean |
| Frontend (M4) | React 19, Vite 8, React Router 7; login/register, dashboard, upload, documents, review (viewer, fields, issues, duplicates, matching, approval), export, admin users; live/local/demo modes (production build = live) | 73 tests; lint 0 errors; build OK; 14 user-manual screenshots |
| DevOps (M5) | `compose.yaml` (db, migrate, backend, frontend/Nginx, ai-tests), Dockerfiles, Makefile, 5 GitHub workflows (now triggered on `dev`), `smoke-test.sh`, `backup.sh`, `restore.sh` | Smoke 11/11; backup/restore verified locally; **Docker Compose, `devops/tests`, GitHub CI not yet run** |
| QA (M6) | `tests/integration` (49), `tests/security` (20), Playwright E2E (5 scenarios), 8 QA documents in `docs/testing/` | All pass; E2E 3 consecutive runs |

**Known gaps that this phase must close:** no deployment/HTTPS, no Docker run evidence, no CI run evidence, no UAT, no FR-level traceability, background processing is not durable, no login rate limiting or token revocation, AI measured only on 21 synthetic English documents, no Arabic support, no measured code coverage.

---

## 3. Carry-Over Items from the Task Review (All Assigned)

Every open item in `docs/TASK_REVIEW_REPORT.md` §5 is closed by a task in this document.

| # | Review item | Resolved by | Owner | Sprint |
|---|---|---|---|---|
| 1 | Production deployment, HTTPS, `deploy.yml`, production smoke | OPS-02-A, OPS-02-B, OPS-02-C | M5 | F1–F4 |
| 2 | Scheduled server backups | OPS-02-E | M5 | F2 |
| 3 | Branch protection, required checks, project board, Issues | OPS-02-H (protection, checks), QA-02-L (Issues, board hygiene) | M5, M6 | F1 |
| 4 | Release tags and rollback verification | OPS-02-C (tags `v1.0.0-rc.N`, `v1.0.0`; rollback drill) | M5 | F4–F5 |
| 5 | Docker Compose run and `devops/tests` | OPS-02-G (run in CI on every PR) | M5 | F1 |
| 6 | OBS-01: `db` only on an internal network, host port may not work | OPS-02-G (verify and fix; document the decision) | M5 | F1 |
| 7 | Updated workflows never executed on GitHub | OPS-02-H (green runs recorded) | M5 | F1 |
| 8 | FR-01…FR-30 traceability blocked (no SRS) | QA-02-A (obtain SRS or adopt this document's F-IDs as the signed-off baseline) | M6 | F1 |
| 9 | UAT not run | QA-02-H | M6 | F5 |
| 10 | Live Gemini tests (paid) | Excluded (Section 5.2, X-06). LLM mode stays opt-in and off by default | M2 documents | F1 |
| 11 | OBS-02: unmounted `backend/app/api/documents.py` | BE-02-P (remove dead router, update docs) | M3 | F1 |
| 12 | Dashboard "validation warnings" counts only R6 | DB-02-I + FE-02-F: show **two** counters, "Unacknowledged validation errors" and "Low-confidence warnings" | M1, M4 | F2 |
| 13 | No login rate limiting / token revocation | BE-02-C (session revocation, lockout, rate limiting) | M3 | F1 |
| 14 | Diagram rendering not reproducible | OPS-02-K (`make diagrams` with pinned Mermaid CLI) | M5 | F2 |
| — | Background processing not durable | BE-02-K (database-backed job queue and worker) | M3 | F1–F2 |
| — | Code coverage not measured | QA-02-B quality gates; each member's testing section | All | F1 onward |

---

## 4. Final Feature Catalogue and Ownership

**Feature Owner** = accountable for the feature working end to end, for its demo and for its research or acceptance evidence. **Components** = who builds which part. Every component also appears as a numbered task in the member's assignment.

| ID | Feature | Feature Owner | Components (task IDs) |
|---|---|---|---|
| **AI & Intelligence** | | | |
| F-01 | Improved AI extraction model (layout-aware candidate ranker + confidence calibration) | M2 | M2 AI-02-B, AI-02-D · M3 BE-02-J · M6 QA-02-I |
| F-02 | Arabic and English OCR and extraction | M2 | M2 AI-02-C · M5 OPS-02-A (Arabic OCR packs in images and CI) · M1 DB-02-F (language column) · M4 FE-02-G (RTL display) |
| F-03 | Explainable AI with source-evidence highlighting | M2 | M2 AI-02-E · M1 DB-02-F · M3 BE-02-J · M4 FE-02-G |
| F-04 | AI Financial Copilot (English + Arabic questions) | M2 | M2 AI-02-J (language understanding, answers) · M3 BE-02-N (secure execution, API) · M1 DB-02-I (views) · M4 FE-02-K |
| F-05 | Fraud and anomaly detection with risk score | M2 | M2 AI-02-G · M1 DB-02-G · M3 BE-02-L · M4 FE-02-H |
| F-06 | Advanced duplicate detection | M2 | M2 AI-02-F · M1 DB-02-G · M3 BE-02-L · M4 FE-02-H |
| F-07 | Financial forecasting and spending analysis | M2 | M2 AI-02-I · M1 DB-02-I · M3 BE-02-M · M4 FE-02-J |
| F-08 | Smart invoice/PO matching and supplier insights | M2 | M2 AI-02-H · M1 DB-02-G, DB-02-I · M3 BE-02-L, BE-02-M · M4 FE-02-H, FE-02-J |
| **Security & Management** | | | |
| F-09 | Owner / Admin / Manager / Employee roles and permission matrix | M3 | M3 BE-02-A · M1 DB-02-A · M4 FE-02-C · M6 QA-02-D |
| F-10 | Advanced employee and company management | M3 | M3 BE-02-E · M1 DB-02-A, DB-02-D · M4 FE-02-D |
| F-11 | User profiles and settings (incl. theme, notifications, security) | M4 | M4 FE-02-D · M3 BE-02-E · M1 DB-02-B |
| F-12 | Two-factor authentication (TOTP + recovery codes) | M3 | M3 BE-02-B · M1 DB-02-B · M4 FE-02-C |
| F-13 | Secure session management (refresh rotation, revocation, lockout) | M3 | M3 BE-02-C · M1 DB-02-B · M4 FE-02-C · M5 OPS-02-F (edge rate limits) |
| F-14 | Audit logs and AAA (tamper-evident accounting) | M3 | M3 BE-02-D · M1 DB-02-C · M4 FE-02-D |
| F-15 | Advanced approval workflow (limits, two-level, separation of duties, rejection) | M3 | M3 BE-02-F · M1 DB-02-D · M4 FE-02-I |
| F-16 | Multi-company data isolation (PostgreSQL Row-Level Security) | M1 | M1 DB-02-H · M3 BE-02-A · M6 QA-02-D |
| **Frontend & Business** | | | |
| F-17 | Complete UI/UX overhaul, dark mode, accessibility | M4 | M4 FE-02-A, FE-02-B |
| F-18 | Advanced dashboards, analytics and financial reports | M4 | M4 FE-02-F, FE-02-J · M3 BE-02-M · M1 DB-02-I |
| F-19 | Notifications and alerts (in-app) | M3 | M3 BE-02-G · M1 DB-02-E · M4 FE-02-E |
| F-20 | Document management improvements | M3 | M3 BE-02-H · M1 DB-02-E · M4 FE-02-F |
| F-21 | Durable background processing (job queue + worker) | M3 | M3 BE-02-K · M1 DB-02-E · M5 OPS-02-A |
| F-22 | Analytics data layer, demo dataset and performance dataset | M1 | M1 DB-02-I, DB-02-J · M2 AI-02-A (document renderer) |
| **DevOps & Quality** | | | |
| F-23 | Production deployment, HTTPS and continuous deployment | M5 | M5 OPS-02-A, -B, -C |
| F-24 | Server health and resource monitoring with alerts | M5 | M5 OPS-02-D · M3 BE-02-O (metrics endpoint) |
| F-25 | Backup and recovery (scheduled, encrypted, off-site, drilled) | M5 | M5 OPS-02-E · M1 DB-02-J |
| F-26 | Security hardening (host, containers, headers, scanning) and threat model | M5 | M5 OPS-02-F · M3 BE-02-O · M6 QA-02-E |
| F-27 | Performance optimization against measured targets | M5 | M5 OPS-02-I · M3 BE-02-O · M1 DB-02-K · M2 AI-02-K · M6 QA-02-F |
| F-28 | Complete automated testing and end-to-end integration testing | M6 | M6 QA-02-B…QA-02-G · every member's own tests |
| F-29 | User acceptance testing (incl. explainability study) | M6 | M6 QA-02-H · M4 support · all members observe |
| F-30 | UGRF research evaluation, paper, poster and live demonstration | M6 | M6 QA-02-J, QA-02-K · M2 AI-02-L (results) · M4 FE-02-M (visual design, video) · M5 OPS-02-J (demo environments) · M1 DB-02-J (demo data) |

---

## 5. Scope Decisions

### 5.1 MVP scope for large features (complete, not partial)

| Feature | Final-phase MVP scope (fully built and tested) | Why this scope |
|---|---|---|
| F-01 Improved extraction | Rules extractor stays the base. Add layout features from word boxes, a **logistic-regression candidate ranker** for header fields, and per-field **confidence calibration**. Models are stored as JSON (no pickle). | Explainable, trainable on a laptop in minutes, measurable through ablation. No GPU or paid API |
| F-02 Arabic OCR | Tesseract `ara+eng`, script detection, Arabic normalization (letters, Arabic-Indic digits, separators), Arabic label lexicon, Egyptian Gregorian month names, RTL value placement | Covers printed Arabic and bilingual invoices. Handwriting and Hijri dates are excluded |
| F-03 Explainability | For every extracted header field and line row: page, bounding box, source text, extraction method, confidence and **reason codes**. UI highlights the box on the page preview | Concrete, visual and testable (box accuracy can be measured on generated documents) |
| F-04 Copilot | Fixed catalogue of **13 intents** in English and Arabic. Intent classifier + slot extraction → **whitelisted, parameterised queries** (no generated SQL) → template answer with citations. No LLM required | Safe (no prompt injection, no data leaving the server), deterministic, evaluable |
| F-05 Anomalies | **8 explainable signals** (Section 6.9) → risk score 0–100 → risk level → workflow escalation | Rule/statistical methods give explanations and can be evaluated on labelled data |
| F-06 Duplicates | Existing exact rules + fuzzy supplier/number, probable duplicates (supplier + amount + date window), perceptual image hash and text similarity for re-scans | Measurable precision/recall against current exact-match baseline |
| F-07 Forecasting | Monthly spend per currency (company and top suppliers). Methods: last-value baseline, 3-month moving average, Holt linear smoothing. Choice by rolling backtest. 3-month forecast with 80% interval | Explainable, works with 6–18 months of data, no heavy libraries |
| F-08 Matching/suppliers | Ranked PO suggestions (score breakdown, line alignment); human confirmation always required. Supplier entity, normalized names, supplier profile KPIs, price-change detection | Builds on the existing matching service |
| F-13 Sessions | 15-minute access token + rotating refresh token in an httpOnly cookie + server-side session table + lockout and rate limiting | Industry-standard pattern; no Redis needed |
| F-14 Audit | Append-only table, per-company **hash chain**, integrity verification, viewer with filters, CSV export | Provides "Accounting" in AAA with tamper evidence |
| F-16 Isolation | Existing application scoping **plus** PostgreSQL Row-Level Security under a non-owner application role | Defence in depth; isolation holds even if a query forgets a filter |
| F-19 Notifications | In-app only, polling every 30 s, per-type preferences | Email/SMS needs paid or external services |
| F-21 Processing | PostgreSQL job table, `FOR UPDATE SKIP LOCKED` claiming, separate worker container, retries, stuck-job recovery | Removes the "not durable" limitation with no new infrastructure |
| F-23 Deployment | One Linux VM, Docker Compose, Caddy (automatic Let's Encrypt HTTPS), GHCR images, SSH deploy from GitHub Actions, staging + production compose projects | Fits a student budget (free credits/free tier) and is fully reproducible |
| F-24 Monitoring | Prometheus, Grafana, node-exporter, cAdvisor, postgres-exporter, blackbox-exporter, alert rules to a free webhook channel | Complete visibility at zero cost |

### 5.2 Explicit non-essential exclusions

These are deliberately **not** part of DocFlow AI v1.0. They are not "future work required for completion"; the product is complete without them. Where useful, the research paper mentions them as limitations.

| ID | Excluded | Reason / what the product does instead |
|---|---|---|
| X-01 | Email, SMS and push delivery | In-app notifications (F-19). Temporary passwords are shown once to the admin who created them |
| X-02 | Native mobile apps | Responsive web UI (≥ 360 px width) |
| X-03 | Full Arabic UI translation / RTL application layout | UI stays English. Arabic **document content** and Arabic copilot questions display correctly (`dir="auto"`, RTL fields) |
| X-04 | Currency conversion (FX rates) | All analytics are grouped per currency. Documents in a currency other than the company default need Admin/Owner approval |
| X-05 | ERP/accounting integrations, payments, bank data | Out of the project proposal |
| X-06 | Live paid LLM evaluation (Gemini) | LLM mode remains optional and **off by default**; all research results use offline modes. The 3 live tests stay skipped by design |
| X-07 | One user belonging to several companies; company switching | One account = one company. Isolation between many companies is required (F-16) |
| X-08 | SSO / OAuth / LDAP | Password + TOTP 2FA |
| X-09 | Kubernetes, multi-node high availability, auto-scaling | Single VM with documented RPO/RTO, backups and rollback |
| X-10 | Centralised log aggregation (Loki/ELK) | Structured JSON logs with rotation + Grafana metrics |
| X-11 | WebSockets / server push | Polling (notifications 30 s, processing status 2–5 s) |
| X-12 | Goods-receipt (three-way) matching | Two-way invoice ↔ PO matching (F-08) |
| X-13 | GPU / deep-learning model training | Classical ML (logistic regression) and statistics |
| X-14 | Handwritten documents; Hijri calendar dates; document types other than invoice and PO | Printed invoices and POs, Gregorian dates |
| X-15 | Company deletion and full self-service data export | Owner can deactivate users; operators handle company removal manually by documented procedure |

---

## 6. Cross-Cutting Decisions (Binding for All Members)

### 6.1 Roles

| Role | Who | Key powers |
|---|---|---|
| OWNER | Exactly one active per company; the person who registers the company | Everything an Admin can do + manage Admins, transfer ownership, reset Admin 2FA |
| ADMIN | Trusted administrators | Manage Managers and Employees, company settings and approval policy, audit log, approve without amount limit (subject to two-level rule) |
| MANAGER | Team leads / finance approvers | Approve or reject up to their personal `approval_limit`, resolve duplicate and anomaly flags, analytics, reports, full copilot |
| EMPLOYEE | Data-entry staff | Upload, review, correct, mark reviewed, comment, link PO matches, document-search copilot intents |

**Migration rule:** in each existing company the earliest-created active ADMIN becomes OWNER; other ADMINs stay ADMIN; EMPLOYEEs stay EMPLOYEE.

### 6.2 Permission matrix (single source of truth: `backend/app/core/permissions.py`)

| Permission | OWNER | ADMIN | MANAGER | EMPLOYEE |
|---|:-:|:-:|:-:|:-:|
| `documents:upload`, `documents:view`, `documents:edit`, `documents:review`, `documents:comment` | ✓ | ✓ | ✓ | ✓ |
| `matches:manage` (link/unlink PO) | ✓ | ✓ | ✓ | ✓ |
| `flags:resolve` (duplicates, anomalies) | ✓ | ✓ | ✓ | — |
| `documents:approve`, `documents:reject` | ✓ | ✓ | ✓ (≤ own limit) | — |
| `documents:archive`, `documents:restore` | ✓ | ✓ | ✓ | — |
| `exports:create`, `reports:view`, `reports:export` | ✓ | ✓ | ✓ | — |
| `analytics:view` (dashboards beyond "my work", forecast, suppliers, financial copilot intents) | ✓ | ✓ | ✓ | — |
| `users:manage` (Managers, Employees) | ✓ | ✓ | — | — |
| `users:manage_admins`, `company:transfer_ownership`, `users:reset_admin_mfa` | ✓ | — | — | — |
| `company:settings` (profile, approval policy, security policy) | ✓ | ✓ | — | — |
| `audit:view`, `audit:export`, `audit:verify` | ✓ | ✓ | — | — |
| `profile:self` (own profile, password, 2FA, sessions, preferences) | ✓ | ✓ | ✓ | ✓ |

Rules: permissions are checked **only on the server** (the UI hides what the user cannot do, but security never depends on it). Every denied request returns `403` with code `PERMISSION_DENIED` and is written to the audit log.

### 6.3 Document status model (v2)

```text
UPLOADED → PROCESSING → PENDING_REVIEW → REVIEWED → APPROVED
                              ↑              │
                              │              └→ REJECTED ──(edit or reopen)──┐
                              └──────────────────────────────────────────────┘
Any non-APPROVED status → ARCHIVED flag (soft delete, restorable). APPROVED documents cannot be archived.
DUPLICATE stays as today (confirmed duplicate).
```

* New status: `REJECTED` (reason required, minimum 10 characters).
* Partial approvals are stored as **approval steps**; the document stays `REVIEWED` and shows "Approval 1 of 2".
* Any field edit increases `revision` and **invalidates previous approval steps**.
* Archiving is a flag (`archived_at`, `archived_by`), not a status, so the status history stays intact.

### 6.4 Approval policy (company settings, editable by Owner/Admin)

| Setting | Default | Meaning |
|---|---|---|
| `manager approval_limit` (per Manager user) | 10,000 | A Manager may approve documents with total ≤ limit |
| `dual_approval_threshold` | 50,000 | Total ≥ threshold needs **two approvals by two different users**; the final approval must come from Admin or Owner |
| `enforce_separation_of_duties` | true | The uploader and the user who marked the document reviewed cannot approve it |
| High-risk rule (fixed) | — | Risk level HIGH (F-05) requires Admin/Owner for the final approval, regardless of amount |
| Foreign-currency rule (fixed) | — | Currency ≠ company default currency requires Admin/Owner approval (no FX conversion, X-04) |
| `require_2fa_for_privileged` | true in production, false in local seeds | Owner and Admin must enrol 2FA before using the application |
| `duplicate_window_days` | 3 | Date window for probable-duplicate detection |

Existing approval preconditions stay: status REVIEWED, required fields present, no unacknowledged ERROR issues, no unresolved duplicate flags, no stale PO match. New precondition: no unresolved HIGH anomaly without a resolution note.

### 6.5 Authentication and session design

| Element | Decision |
|---|---|
| Passwords | Argon2 (`pwdlib`, existing). Minimum 12 characters; rejected if in the bundled common-password list (top 10,000, offline file). Change requires the current password |
| Login | Step 1: email + password → if 2FA enabled, returns a 5-minute single-purpose `mfa_token`. Step 2: TOTP code or recovery code → session |
| 2FA | TOTP (RFC 6238, 30 s, 6 digits, ±1 step), `pyotp`; QR code generated server-side (`segno`, SVG); 10 single-use recovery codes, stored hashed. TOTP secrets encrypted at rest (Fernet key from `MFA_ENCRYPTION_KEY`) |
| Access token | JWT, **15 minutes**, held in memory by the frontend, contains `sub`, `company_id`, `role`, `sid` |
| Refresh token | Opaque random 256-bit value in an `httpOnly; Secure; SameSite=Strict; Path=/auth` cookie; stored **hashed** in `user_sessions`; **rotated on every use**; reuse of an old token revokes the whole session |
| Session limits | Idle timeout 30 min; absolute lifetime 8 h (keeps the original 8-hour rule) |
| CSRF | Double-submit token (`csrf_token` cookie + `X-CSRF-Token` header) on `/auth/refresh` and `/auth/logout` |
| Revocation | Logout, logout-all, password change, 2FA reset, deactivation and role change revoke sessions. Every request checks that `sid` is still active |
| Lockout | 5 failed logins per account in 15 min → locked 15 min (audited, user notified). Per-IP limit 20 auth requests/min in the app **and** at the reverse proxy |

### 6.6 Tenant isolation

* The application connects as `docflow_app` (no ownership, no `BYPASSRLS`). Migrations run as `docflow_owner`.
* Every request opens a transaction and runs `SET LOCAL app.company_id = '<uuid>'`.
* Every tenant table has `ENABLE` + `FORCE ROW LEVEL SECURITY` with a policy `company_id = current_setting('app.company_id')::uuid`.
* Login, registration and job claiming use narrow `SECURITY DEFINER` functions (Section 9, DB-02-H). They are the only cross-tenant entry points.

### 6.7 AI contract v2 (additive to the current contract)

`process_document` keeps its signature and existing fields. Version 2 adds:

```json
{
  "contract_version": 2,
  "language": "ar",                    // "en" | "ar" | "mixed"
  "ocr_engine": {"name": "tesseract", "languages": "ara+eng", "model": "tessdata"},
  "fields": {
    "total_amount": {
      "value": "11400.00",
      "confidence": 0.93,               // calibrated (F-01)
      "raw_confidence": 0.88,
      "method": "OCR_RANKER",           // PDF_TEXT_RULE | PDF_TEXT_RANKER | OCR_RULE | OCR_RANKER | LLM
      "reasons": ["LABEL_MATCH_TOTAL", "ARITHMETIC_CONSISTENT", "OCR_WORD_CONF_HIGH"],
      "evidence": [{"page": 1, "bbox": [0.62, 0.81, 0.79, 0.84], "text": "11,400.00"}]
    },
    "po_reference": {"value": "PO-2026-031", "confidence": 0.9, "...": "..."}
  },
  "line_items": [{"...": "existing fields", "evidence": [{"page": 1, "bbox": [0.08, 0.40, 0.92, 0.43]}]}]
}
```

* `bbox` is normalized to the page (0–1, origin top-left) so it is independent of render resolution.
* Reason codes are a closed list owned by M2 (`docs/ai/reason-codes.md`); the UI maps codes to English text.
* New field: `po_reference` (PO number printed on an invoice), used by F-08.
* Pure intelligence functions (duplicates, anomalies, matching, forecasting, copilot language understanding, supplier normalization) live in `ai/intelligence/`, take plain Python inputs, never access the database or the network, and are deterministic.

### 6.8 Notification events

| Code | Event | Recipients |
|---|---|---|
| N1 / N2 | Processing finished / failed | Uploader |
| N3 | Document reviewed and waiting for approval | Users allowed to approve it |
| N4 | Second (final) approval needed | Admins and Owner |
| N5 / N6 | Approved / Rejected (with reason) | Uploader and reviewer |
| N7 | Duplicate suspected | Uploader, Managers |
| N8 | High-risk anomaly | Admins and Owner |
| N9 | Security: new session from a new device, password changed, 2FA enabled/disabled, account locked | The affected user |
| N10 | Your role or approval limit changed / account reactivated | The affected user |

### 6.9 Anomaly signals (F-05)

| Code | Signal | Rule (defaults) | Severity |
|---|---|---|---|
| A1 `AMOUNT_OUTLIER` | Total unusual for this supplier | Robust z-score `abs(x − median) / (1.4826·MAD) > 3.5`, ≥ 5 prior approved invoices | HIGH |
| A2 `PRICE_INCREASE` | Unit price rise for the same item | ≥ 20% above the last approved price from the same supplier, or above the matched PO price | MEDIUM |
| A3 `SPLIT_INVOICE` | Possible splitting to avoid approval | ≥ 2 invoices, same supplier, within 7 days, each below the approver limit, together above it | HIGH |
| A4 `ROUND_AMOUNT` | Suspiciously round total | Total is a multiple of 1,000 and the invoice has no line items | LOW |
| A5 `DATE_ANOMALY` | Impossible or unusual date | Date in the future, > 365 days before upload, or invoice date before its PO date | MEDIUM |
| A6 `NEW_SUPPLIER_HIGH_VALUE` | First invoice from a supplier is large | No prior documents and total above the company's 90th percentile | MEDIUM |
| A7 `TAX_RATE_CHANGE` | Effective tax rate differs from supplier history | Difference > 1 percentage point from the supplier's most common rate | LOW |
| A8 `HIGH_CONFIDENCE_OVERRIDE` | Human changed a value the AI was very sure about | Edited field had calibrated confidence ≥ 0.95 and evidence | MEDIUM |

Risk score = min(100, 40·HIGH + 20·MEDIUM + 10·LOW) over unresolved signals. Levels: 0–24 LOW, 25–59 MEDIUM, ≥ 60 HIGH. Every signal stores a human-readable explanation and the values used.

### 6.10 Copilot intent catalogue (F-04)

| # | Intent | Example (EN) | Example (AR) | Permission |
|---|---|---|---|---|
| 1 | `total_spend` | How much did we spend last quarter? | كم أنفقنا في الربع الأخير؟ | analytics:view |
| 2 | `top_suppliers` | Top 5 suppliers this year | أكبر ٥ موردين هذا العام | analytics:view |
| 3 | `monthly_trend` | Show monthly spending for 2026 | اعرض الإنفاق الشهري لعام ٢٠٢٦ | analytics:view |
| 4 | `forecast` | What will we spend next month? | ما المتوقع إنفاقه الشهر القادم؟ | analytics:view |
| 5 | `compare_periods` | Compare March and April spending | قارن إنفاق مارس وأبريل | analytics:view |
| 6 | `supplier_profile` | Tell me about Nile Supplies | معلومات عن مورد النيل للتوريدات | analytics:view |
| 7 | `price_change` | Did any prices increase this month? | هل زادت أي أسعار هذا الشهر؟ | analytics:view |
| 8 | `anomalies` | Show high-risk invoices | اعرض الفواتير عالية المخاطر | analytics:view |
| 9 | `duplicates` | Any suspected duplicates? | هل توجد فواتير مكررة؟ | documents:view |
| 10 | `unmatched_invoices` | Which invoices have no PO? | ما الفواتير بدون أمر شراء؟ | documents:view |
| 11 | `documents_by_status` | How many invoices are waiting for approval? | كم فاتورة تنتظر الاعتماد؟ | documents:view |
| 12 | `find_documents` | Invoices from Delta over 5,000 in May | فواتير دلتا أكثر من ٥٠٠٠ في مايو | documents:view |
| 13 | `my_tasks` | What is waiting for me? | ما المهام المطلوبة مني؟ | documents:view |

Unsupported or low-confidence questions (intent confidence < 0.6) return a polite "I can answer questions about…" message with suggestions. Every answer that uses data includes citations (document IDs or the aggregate's filter), the period and currency used, and an "How this was calculated" note.

### 6.11 Technology additions (approved list)

| Area | Addition | Owner |
|---|---|---|
| AI | `scikit-learn` (training only; runtime uses JSON weights), `rapidfuzz`, `imagehash` (or a 40-line dHash), Tesseract `ara` traineddata | M2 |
| Backend | `pyotp`, `segno`, `cryptography` (Fernet), `prometheus-fastapi-instrumentator`, `pytest-cov` | M3 |
| Frontend | `recharts`, `otplib` (E2E helper only), `@axe-core/playwright` (QA), `vitest` coverage (`@vitest/coverage-v8`) | M4 / M6 |
| DevOps | Caddy 2, Prometheus, Grafana, node-exporter, cAdvisor, postgres-exporter, blackbox-exporter, Trivy, gitleaks, pip-audit, `@mermaid-js/mermaid-cli` (pinned) | M5 |
| QA | k6 (load), OWASP ZAP baseline (Docker image), Playwright Firefox + WebKit | M6 |

Anything outside this list needs the change-control process (Section 15.3). All additions must be free and open-source and must not send data to third parties.

### 6.12 Quality and performance targets

| Area | Target |
|---|---|
| API reads (list, detail, dashboard) | p95 < 500 ms at 20 concurrent users on the production VM |
| Copilot answer | p95 < 1.5 s |
| Processing | 1-page searchable PDF p95 ≤ 5 s; 1-page scanned/photo document p95 ≤ 20 s; 30-document burst fully processed ≤ 10 min, 0 jobs lost |
| Errors under load | < 1% non-4xx errors |
| Frontend | Lighthouse Performance ≥ 80 and Accessibility ≥ 90 on login, dashboard, documents, review; initial JS ≤ 350 KB gzip (route-level code splitting) |
| Accessibility | 0 serious/critical axe violations on all main pages, light and dark |
| Coverage (measured) | Backend ≥ 85% lines; `ai/` ≥ 85% lines (new `ai/intelligence/` ≥ 90%); frontend ≥ 75% statements |
| Availability during UGRF week | Uptime ≥ 99% measured by blackbox monitoring |
| Recovery | RPO ≤ 24 h, RTO ≤ 1 h (drilled) |
| Security | 0 open Critical/High findings (ZAP, Trivy fixable, pip-audit, npm audit, gitleaks, manual review) |

---

## 7. Research Plan (UGRF)

### 7.1 Research title (working)

**"Explainable, Bilingual Document Intelligence for SME Accounts Payable: Layout-Aware Extraction, Evidence Grounding and Risk Detection in DocFlow AI"**

### 7.2 Research questions, metrics and targets

| RQ | Question | Metric(s) | Baseline | Target (acceptance gate) | Owner |
|---|---|---|---|---|---|
| RQ1 | Does layout-aware ranking improve extraction over the rules baseline, in English and Arabic? | Header field accuracy, document exact match, line-item row F1; 95% bootstrap CI; McNemar test on document correctness | Current rules (AI-01) | English held-out header accuracy ≥ 95%; Arabic held-out ≥ 85%; **no regression** on the original 21-document set (header 100%, row F1 ≥ 94.4%) | M2 |
| RQ2 | Are confidence scores trustworthy after calibration? | Expected Calibration Error (10 bins), high-confidence error rate (wrong values with confidence ≥ 0.80) | Uncalibrated scores | ECE ≤ 0.05; high-confidence error rate ≤ 1% on the held-out test set | M2 |
| RQ3 | Is the evidence correct, and does highlighting help reviewers? | % fields with evidence; IoU ≥ 0.5 rate vs generator boxes; UAT study: time-to-verify and error-detection rate with vs without highlighting | — | Evidence on ≥ 98% of extracted fields; IoU ≥ 0.5 for ≥ 90%; user study executed and reported (exploratory, n ≥ 6) | M2 (metrics), M6 (study) |
| RQ4 | How accurate is explainable anomaly detection? | Precision, recall, F1 per signal and overall; false-positive rate on clean invoices | — | Overall F1 ≥ 0.80; FPR ≤ 5% | M2 |
| RQ5 | Does advanced duplicate detection beat exact matching? | Precision/recall on labelled pairs (incl. re-scans) | Existing exact rules | Recall ≥ 0.90 with precision ≥ 0.90; recall higher than baseline | M2 |
| RQ6 | How often is the right PO suggested? | Top-1 and top-3 accuracy | Existing candidate list | Top-1 ≥ 90%, top-3 ≥ 98% | M2 |
| RQ7 | Which forecasting method fits small-company spend data? | sMAPE / MAE by rolling-origin backtest | Last-value baseline | Selected method never worse than baseline on the benchmark; results reported per series type | M2 |
| RQ8 | Can a non-LLM copilot answer bilingual finance questions reliably and safely? | Intent accuracy, slot accuracy, answer correctness, citation correctness, cross-tenant leakage tests | — | Intent ≥ 90% and answer correctness ≥ 90% on the held-out set (EN and AR each ≥ 85%); 100% correct citations; 0 leakage | M2 (metrics), M6 (leakage) |
| RQ9 | Is the product usable? | SUS score, task success rate, time on task | — | Mean SUS ≥ 70; task success ≥ 85% | M6 |

If a target is missed after the F3 evaluation, the Feature Owner must (1) analyse the errors, (2) fix the cause within F4, (3) re-run. Results are always reported as measured; **numbers are never adjusted or selected after the fact**.

### 7.3 Datasets (all fictional; no real company or personal data)

| Dataset | Size | Purpose | Owner |
|---|---|---|---|
| D0 Regression set | Existing 21 documents | No-regression gate | M2 |
| D1 New English layouts | 30 generated documents (10 new templates, 3 per template + degradations) | Train/dev/test for RQ1–RQ3 | M2 |
| D2 Arabic and bilingual | 40 generated documents (30 Arabic, 10 bilingual; 15 scanned/photo-degraded) | RQ1–RQ3 Arabic | M2 |
| D3 External hand-made set | 24 documents (**4 per team member**), made in Word/Excel/Google Docs templates and phone photos of printouts, English and Arabic | Held-out only; reduces generator bias | M2 (curation), all members create |
| D4 Anomaly histories | 3 synthetic companies × 18 months, ≥ 1,000 clean invoices, ≥ 150 labelled injected anomalies (all 8 types) | RQ4 | M2 |
| D5 Duplicate pairs | ≥ 200 pairs (≥ 100 true duplicates incl. re-scans via `stress_evaluate.py` degradations, ≥ 100 hard negatives) | RQ5 | M2 |
| D6 Matching set | ≥ 100 invoices with ground-truth POs among ≥ 60 POs incl. distractors | RQ6 | M2 |
| D7 Forecast series | ≥ 30 synthetic monthly series (trend/season/noise mixes) + the demo company | RQ7 | M2 |
| D8 Copilot questions | 200 questions (100 EN, 100 AR). **Training half written by M2; held-out half written by M4 and M6** (different authors, no shared templates) | RQ8 | M2 (train), M4 + M6 (test) |

**Split rule:** generated sets are split by template into train 50% / dev 20% / test 30%. The test split, D3 and D8-test are **frozen and hashed (SHA-256 manifest) at milestone IM2** and are never used for tuning. All random seeds are fixed and recorded.

### 7.4 Research deliverables

* `docs/research/methodology.md` — protocol, datasets, splits, metrics, statistics (M2, reviewed by M6), frozen at IM2.
* `ai-eval/results/final/` — machine-generated JSON + Markdown results for RQ1–RQ8 (M2).
* `docs/research/ai-evaluation-report.md` — results, ablations, error analysis, limitations (M2).
* `docs/research/usability-study.md` — UAT, SUS, explainability study (M6).
* `docs/ugrf/` — abstract, short paper, poster, slides, demo script, Q&A, evidence pack (M6 lead; Section 17).

---

## 8. Schedule, Milestones and Handoffs

### 8.1 Calendar

The final phase lasts **8 weeks**, in five sprints. At kickoff the team fixes real dates by counting back from the UGRF submission date. **Code freeze (IM5) is at least 7 days before the UGRF demonstration.** If fewer than 8 weeks remain, the team shortens sprint length proportionally and adds parallel pairing, but does **not** remove scope; Section 18 lists the mitigation.

| Sprint | Weeks | Theme | Ends with |
|---|---|---|---|
| F1 | W1–W2 | Contracts, security foundation, infrastructure | **IM1** — Contracts frozen; staging live over HTTPS with the current app; CI green on GitHub |
| F2 | W3–W4 | Core security, workflow and AI v2 integration | **IM2** — Roles, 2FA, sessions, audit, approvals, RLS, AI v2 with evidence and Arabic work end to end on staging; research test sets frozen |
| F3 | W5–W6 | Intelligence, analytics and UI completion | **IM3** — Feature freeze: every feature F-01…F-24 integrated on staging; first full research evaluation |
| F4 | W7 | Hardening, performance, security, documentation | **IM4** — Release candidate `v1.0.0-rc.1` on production; all automated suites green; final research numbers |
| F5 | W8 | UAT, release, UGRF preparation | **IM5** — `v1.0.0` tagged and deployed; UAT reported; UGRF package complete; Final Acceptance Checklist signed |

### 8.2 Parallel work lanes

```text
Week:        W1      W2   | W3      W4   | W5      W6   | W7    | W8
M1 DB     [schema v2 core ][RLS+schema rest][views+perf ][tune  ][support/demo data]
M2 AI     [contract+data  ][ranker+AR+evid ][intell.+copilot ][final eval][paper]
M3 BE     [RBAC sess 2FA  ][approval notif ][intell. APIs ][harden][fixes]
M4 FE     [design+auth UI ][mgmt+review UI ][dash+copilot ][a11y  ][manual+poster]
M5 OPS    [VM+HTTPS+CI    ][CD+monit+backup][hardening   ][prod RC][demo kits]
M6 QA     [plan+trace+data][int/sec tests  ][E2E+load+ZAP][regress][UAT+UGRF]
             IM1 ─────────────── IM2 ──────────────── IM3 ──── IM4 ──── IM5
```

### 8.3 Handoff calendar (who delivers what to whom)

| ID | Deliver | From → To | Due |
|---|---|---|---|
| H-01 | Schema v2 design (ERD draft, table list, migration plan) | M1 → M3, M2, M6 | W1 end |
| H-02 | AI contract v2 + sample JSON for 6 documents (EN, AR, mixed, failed) | M2 → M3, M4, M6 | W1 end |
| H-03 | OpenAPI v2 draft + permission matrix code + mock responses | M3 → M4, M6 | W2 mid |
| H-04 | Staging URL over HTTPS, deployment env contract, CI green | M5 → all | W2 end (IM1) |
| H-05 | Migrations 100–107 (roles, user security, sessions, login attempts, settings, audit, approvals, jobs) | M1 → M3 | W2 end |
| H-06 | Requirement IDs, master test plan v2, RBAC test matrix | M6 → all | W2 end |
| H-07 | Migration 110: RLS enabled + SECURITY DEFINER auth/job functions | M1 → M3 | W3 end |
| H-08 | Extraction v2 (ranker, calibration, Arabic, evidence) in `ai/` | M2 → M3 | W4 mid |
| H-09 | Auth v2, users, approvals, audit, notifications APIs on staging | M3 → M4, M6 | W4 end (IM2) |
| H-10 | Migrations 120–131 (suppliers, extraction v2 and evidence, flags v2, anomalies, suggestions, notifications, document management, analytics views, indexes) | M1 → M3 | W4 end |
| H-11 | `ai/intelligence` v1: duplicates, anomalies, matching, supplier normalization | M2 → M3 | W4 end |
| H-12 | Monitoring stack and scheduled backups live on staging | M5 → M6 | W4 end |
| H-13 | Forecasting + copilot language understanding | M2 → M3 | W5 end |
| H-14 | Analytics, forecast, supplier, report and copilot APIs | M3 → M4, M6 | W6 mid |
| H-15 | Demo dataset seed + performance dataset seed | M1 → M5, M6 | W6 mid |
| H-16 | All UI features integrated against staging | M4 → M6 | W6 end (IM3) |
| H-17 | Production environment + `v1.0.0-rc.1` | M5 → M6 | W7 end (IM4) |
| H-18 | Final research results and figures | M2 → M6, M4 | W7 end |
| H-19 | UAT results and release-readiness decision | M6 → all | W8 mid |
| H-20 | Demo environments (online prod, offline laptop kit, video) | M5, M4 → M6 | W8 mid |

### 8.4 Critical path

`H-01 schema design → H-05 migrations → BE-02 auth/RBAC → H-09 → FE-02 auth/management UI → E2E` and `H-02 contract → H-08 extraction v2 → evidence UI → research test (H-18)`. Any delay on these items is raised the same day in the team channel and on the board.

### 8.5 Definition of a completed handoff

A handoff is complete only when: (1) the code is merged into `dev` through a reviewed PR with green CI; (2) it is deployed to staging (for runtime items); (3) the receiver has confirmed in the PR or the board card that they can use it; (4) the relevant documentation is updated.

### 8.6 Fallbacks so one blocked item cannot stop the release

| Risky item | Fallback (still complete, still tested) |
|---|---|
| No public VM by W1 end | Use any team/university machine + **Cloudflare Tunnel** (free) for public HTTPS; same compose files |
| Ranker does not beat rules on dev split | Ship rules + calibration + Arabic + evidence (all still required); report the negative result for RQ1 honestly |
| Arabic `tessdata` accuracy too low | Switch to `tessdata_best` Arabic model (measured trade-off documented) |
| RLS causes regressions late | RLS is built in F2 (not later) so there is time; tests in DB-02-H and QA-02-D catch them early |
| Venue internet fails at UGRF | Offline laptop kit with HTTPS (mkcert) + recorded demo video (OPS-02-J, FE-02-M) |

---

## 9. M1 — Database Engineer — Final Assignment (DB-02)

**Schema v2 for Security, Workflow and Intelligence, Row-Level Security, Analytics Views, Demo and Performance Data, Query Optimization**

**Assigned Role:** Database Engineer (M1)  
**Sprints:** F1 (schema v2 core) · F2 (RLS + remaining schema) · F3 (analytics + datasets) · F4 (tuning) · F5 (demo support)  
**Priority:** Critical — every other member depends on schema v2  
**Feature Owner of:** F-16 Multi-company isolation (RLS), F-22 Analytics data layer and datasets  
**Primary Handoffs:** M3 (all migrations, functions, views), M5 (roles, backup scope, demo data), M6 (datasets, isolation tests)  
**Reviewers:** M3 (every migration), M6 (tests), M5 (role/credential changes)

### 9.1 Final Task Objectives

1. Extend the existing 17-migration schema with **reversible** migrations `100`–`131` that support every new feature, without breaking existing data or tests.
2. Make tenant isolation **enforced by the database** through Row-Level Security under a non-owner application role.
3. Provide a tamper-evident, append-only audit store.
4. Provide the analytics views used by dashboards, reports, forecasting, supplier insights and the copilot.
5. Provide a deterministic demo dataset (realistic 18-month history) and a performance dataset.
6. Keep every query used by the product within the performance targets (Section 6.12).

### 9.2 Detailed Features and Implementation Requirements

#### DB-02-A — Four roles and Owner rule (F-09, F-10) — P0, F1

* Migration `100_roles_owner.sql`:
  * Replace `ck_users_role` with `role IN ('OWNER','ADMIN','MANAGER','EMPLOYEE')`.
  * Backfill: in each company, the earliest-created active ADMIN becomes OWNER (Section 6.1).
  * Partial unique index: one active OWNER per company (`UNIQUE (company_id) WHERE role='OWNER' AND is_active`).
  * Add `users.approval_limit NUMERIC(14,2) NULL` with check `approval_limit IS NULL OR approval_limit >= 0`; it is required (not null) when role = MANAGER (check constraint).
  * Down migration maps OWNER/MANAGER back to ADMIN/EMPLOYEE and restores the old constraint.
* Trigger or constraint preventing deactivation of the last active OWNER.

**Acceptance:** after migrating the seed database, every company has exactly one OWNER; creating a second active OWNER fails; rollback + re-apply passes.

#### DB-02-B — User security, profile and sessions (F-11, F-12, F-13) — P0, F1

* `101_user_profile_security.sql` adds to `users`: `full_name` (if not present), `phone`, `theme_preference` (`LIGHT|DARK|SYSTEM`, default SYSTEM), `mfa_enabled`, `mfa_secret_encrypted BYTEA`, `mfa_enrolled_at`, `password_changed_at`, `must_change_password`, `failed_login_count`, `locked_until`, `last_login_at`.
* Table `user_recovery_codes` (`id`, `company_id`, `user_id`, `code_hash`, `used_at`), composite FK to users.
* `102_user_sessions.sql`: `user_sessions` (`id` = sid, `company_id`, `user_id`, `refresh_token_hash` unique, `previous_token_hash`, `family_id`, `user_agent`, `ip_address INET`, `created_at`, `last_used_at`, `idle_expires_at`, `absolute_expires_at`, `revoked_at`, `revoked_reason`). Index on `(user_id) WHERE revoked_at IS NULL`.
* `103_login_attempts.sql`: `login_attempts` (`id`, `email_normalized`, `ip_address`, `succeeded`, `attempted_at`) with index `(email_normalized, attempted_at DESC)` and `(ip_address, attempted_at DESC)`; retention function deleting rows older than 30 days.
* `user_notification_preferences` (`user_id`, `event_code`, `in_app_enabled`) — created in `125` together with notifications.

Never store plaintext secrets: only hashes (refresh tokens, recovery codes) or encrypted values (TOTP secret).

#### DB-02-C — Tamper-evident audit log (F-14) — P0, F1

* `105_audit_logs.sql`: `audit_logs` (`id BIGINT identity`, `company_id` (nullable only for platform events such as failed login with unknown email), `actor_user_id`, `actor_role`, `action` (e.g. `document.approve`), `entity_type`, `entity_id`, `outcome` (`SUCCESS|DENIED|FAILURE`), `ip_address`, `user_agent`, `request_id`, `details JSONB`, `created_at`, `prev_hash BYTEA`, `row_hash BYTEA`).
* Append-only: `BEFORE UPDATE OR DELETE` trigger raises an exception; `docflow_app` gets `INSERT, SELECT` only.
* Hash chain per company: a `BEFORE INSERT` trigger takes a transaction advisory lock on the company, reads the last `row_hash`, and sets `row_hash = sha256(prev_hash || canonical text of the row)` (`pgcrypto` `digest`).
* Function `verify_audit_chain(company_id) RETURNS TABLE(valid boolean, first_broken_id bigint, checked bigint)`.
* Indexes: `(company_id, created_at DESC)`, `(company_id, action)`, `(company_id, actor_user_id)`, `(company_id, entity_type, entity_id)`.
* Retention: documented as 1 year minimum; no automatic deletion in v1.0.

#### DB-02-D — Company settings and approval workflow (F-10, F-15) — P0, F1

* `104_company_settings.sql`: `company_settings` (1:1 with companies): `default_currency` (CHAR(3)), `dual_approval_threshold`, `enforce_separation_of_duties`, `require_2fa_for_privileged`, `duplicate_window_days`, `updated_by`, `updated_at`. Backfill a row for every company with the defaults in Section 6.4.
* `106_approval_workflow.sql`:
  * Add `REJECTED` to `ck_documents_status`; add `rejected_by`, `rejected_at`, `rejection_reason` (check: reason length ≥ 10 when REJECTED).
  * `approval_steps` (`id`, `company_id`, `document_id`, `step_number`, `decision` `APPROVE|REJECT`, `decided_by`, `decided_role`, `document_revision`, `comment`, `decided_at`), unique `(document_id, document_revision, step_number)`, unique `(document_id, document_revision, decided_by)` (one decision per user per revision).
  * Keep `ck_documents_approved_has_approver` valid (final approver stored in `approved_by`).
* Update `v_dashboard_counts` for `REJECTED` and archived documents (see DB-02-I).

#### DB-02-E — Jobs, notifications and document management (F-19, F-20, F-21) — P0, F1/F2

* `107_processing_jobs.sql`: `processing_jobs` (`id`, `company_id`, `document_id`, `kind` `EXTRACT|REPROCESS`, `status` `QUEUED|RUNNING|SUCCEEDED|FAILED|DEAD`, `attempts`, `max_attempts` default 3, `run_after`, `locked_by`, `locked_at`, `last_error` (truncated, no document content), `created_at`, `finished_at`). Partial index `(run_after) WHERE status='QUEUED'`.
* `125_notifications.sql`: `notifications` (`id`, `company_id`, `user_id`, `event_code`, `title`, `body`, `entity_type`, `entity_id`, `created_at`, `read_at`), index `(user_id, read_at, created_at DESC)`; and `user_notification_preferences`.
* `126_document_management.sql`: `documents.archived_at`, `archived_by` (check: not allowed when status = APPROVED); `document_comments` (`id`, `company_id`, `document_id`, `author_id`, `body` ≤ 2,000 chars, `created_at`, `edited_at`, `deleted_at`).

#### DB-02-F — Extraction v2 persistence (F-02, F-03, F-01 research data) — P0, F2

`121_extraction_v2.sql`:

* `documents.language` (`en|ar|mixed`, nullable until processed); `invoices.po_reference TEXT`.
* `extraction_evidence` (`id`, `company_id`, `document_id`, `target` `FIELD|LINE_ITEM`, `field_name`, `line_item_id` nullable, `page`, `bbox_x0`, `bbox_y0`, `bbox_x1`, `bbox_y1` (each `NUMERIC(6,5)` between 0 and 1, x0<x1, y0<y1), `source_text`, `method`, `confidence`, `raw_confidence`, `reasons TEXT[]`, `extraction_run` (increments on reprocess)).
* `field_corrections` (`id`, `company_id`, `document_id`, `field_name`, `ai_value`, `ai_confidence`, `human_value`, `corrected_by`, `corrected_at`) — the research and anomaly (A8) record of human corrections.

#### DB-02-G — Suppliers and intelligence results (F-05, F-06, F-08) — P0, F2

* `120_suppliers.sql`: `suppliers` (`id`, `company_id`, `display_name`, `normalized_key`, `created_at`), unique `(company_id, normalized_key)`. Add nullable `supplier_id` to `invoices` and `purchase_orders` with composite FK; backfill by exact normalized name (the normalization rule is provided by M2 as a SQL-equivalent specification; M1 implements a conservative SQL version for backfill only).
* `122_duplicate_flags_v2.sql`: extend the basis check with `SAME_CONTENT` and `PROBABLE_DUPLICATE`; add `similarity_score NUMERIC(4,3)`, `explanation JSONB`. Keep existing values (`SAME_SUPPLIER_AND_NUMBER`, `SAME_FILE`) and the API↔DB name mapping documented in `docs/backend/business-rules.md`.
* `123_anomaly_flags.sql`: `anomaly_flags` (`id`, `company_id`, `document_id`, `code` (A1–A8 codes), `severity`, `explanation`, `evidence JSONB`, `status` `OPEN|RESOLVED|DISMISSED`, `resolution_note`, `resolved_by`, `resolved_at`, `detected_at`), unique open flag per `(document_id, code)`; `documents.risk_score SMALLINT`, `documents.risk_level`.
* `124_match_suggestions.sql`: `po_match_suggestions` (`id`, `company_id`, `invoice_document_id`, `po_document_id`, `rank`, `score`, `breakdown JSONB`, `created_at`, `dismissed_at`).
* Every table above has RLS from creation (rule from DB-02-H).

#### DB-02-H — Row-Level Security and database roles (F-16) — P0, F2 (Feature Owner)

`110_row_level_security.sql` and the rule "every later tenant table ships with its policy":

1. Roles: `docflow_owner` (owns objects, runs migrations), `docflow_app` (application, `NOLOGIN` group + login user, no `BYPASSRLS`), `docflow_readonly` (monitoring/backups as needed). Passwords are never in migrations; M5 creates login users from secrets.
2. For every tenant table (`companies`, `users`, `documents`, `invoices`, `invoice_items`, `purchase_orders`, `po_items`, `po_matches`, `validation_issues`, `duplicate_flags`, and every table from `100`–`126`): `ENABLE ROW LEVEL SECURITY`, `FORCE ROW LEVEL SECURITY`, policy `USING (company_id = current_setting('app.company_id', true)::uuid)` with matching `WITH CHECK`. `companies` uses `id`.
3. If `app.company_id` is not set, policies return **no rows** (fail closed).
4. `SECURITY DEFINER` functions owned by `docflow_owner`, with `SET search_path = pg_catalog, public`, `EXECUTE` granted only to `docflow_app`:
   * `auth_find_user_by_email(email)` → minimal columns needed for login (id, company_id, role, password hash, active, lock and MFA flags).
   * `auth_register_company(...)` → creates company, settings and OWNER in one transaction.
   * `jobs_claim_next(worker_id)` → claims one job with `FOR UPDATE SKIP LOCKED`, returns `job_id, company_id, document_id`.
   * `jobs_requeue_stuck(older_than interval)`.
   * `login_attempts_record(...)` and `login_attempts_recent(...)`.
5. Grants: `docflow_app` gets only the DML it needs per table (no `TRUNCATE`, no DDL); `audit_logs` insert/select only.
6. Document in `docs/database/rls-design.md` how a request sets context (`SET LOCAL app.company_id`) and how to debug policies.

#### DB-02-I — Analytics views and dashboard v2 (F-04, F-07, F-08, F-18) — P0, F3

`130_analytics_views.sql` (plain views; materialized only if a measured query misses its target):

| View | Grain / content | Main consumers |
|---|---|---|
| `v_dashboard_counts` (v2) | Per company: counts by status (incl. REJECTED), archived excluded, **unacknowledged validation errors** and **low-confidence warnings as two separate counters** (review item 12), open duplicates, open anomalies by level, pending approvals | Dashboard |
| `v_monthly_spend` | company, currency, month (invoice date), approved total, document count | Forecasting, reports, copilot 1/3/5 |
| `v_supplier_summary` | company, supplier, currency, 12-month spend, count, average, last invoice date, PO match rate, discrepancy count, duplicate count, open anomaly count | Supplier insights, copilot 2/6 |
| `v_item_price_history` | company, supplier, normalized item description, unit price, invoice date, document | Price change (A2), copilot 7 |
| `v_approval_turnaround` | document, reviewed_at → approved/rejected_at, approver role, steps | Reports |
| `v_extraction_quality` | per field: extracted count, corrected count, mean confidence, by language and method | Reports, research (correction rate) |
| `v_anomaly_summary` | company, code, severity, status, month | Dashboard, reports, copilot 8 |

All views inherit RLS (views are created with `security_invoker = true`, PostgreSQL ≥ 15).

#### DB-02-J — Demo dataset, performance dataset and backup scope (F-22, F-25) — P0, F3

* `database/seeds/demo/` with a deterministic generator (`python database/seeds/demo/build_demo.py --seed 2026`):
  * Company **"Nile Valley Trading"** (EGP) and a second company **"Delta Office Supplies"** (EGP + USD documents) for the isolation demo.
  * Users for every role, with documented demo passwords in `docs/ugrf/demo-accounts.md` (only for the demo environments, never production credentials).
  * 18 months of history: 8–10 suppliers (Arabic and English names), ≈ 400 invoices, ≈ 120 POs, line items, matches, approvals, rejections, corrections, comments.
  * Injected, labelled scenarios: duplicates of each kind, each anomaly A1–A8, a seasonal spending pattern, one supplier price increase, a split-invoice pattern, unmatched invoices.
  * Document files rendered with M2's renderer (`ai-eval/render.py`, AI-02-A) so every record opens with a real preview.
  * `make demo-reset` target (with M5) restores the demo database to the exact same state in < 2 minutes.
* `database/seeds/perf/`: 10 companies × 1,000 documents (structured rows; small placeholder PDFs) for load tests and `EXPLAIN` checks.
* Backup scope document: which roles/tables are included; confirms restore of RLS policies, functions and grants (with M5).

#### DB-02-K — Query optimization and integrity (F-27) — P1, F3/F4

* `131_query_indexes_v2.sql` for every query used by new endpoints (filters on supplier, date range, amount, status, risk level, archived; notifications unread; sessions active; audit filters).
* `database/scripts/explain_queries.sql` extended; `EXPLAIN (ANALYZE, BUFFERS)` evidence on the performance dataset stored in `docs/database/performance.md`.
* Target: every listed query ≤ 100 ms on the performance dataset; dashboard and analytics views ≤ 200 ms.
* Expand/contract rule for any change after `v1.0.0-rc.1`: a migration must work with the previous application version (needed for rollback, OPS-02-C).

#### DB-02-L — Documentation (all) — P1, continuous; final in F4

* Update `docs/database/erd.png` + `erd-source.mmd` (all new tables), `data-dictionary.md`, `conventions.md`.
* New: `docs/database/rls-design.md`, `docs/database/audit-design.md`, `docs/database/performance.md`, `docs/database/migration-guide-v2.md` (order, rollback notes, expand/contract rule).

### 9.3 Technical Specifications

* PostgreSQL 16 (CI and production). Local PostgreSQL 17/18 allowed, but acceptance runs on 16.
* dbmate (pinned `2.37.0`), numeric migration prefixes `100`–`131`, each with a working `-- migrate:down`.
* Extensions: `pgcrypto` (hash chain); no other extensions without change control.
* Money: `NUMERIC(14,2)`; rates `NUMERIC(6,4)`; confidences `NUMERIC(4,3)`; coordinates `NUMERIC(6,5)`.
* All new tenant tables: `company_id` + composite foreign keys `(company_id, x_id)` following the existing convention.
* Timestamps `TIMESTAMPTZ` default `now()`.
* No secrets, real personal data or production data in migrations or seeds.

### 9.4 Required Deliverables

| Deliverable | Location |
|---|---|
| Migrations `100`–`107`, `110`, `120`–`126`, `130`, `131` | `database/migrations/` |
| SECURITY DEFINER functions and grants | in `110_row_level_security.sql` (+ later migrations) |
| Demo dataset generator and `make demo-reset` | `database/seeds/demo/`, Makefile (with M5) |
| Performance dataset | `database/seeds/perf/` |
| Database tests (Section 9.8) | `database/tests/` |
| ERD, data dictionary, RLS, audit, performance and migration docs | `docs/database/` |

### 9.5 Dependencies on Other Members

| From | What M1 needs | When |
|---|---|---|
| M3 | Confirmation of columns/queries per endpoint (review of H-01); the transaction pattern for `SET LOCAL` | W1 |
| M2 | Evidence and reason-code format (contract v2), supplier normalization rule, document renderer for demo files | W1 (contract), W4 (renderer) |
| M5 | Creation of `docflow_owner`/`docflow_app` login users from secrets in all environments; backup jobs that include roles | W2 |
| M6 | Isolation test scenarios and dataset requirements | W2 |

M1 does **not** wait: core migrations (`100`–`107`) depend only on the decisions in Section 6.

### 9.6 Integration Responsibilities and Handoffs

| Handoff | Content | Receiver | Due | Verified by |
|---|---|---|---|---|
| H-01 | Schema v2 design (ERD draft, table list, migration plan) | M3, M2, M6 | W1 end | M3 review comment |
| H-05 | Migrations `100`–`107` merged, tests green | M3 | W2 end | M3 repositories run against them |
| H-07 | `110` RLS + functions; app role connection string format | M3, M5 | W3 end | Backend suite passes as `docflow_app` |
| H-10 | Migrations `120`–`131` | M3 | W4 end | Backend + QA suites green |
| H-15 | Demo and performance datasets | M5, M6 | W6 mid | M6 load test and demo rehearsal use them |

M1 also reviews every backend PR that adds SQL, and pairs with M3 for the RLS switch-over (W3).

### 9.7 Suggested Sprint Plan and Priority

| Sprint | Work | Priority |
|---|---|---|
| F1 | DB-02-A, B, C, D, E (`107` only); H-01, H-05 | P0 |
| F2 | DB-02-H (RLS), DB-02-E (`125`, `126`), DB-02-F, DB-02-G; H-07, H-10 | P0 |
| F3 | DB-02-I, DB-02-J; H-15; start DB-02-K | P0 / P1 |
| F4 | DB-02-K complete; DB-02-L final; fix defects | P1 |
| F5 | Demo data support, UAT data resets, rehearsal support | P0 for demo |

### 9.8 Automated and Manual Testing Requirements

Automated (pytest, `database/tests/`, run in `db-ci.yml` on PostgreSQL 16):

1. **Migrations:** apply all → seed → tests; roll back all (including `100`–`131`) → re-apply → tests (extends `verify_rebuild.py`).
2. **Roles:** exactly one OWNER after backfill; second OWNER rejected; last OWNER cannot be deactivated; MANAGER requires `approval_limit`.
3. **Constraints:** REJECTED requires reason; archived APPROVED rejected; bbox range and order checks; one decision per user per revision; duplicate basis values.
4. **Audit:** UPDATE and DELETE fail; chain verifies on 1,000 inserted rows; editing a row as owner (simulated tamper) makes `verify_audit_chain` report the first broken id; concurrent inserts keep the chain valid.
5. **RLS (as `docflow_app`):** for every tenant table: no rows without context; company A sees only A; inserting with B's `company_id` under A's context fails; views follow RLS; SECURITY DEFINER functions return only the documented columns.
6. **Jobs:** two concurrent claimers never receive the same job; stuck jobs are requeued; `max_attempts` moves a job to DEAD.
7. **Views:** expected numbers on a fixed fixture for each analytics view (hand-calculated).
8. **Demo dataset:** deterministic (two builds produce identical row hashes); all labelled scenarios present.

Manual: review `EXPLAIN` plans on the performance dataset; restore a backup into `_restore` and confirm policies, functions and grants exist (with M5).

### 9.9 Acceptance Criteria

* All migrations apply and roll back cleanly on PostgreSQL 16; rebuild verification passes twice.
* The backend and all QA suites pass while connected as `docflow_app` (not the owner).
* A cross-company read or write attempt fails at the database level even when the application filter is removed (proved by a test).
* Audit chain verification detects a tampered row.
* Every listed query meets its time target on the performance dataset, with evidence.
* Demo reset completes in < 2 minutes and produces an identical state.
* Database coverage: every new table, constraint, trigger, function and view has at least one test.

### 9.10 Definition of Done

* Migrations merged through reviewed PRs, CI green (`db-ci.yml` and `backend-ci.yml`).
* Data dictionary and ERD match the deployed schema (checked by M6 against `\d` output).
* No secrets or real data in the repository.
* Handoffs H-01, H-05, H-07, H-10, H-15 confirmed by receivers.
* Production database created by M5 from these migrations; restore drill includes RLS objects.

### 9.11 Final Expected Outcome

A PostgreSQL 16 database that enforces tenant isolation itself, records every sensitive action in a tamper-evident log, stores all AI evidence and intelligence results, and serves fast analytics. It ships with a deterministic demo dataset that makes every UGRF demo scenario reproducible in two minutes.

---

## 10. M2 — AI/OCR Engineer — Final Assignment (AI-02)

**Improved Extraction, Arabic–English OCR, Explainable Evidence, Copilot, Anomaly and Duplicate Intelligence, Smart Matching, Forecasting and UGRF Research Evaluation**

**Assigned Role:** AI/OCR Engineer (M2)  
**Sprints:** F1 (contract, datasets, protocol) · F2 (extraction v2) · F3 (intelligence + copilot, first full evaluation) · F4 (final evaluation) · F5 (paper and demo)  
**Priority:** Critical — the core of the research contribution  
**Feature Owner of:** F-01 … F-08  
**Primary Handoffs:** M3 (library integration), M4 (evidence and explanations in UI), M6 (independent verification, research package), M1 (renderer for demo files)  
**Reviewers:** M3 (interfaces), M6 (evaluation protocol and reproducibility)

### 10.1 Final Task Objectives

1. Improve extraction accuracy with a measurable, explainable model (F-01) without regressing the existing benchmark.
2. Add Arabic and bilingual document support (F-02).
3. Return verifiable evidence (page + box + reasons) for every extracted value (F-03).
4. Deliver the pure-Python intelligence library: duplicates v2, anomalies, smart matching, supplier normalization, forecasting and copilot language understanding (F-04 … F-08).
5. Produce the complete, reproducible research evaluation RQ1–RQ8 (Section 7) for UGRF.

All work stays **offline by default**: no network calls in tests or default runtime; Gemini remains optional and disabled (X-06).

### 10.2 Detailed Features and Implementation Requirements

#### AI-02-A — Datasets, renderer and research protocol (F-30, F-22) — P0, F1

* Refactor the generator into a library `ai-eval/render.py` with `render_document(spec, fmt) -> (bytes, ground_truth)`. The ground truth includes **field and line-row bounding boxes** (normalized), needed for RQ3. Used by `generate_dataset.py` and by M1's demo seed.
* Arabic rendering: shaped, right-to-left text through PyMuPDF `insert_htmlbox`/`Story` (HarfBuzz shaping) with an OFL-licensed font (e.g. Noto Naskh Arabic, committed with its licence). Every Arabic template is visually checked (screenshot in `docs/ai/datasets.md`).
* Build datasets D1, D2, D4–D7 and the training half of D8 (Section 7.3). Curate D3 (collect 4 documents from each member, verify they are fictional, write ground truth, record the creation tool).
* Write `docs/research/methodology.md`: datasets, splits by template, frozen test manifests (SHA-256), metrics, bootstrap CIs (1,000 resamples, seed recorded), McNemar test, ECE definition, IoU definition, reporting rules. Reviewed by M6; **frozen at IM2**.

#### AI-02-B — Layout-aware candidate ranker (F-01) — P0, F2

* `ai/layout.py`: words with boxes from PyMuPDF (`get_text("words")`) for text PDFs and `pytesseract.image_to_data` for OCR, both converted to normalized page coordinates; line grouping; reading order for LTR and RTL.
* `ai/ranker.py`: for header fields (`number`, `date`, `supplier_name`, `currency`, `subtotal`, `tax_amount`, `discount_amount`, `total_amount`, `po_reference`):
  1. Candidate generation by type (amount, date, identifier, text span).
  2. Features: label proximity and direction (right/left/below; label lexicon EN + AR), same-line flag, relative page position, font size rank (PDF), token pattern, OCR word confidence, arithmetic consistency (subtotal + tax − discount = total within 0.01), rule-extractor agreement.
  3. Model: **logistic regression per field** trained on D1/D2 train splits (`ai-eval/train_ranker.py`, seed fixed). Weights stored as JSON (`ai/models/ranker_v1.json`) with a schema version and training-data manifest hash. **No pickle** loading at runtime.
  4. Decision: the ranker's top candidate replaces the rule value only when its probability exceeds the rule's by a margin tuned on dev; otherwise rules win. Both are recorded for explanation.
* Ablation configurations runnable by flag: `rules`, `rules+layout`, `rules+ranker`, `rules+ranker+calibration`.

#### AI-02-C — Arabic and English OCR and extraction (F-02) — P0, F2

* Language/script detection per page: Arabic letter ratio on text layer, or a fast OCR pass; output `en|ar|mixed`.
* OCR language selection: `eng`, `ara` or `ara+eng`. Compare `tessdata` vs `tessdata_best` for Arabic (accuracy and time) and record the decision in `docs/ai/arabic.md`.
* Normalization (`ai/intelligence/normalize.py`, shared by all features):
  * Unicode NFKC (maps Arabic presentation forms to base letters); remove tatweel and diacritics; unify alef forms, `ى`→`ي`, `ة` handling for matching keys only (never for displayed values).
  * Arabic-Indic and Eastern Arabic-Indic digits → ASCII digits; Arabic decimal `٫` and thousands `٬` separators.
  * Detection and correction of reversed visual-order text in PDFs.
* Arabic label lexicon (`ai/lexicon/ar.json`): e.g. فاتورة، فاتورة ضريبية، رقم الفاتورة، التاريخ، المورد، الإجمالي، الإجمالي الفرعي، ضريبة القيمة المضافة، الخصم، أمر شراء، رقم أمر الشراء، الكمية، سعر الوحدة، الإجمالي.
* Arabic month names (يناير … ديسمبر) and numeric dates; currency markers (ج.م، جنيه، EGP، ر.س، SAR، د.إ، AED، $، USD).
* RTL layout handling: for Arabic labels the value is normally **left** of the label; the ranker uses direction features.
* Line items in Arabic tables (column detection by header keywords in both languages).

#### AI-02-D — Confidence calibration (F-01, RQ2) — P0, F2

* Fit isotonic regression (or Platt scaling if data is too small; choice documented) per field family on the dev split; store as JSON bins in `ai/models/calibration_v1.json`.
* Output both `confidence` (calibrated) and `raw_confidence`. The backend keeps using 0.80 as the low-confidence threshold (R6), now on calibrated values.
* Report reliability diagrams (PNG) and ECE before/after.

#### AI-02-E — Evidence and explanations (F-03, RQ3) — P0, F2

* Every header field and line row returns `evidence` (page, normalized bbox, source text) and `reasons` (closed list in `docs/ai/reason-codes.md`, e.g. `LABEL_MATCH_TOTAL`, `LABEL_MATCH_AR`, `ARITHMETIC_CONSISTENT`, `ARITHMETIC_MISMATCH`, `OCR_WORD_CONF_HIGH`, `OCR_WORD_CONF_LOW`, `RANKER_SELECTED`, `RULE_SELECTED`, `RULE_RANKER_AGREE`, `MULTIPLE_CANDIDATES`, `VALUE_NORMALIZED_DIGITS`, `LLM_SUGGESTED`).
* For the ranker, the top 3 feature contributions (coefficient × value) are converted to reason codes.
* Missing evidence is explicit (`evidence: []` + reason `NO_EVIDENCE`), never invented.
* Contract v2 fully implemented in `ai/schemas.py` with backward compatibility tests for the current backend adapter.

#### AI-02-F — Advanced duplicate detection (F-06, RQ5) — P0, F2

`ai/intelligence/duplicates.py`, input: the new document's extracted data, its first-page image hash and text, and candidate documents provided by the backend.

| Basis | Rule |
|---|---|
| `SAME_FILE` (existing) | Same SHA-256 |
| `SAME_SUPPLIER_AND_NUMBER` (improved) | Supplier key similarity ≥ 0.90 (`rapidfuzz` token-set on normalized names) **and** normalized numbers equal (case, spaces, separators, Arabic digits) |
| `SAME_CONTENT` (new) | Perceptual dHash Hamming distance ≤ 6 on page 1 **or** text 5-gram shingle Jaccard ≥ 0.90 |
| `PROBABLE_DUPLICATE` (new) | Same supplier key, same total (± 0.01), invoice dates within `duplicate_window_days`, different numbers |

Returns basis, `similarity_score`, and an explanation (which fields matched and how). Thresholds tuned on D5-dev, evaluated on D5-test.

#### AI-02-G — Fraud and anomaly detection (F-05, RQ4) — P0, F3

`ai/intelligence/anomalies.py`: implements signals A1–A8 exactly as defined in Section 6.9, from plain inputs (the document, supplier history summaries, approval limits, PO data, corrections). Returns a list of signals with code, severity, explanation text (English) and evidence values, plus the risk score and level. Thresholds are parameters with the documented defaults. Evaluated on D4.

#### AI-02-H — Smart matching and supplier intelligence (F-08, RQ6) — P0, F2/F3

* `ai/intelligence/suppliers.py`: `supplier_key(name)` (normalization, legal-suffix removal such as "Co.", "LLC", "ش.م.م", "شركة"), `resolve_supplier(name, existing_suppliers)` → existing id if similarity ≥ 0.92, else new.
* `ai/intelligence/matching.py`: score each candidate PO:
  * `po_reference` exact normalized match 0.50 · supplier similarity 0.20 · amount closeness 0.15 · date plausibility (PO date ≤ invoice date ≤ PO date + 180 days) 0.05 · line alignment 0.10.
  * Line alignment: greedy optimal assignment on description similarity + unit price + quantity; returns aligned pairs and unmatched rows.
  * Returns top 3 with score breakdown. A suggestion with score ≥ 0.90 and a gap ≥ 0.15 to the next is labelled "strong"; **a human still confirms every match**.
* Item price change detection helper used by A2 and by the supplier profile.

#### AI-02-I — Forecasting and spending analysis (F-07, RQ7) — P0, F3

`ai/intelligence/forecasting.py` (numpy only):

* Methods: last value (baseline), 3-month moving average, Holt linear smoothing (α, β grid-searched per series).
* Selection by rolling-origin backtest (minimum 6 months history; horizon 1–3 months; metric sMAPE, MAE as secondary).
* Output: 3 future months, point forecast, 80% interval from empirical backtest residual quantiles, the selected method, its backtest error, and an explanation ("Holt chosen: backtest sMAPE 8.2% vs baseline 12.5%").
* `< 6 months` → `INSUFFICIENT_DATA` (no forecast shown, explained).
* Spending analysis helpers: month-over-month change, top-supplier share (Pareto), concentration (top-3 share), average invoice value.

#### AI-02-J — Copilot language understanding and answers (F-04, RQ8) — P0, F3

`ai/intelligence/copilot/`:

* `nlu.py`: `parse(question, context) -> CopilotQuery {language, intent, intent_confidence, slots}`.
  * Language detection (script ratio); normalization (shared with AI-02-C).
  * Intent classifier: TF-IDF character n-grams (2–5) + logistic regression trained on the D8 training half; weights exported to JSON (no pickle).
  * Slots: `period` (today, this/last month, quarter, year, named months EN/AR, explicit dates and ranges), `supplier` (fuzzy match against the company's supplier list passed in `context`), `amount_min/max`, `status`, `currency`, `top_n`, `risk_level`.
* `answers.py`: `render(intent, language, result) -> {text, chart_spec?, citations_note}` with bilingual templates (English and Arabic). Numbers use Western digits in both languages; currency always shown.
* No database access, no LLM, no free-form query generation. Execution is M3's whitelisted functions (BE-02-N).
* Unsupported/low confidence (< 0.6): returns `intent = UNSUPPORTED` with up to 3 suggested questions.

#### AI-02-K — AI performance optimization (F-27) — P1, F3/F4

* Profile the pipeline per stage; record timings in results.
* Required optimizations: OCR only pages without a usable text layer; render each page once at the chosen DPI; parallel page OCR with a bounded pool (default 2); skip ranker candidate generation for fields already consistent across rules + arithmetic when it does not change results (measured).
* Meet Section 6.12 processing targets on the production VM (measured with M5/M6).

#### AI-02-L — Research evaluation and report (F-30) — P0, F3 (first run) / F4 (final)

* `ai-eval/evaluate_final.py` runs **all** RQ1–RQ8 evaluations with one command and writes `ai-eval/results/final/*.json|.md` plus figures (`.png`) for the paper and poster: ablation table, reliability diagram, per-language accuracy, anomaly confusion matrix, duplicate PR curve, matching top-k, forecast backtest chart, copilot confusion matrix.
* `docs/research/ai-evaluation-report.md`: results with CIs, statistical tests, ablation, error analysis (at least 20 analysed errors with causes), limitations (synthetic data, generator bias, D3 size), threats to validity.
* Reproducibility: fresh clone + `make eval-final` (with M5) gives the same numbers (± 0 for deterministic parts).

#### AI-02-M — Documentation (all) — P1, final in F4

Update `docs/ai/architecture.md`, `extraction-contract.md` (v2), `fields.md` (`po_reference`), `limitations.md`, `evaluation.md`; add `docs/ai/arabic.md`, `docs/ai/reason-codes.md`, `docs/ai/intelligence.md` (duplicates, anomalies, matching, forecasting, suppliers), `docs/ai/copilot.md`, `docs/ai/datasets.md`; diagrams: AI pipeline v2 (with ranker, calibration, evidence), copilot sequence (with M3).

### 10.3 Technical Specifications

* Python 3.13 (current), existing `ai/` package layout kept; new code in `ai/layout.py`, `ai/ranker.py`, `ai/calibration.py`, `ai/models/`, `ai/lexicon/`, `ai/intelligence/`.
* Runtime dependencies: PyMuPDF, pytesseract, numpy, Pillow, `rapidfuzz`; **scikit-learn only for training scripts** (`ai-eval/`), not required at runtime.
* Tesseract ≥ 5 with `eng` and `ara` language data; the exact model files are pinned in Docker images (with M5).
* Determinism: fixed seeds; stable sort orders; identical inputs → identical outputs (tested).
* Privacy: no network access in `ai/` default paths (existing network guard tests extended to new modules).
* Performance budget per page stated in AI-02-K.

### 10.4 Required Deliverables

| Deliverable | Location |
|---|---|
| Renderer library and datasets D1–D8 with ground truth and manifests | `ai-eval/render.py`, `ai-eval/documents/`, `ai-eval/ground_truth/`, `ai-eval/datasets/` |
| Ranker, calibration, Arabic support, evidence, contract v2 | `ai/` |
| Intelligence library (normalize, duplicates, anomalies, suppliers, matching, forecasting, copilot) | `ai/intelligence/` |
| Training scripts and JSON model files | `ai-eval/train_*.py`, `ai/models/*.json` |
| Final evaluation runner and results | `ai-eval/evaluate_final.py`, `ai-eval/results/final/` |
| Research methodology and AI evaluation report | `docs/research/` |
| AI documentation and diagrams | `docs/ai/`, `docs/diagrams/src/` |

### 10.5 Dependencies on Other Members

| From | Need | When |
|---|---|---|
| M3 | Agreement on contract v2 consumption; history/candidate inputs the backend will pass to intelligence functions | W1–W2 |
| M1 | Evidence/flags/suggestions table shapes (H-01) | W1 |
| M5 | Arabic Tesseract data in backend/worker/ai-tests images and CI; production VM for timing measurements | W2, W7 |
| M4, M6 | D8 held-out copilot questions (50 EN + 50 AR) written independently | W4 |
| All members | 4 hand-made D3 documents each | W3 |
| M6 | Protocol review; independent reproduction (QA-02-I) | W2, W7 |

### 10.6 Integration Responsibilities and Handoffs

| Handoff | Content | Receiver | Due |
|---|---|---|---|
| H-02 | Contract v2 spec + 6 sample outputs (EN PDF, EN scan, AR PDF, AR scan, mixed, failed) | M3, M4, M6 | W1 end |
| — | `render.py` usable by M1 demo seed | M1 | W4 |
| H-08 | Extraction v2 merged (ranker, calibration, Arabic, evidence) | M3 | W4 mid |
| H-11 | `ai/intelligence` v1: normalize, suppliers, duplicates, matching, anomalies | M3 | W4 end |
| H-13 | Forecasting + copilot NLU and answer templates | M3 | W5 end |
| H-18 | Final results, figures and report | M6, M4 | W7 end |

M2 joins M3 in the integration test of each handoff (pair session) and fixes contract mismatches within 2 working days.

### 10.7 Suggested Sprint Plan and Priority

| Sprint | Work | Priority |
|---|---|---|
| F1 | AI-02-A; contract v2 (H-02); start AI-02-C (lexicon, normalization) | P0 |
| F2 | AI-02-B, C, D, E, F, H (suppliers + matching); H-08, H-11; freeze test sets at IM2 | P0 |
| F3 | AI-02-G, I, J; H-13; first full `evaluate_final.py` run; AI-02-K | P0 / P1 |
| F4 | Fix gaps found in F3 evaluation; final run; AI-02-L report; AI-02-M docs; H-18 | P0 |
| F5 | Paper/poster results sections, Q&A preparation, demo support | P0 for UGRF |

### 10.8 Automated and Manual Testing Requirements

Automated (`ai/tests/`, run in `ai-docker-ci.yml`; coverage `ai/` ≥ 85%, `ai/intelligence/` ≥ 90%):

1. All existing 926 tests still pass (contract v1 compatibility).
2. Unit tests per new module: layout (box conversion, RTL ordering), ranker (feature computation, JSON loading, margin rule), calibration (monotonic, bounded), normalization (digits, separators, presentation forms, reversed text), Arabic dates/currencies/labels, evidence (boxes inside page, never invented), each duplicate basis, each anomaly signal (positive + negative + boundary), matching scores and line alignment, forecasting (each method, selection, insufficient data, interval ordering), copilot (each intent EN + AR, each slot type, unsupported path).
3. Real OCR tests on Arabic scans (`ara` installed in CI image).
4. Determinism tests (same input twice → identical JSON).
5. Network guard: 0 outbound connections in all tests.
6. **Regression gate in CI:** evaluation on D0 must keep header accuracy 100% and row F1 ≥ 94.4%; fails the build otherwise.

Manual:

* Visual check of every Arabic template and of evidence boxes on 20 random documents (screenshots attached to the PR).
* Error analysis of at least 20 failures for the report.

### 10.9 Acceptance Criteria

* RQ1–RQ8 evaluations run from one command and meet the Section 7.2 gates, or a documented fix → re-run cycle was completed in F4 and results are reported as measured.
* No regression on D0.
* Arabic scanned invoice in the demo dataset is extracted with evidence and correct total.
* Every extracted field in the UI has evidence or an explicit `NO_EVIDENCE` reason.
* Intelligence functions are deterministic, offline and covered by tests.
* M6 reproduced the final numbers independently (QA-02-I) with identical results.

### 10.10 Definition of Done

* Code merged through reviewed PRs; `ai-docker-ci.yml` and backend integration green.
* Model files have schema versions and training manifests; no pickle at runtime.
* Methodology frozen at IM2; test-set manifests unchanged since (hash check in CI).
* Documentation and diagrams updated; reason codes documented and used by M4.
* Research results and figures delivered (H-18) and used in the paper and poster.

### 10.11 Final Expected Outcome

An offline, explainable, bilingual AI layer: it extracts English and Arabic invoices and purchase orders with calibrated confidence and visible evidence; detects duplicates and anomalies with explanations; suggests PO matches; forecasts spending; and answers finance questions in both languages. Its quality is backed by a reproducible research evaluation suitable for UGRF.

---

## 11. M3 — Backend Engineer — Final Assignment (BE-02)

**Four-Role RBAC, 2FA, Secure Sessions, AAA Audit, Advanced Approvals, Notifications, Durable Processing, Intelligence and Analytics APIs, Copilot Execution and Application Security**

**Assigned Role:** Backend Engineer (M3)  
**Sprints:** F1 (security foundation, worker) · F2 (management, approvals, notifications, AI v2) · F3 (intelligence, analytics, copilot APIs) · F4 (hardening, performance) · F5 (fixes, demo)  
**Priority:** Critical — integrates every component  
**Feature Owner of:** F-09, F-10, F-12, F-13, F-14, F-15, F-19, F-20, F-21  
**Primary Handoffs:** M4 (all APIs), M6 (testable endpoints), M5 (runtime config, worker, metrics)  
**Reviewers:** M1 (SQL, RLS), M2 (AI integration), M6 (security and tests)

### 11.1 Final Task Objectives

1. Implement the permission matrix (Section 6.2) and RLS context for every request.
2. Implement 2FA, secure sessions, lockout and rate limiting (Section 6.5).
3. Record every security-relevant action in the audit log and expose it to Owner/Admin.
4. Implement employee/company management, profiles and settings APIs.
5. Implement the approval workflow v2, notifications and document-management features.
6. Replace in-process background tasks with a durable job queue and worker.
7. Integrate AI contract v2 (evidence, language, `po_reference`, calibrated confidence) and the `ai/intelligence` library (duplicates, anomalies, matching, suppliers, forecasting, copilot).
8. Provide analytics, report and copilot APIs; meet the performance and security targets.

### 11.2 Detailed Features and Implementation Requirements

#### BE-02-A — Permission matrix and RLS context (F-09, F-16) — P0, F1/F2

* `backend/app/core/permissions.py`: the Section 6.2 matrix as data; `require_permission("documents:approve")` dependency; `/auth/me` returns the user's permission list (the frontend uses it only for display).
* Replace every role check in routers with permission checks; delete scattered `role == "ADMIN"` logic.
* Database session dependency opens a transaction and runs `SET LOCAL app.company_id` from the token before any query (works with RLS from H-07). Auth and job paths use M1's SECURITY DEFINER functions.
* The app connects as `docflow_app` (`DATABASE_URL`); migrations use `MIGRATION_DATABASE_URL` (M5).
* Every `403` produces an `access.denied` audit entry.

#### BE-02-B — Two-factor authentication (F-12) — P0, F1

Endpoints:

```text
POST /auth/login                 → 200 {access_token} | 200 {mfa_required: true, mfa_token}
POST /auth/login/mfa             {mfa_token, code | recovery_code} → {access_token} + refresh cookie
POST /auth/mfa/setup             → {otpauth_uri, qr_svg}        (secret stored encrypted, not yet enabled)
POST /auth/mfa/enable            {code} → {recovery_codes[10]}  (shown once)
POST /auth/mfa/disable           {password, code}
POST /auth/mfa/recovery-codes    {password, code} → new set (old set invalidated)
POST /users/{id}/reset-mfa       (Owner for Admins; Owner/Admin for others; audited; notifies the user)
```

* TOTP via `pyotp` (±1 step), a code may be used only once per 30-second window (replay protection).
* `mfa_token`: 5 minutes, single purpose, invalid after use; 5 wrong codes → token invalid and login attempt counted.
* `require_2fa_for_privileged`: an Owner/Admin without 2FA gets a restricted session that can only reach MFA setup endpoints until enrolled.

#### BE-02-C — Secure sessions, lockout, rate limiting, password policy (F-13; review item 13) — P0, F1

* Access JWT 15 min with `sid`; refresh token rotation with reuse detection; idle 30 min / absolute 8 h (Section 6.5).
* Endpoints: `POST /auth/refresh`, `POST /auth/logout`, `POST /auth/logout-all`, `GET /auth/sessions`, `DELETE /auth/sessions/{sid}`, `POST /auth/password`.
* Cookie flags `HttpOnly; Secure; SameSite=Strict; Path=/auth`; CSRF double-submit on refresh/logout.
* Each authenticated request validates that the session is active (single indexed lookup).
* Lockout (5 failures / 15 min) and per-IP limit (20/min on `/auth/*`) using `login_attempts`; responses never reveal whether an email exists (same message and similar timing).
* Password policy: ≥ 12 characters, not in the bundled common-password list, not equal to email; `must_change_password` forces change before other use.
* Revoke all sessions on password change, deactivation, role change, MFA reset.
* `JWT_SECRET` rules kept (≥ 32 bytes, placeholder rejected); add `MFA_ENCRYPTION_KEY` validation.

#### BE-02-D — Audit service and API (F-14) — P0, F1/F2

* `services/audit_service.py`: `audit.record(action, entity, outcome, details)` called from services (not only middleware), with `request_id`, IP (from trusted proxy header configured by M5), user agent.
* Mandatory actions: all auth events (login success/failure, MFA events, lockout, logout, refresh reuse), session revocation, user create/update/role change/deactivate/reactivate/password reset/MFA reset, company settings change, ownership transfer, document upload/edit (field names + old/new values for financial fields)/review/approve/reject/archive/restore/reprocess/file download, comment create/delete, duplicate/anomaly resolution, match create/delete/suggestion accept, export and report export, copilot query (intent and slots only), access denied.
* **Never** store passwords, tokens, TOTP secrets, recovery codes, file bytes or OCR text.
* API (`audit:*` permissions): `GET /audit-logs` (filters: actor, action, entity, outcome, date range; pagination), `GET /audit-logs/export?format=csv`, `GET /audit-logs/verify` (calls `verify_audit_chain`).

#### BE-02-E — Employee, company, profile and settings APIs (F-10, F-11) — P0, F2

```text
GET   /users?search=&role=&status=&page=          POST /users  {email, full_name, role, approval_limit?}
GET   /users/{id}     PATCH /users/{id} {full_name, role, approval_limit}
POST  /users/{id}/deactivate   POST /users/{id}/reactivate   POST /users/{id}/reset-password
GET   /me/profile     PATCH /me/profile {full_name, phone, theme_preference}
GET   /me/notification-preferences    PUT /me/notification-preferences
GET   /company        PATCH /company {name}
GET   /company/settings   PATCH /company/settings {Section 6.4 fields}
POST  /company/transfer-ownership {new_owner_user_id, password, code}
```

Rules: new users and reset passwords get a random temporary password **shown once** to the creating admin, with `must_change_password = true` (X-01); Admins cannot create/modify Admins or the Owner; nobody can change their own role; the last Owner cannot be deactivated; ownership transfer requires password + 2FA and makes the old Owner an Admin; role/limit changes notify the user (N10) and revoke sessions.

#### BE-02-F — Approval workflow v2 (F-15) — P0, F2

* Policy engine `services/approval_policy.py`: given the document, its risk level, currency, company settings and the acting user, returns `required_steps`, `next_step_roles`, whether the user may act now, and a **reason code** when not (e.g. `LIMIT_EXCEEDED`, `SOD_UPLOADER`, `SOD_REVIEWER`, `SECOND_APPROVER_MUST_DIFFER`, `ADMIN_REQUIRED_HIGH_RISK`, `ADMIN_REQUIRED_FOREIGN_CURRENCY`).
* `POST /documents/{id}/approve` (existing path, v2 semantics: records a step; final step sets APPROVED), `POST /documents/{id}/reject {reason}`, `GET /documents/{id}/approval` (steps + requirements + eligible roles), `GET /approvals/queue` (documents the current user can act on).
* Edits after a step invalidate steps (revision rule); REJECTED → PENDING_REVIEW on the next edit or `POST /documents/{id}/reopen`.
* Optimistic concurrency (`revision`, `409 CONFLICT`) kept for all workflow actions.
* Notifications N3, N4, N5, N6 emitted.

#### BE-02-G — Notifications (F-19) — P0, F2

* `services/notification_service.py`: creates notifications for events N1–N10 in the same transaction as the triggering change; respects user preferences (security events N9 cannot be disabled).
* `GET /notifications?unread_only=&page=`, `GET /notifications/unread-count`, `POST /notifications/{id}/read`, `POST /notifications/read-all`.
* Recipients are resolved with permissions (e.g. "users allowed to approve this document").

#### BE-02-H — Document management improvements (F-20) — P0, F2

* `GET /documents`: filters for supplier, date range, amount range, status, risk level, language, has-open-flags, uploader, archived; sort by date/amount/risk/status; existing pagination.
* `POST /documents/{id}/archive`, `POST /documents/{id}/restore` (not for APPROVED).
* Comments: `GET/POST /documents/{id}/comments`, `PATCH/DELETE /comments/{id}` (author only; soft delete); comments are stored as plain text and returned escaped-safe (no HTML rendering).
* `GET /documents/{id}/timeline`: merged, permission-filtered view of audit entries, approval steps and comments for one document.
* `POST /documents/bulk {action: reprocess|archive|export, ids[≤ 100]}` with a per-document result list.

#### BE-02-I — API contract v2, OpenAPI and error standards — P0, F1 (draft) / F3 (final)

* OpenAPI v2 draft with mock examples at H-03 (W2 mid); exported `docs/openapi.json` kept in sync by a CI check.
* `docs/api.md` updated for every endpoint: permission, request/response, errors, examples.
* Standard error body kept (`code`, `message`, `details`); new codes listed in `docs/api.md`.

#### BE-02-J — AI contract v2 integration (F-01, F-02, F-03) — P0, F2

* `integrations/real_ai_adapter.py` and fake adapter support contract v2 (fake adapter returns evidence for tests).
* Persist `language`, `po_reference`, calibrated/raw confidence, evidence (`extraction_evidence`, with `extraction_run`); on reprocess keep old runs for research, show the latest.
* `GET /documents/{id}/evidence` (fields + line items; boxes normalized).
* On every user edit of an AI-extracted field, write `field_corrections` (AI value, confidence, human value).
* `GET /documents/{id}/preview/{page}` (existing) must return the same page geometry that boxes refer to (documented aspect ratio; M4 overlays boxes).

#### BE-02-K — Durable processing worker (F-21) — P0, F1/F2

* Upload and reprocess enqueue a `processing_jobs` row instead of `BackgroundTasks`.
* `python -m app.worker`: loop → `jobs_claim_next` → set company context → run `ai.pipeline.process_document` with a timeout (default 120 s) → persist results, duplicates, anomalies, suggestions → mark job; exponential backoff (30 s, 2 min, 10 min); after `max_attempts` → `DEAD`, document goes to `PENDING_REVIEW` with a failed-extraction state (manual entry still possible).
* On start, requeue jobs `RUNNING` for > 10 minutes. Graceful shutdown on SIGTERM finishes or releases the current job.
* Concurrency setting `WORKER_CONCURRENCY` (default 2). Status endpoint unchanged for the frontend.
* Metrics: queue depth, oldest queued age, job duration, failures.

#### BE-02-L — Intelligence integration: suppliers, duplicates v2, anomalies, smart matching (F-05, F-06, F-08) — P0, F2/F3

* After extraction and after each save: resolve supplier (`resolve_supplier`), run duplicates v2 on candidates (same company, last 365 days, same supplier key or same hash/near total), run anomalies with supplier history from views, compute PO suggestions; persist results; emit N7/N8.
* Endpoints: duplicate flags (existing, now with basis, score, explanation); `GET /documents/{id}/anomalies`, `POST /anomalies/{id}/resolve {status: RESOLVED|DISMISSED, note}` (`flags:resolve`); `GET /documents/{id}/po-suggestions`, `POST /po-suggestions/{id}/accept` (creates the match through the existing matching service) and `/dismiss`.
* Recalculate risk score and level when flags change; risk feeds the approval policy.

#### BE-02-M — Analytics, forecast, supplier insights and reports (F-07, F-08, F-18) — P0, F3

```text
GET /analytics/overview?from=&to=          KPIs per currency, counts, open risks, approval turnaround
GET /analytics/spend/monthly?currency=&supplier_id=
GET /analytics/forecast?currency=&supplier_id=        (calls ai.intelligence.forecasting)
GET /analytics/suppliers?currency=&sort=   GET /analytics/suppliers/{id}
GET /analytics/price-changes?from=&to=
GET /reports/{type}?from=&to=&format=json|csv|xlsx
    type ∈ spend-by-supplier | monthly-spend | approval-turnaround | extraction-quality | anomalies | po-matching
GET /dashboard  (v2: role-aware sections; two separate validation counters — review item 12)
```

All require `analytics:view` / `reports:*` except the "my work" part of `/dashboard`. Amounts are always grouped by currency (X-04). CSV/XLSX keep the formula-injection protection used by exports.

#### BE-02-N — Copilot execution API (F-04) — P0, F3

* `POST /copilot/query {question}` → `{language, intent, intent_confidence, answer_text, data, chart_spec, citations[], explanation}`; `GET /copilot/suggestions`.
* Flow: `ai.intelligence.copilot.nlu.parse` (with the company's supplier list in context) → permission check per intent (Section 6.10) → **whitelisted query function per intent** (parameterised SQL / existing services, RLS-scoped) → `answers.render`.
* No dynamic SQL, no LLM call, question length ≤ 500 characters, 30 queries/min per user.
* Audit `copilot.query` with intent and slots only.

#### BE-02-O — Observability, application security and performance (F-24, F-26, F-27) — P0, F3/F4

* `GET /metrics` (Prometheus format) exposed on the internal network only (M5 blocks it at the proxy); custom metrics: request latency by route, auth failures, MFA failures, lockouts, job queue metrics, copilot latency.
* Structured JSON logs with `request_id`; no secrets or document content in logs (test).
* Security: strict CORS (production origin only), upload limits kept (type by magic bytes, size, pages), request body limits, consistent `401/403/404` that do not leak existence across companies, security headers fallback in the app (`X-Content-Type-Options`, `Referrer-Policy`) in case the proxy is bypassed in dev.
* Performance: remove N+1 queries (query count asserted in tests for list endpoints), GZip middleware for JSON > 1 KB, DB pool sizing documented with M5, short in-process cache (≤ 60 s) for analytics overview keyed by company.
* Threat model input to M6 (QA-02-E): data-flow description and trust boundaries.

#### BE-02-P — Cleanup, documentation and UML (review item 11) — P1, F1 (cleanup) / F4 (docs)

* Remove unmounted `backend/app/api/documents.py` and any dead code paths; update docs.
* Update `docs/backend/architecture.md`, `business-rules.md` (approval policy, anomalies, duplicates v2, matching), `security.md` (AAA, sessions, 2FA, RLS, rate limits), `backend/README.md`.
* UML (Mermaid sources + PNG via `make diagrams`): use-case diagram per role (new), class diagram v2, sequences (login with 2FA + refresh; upload → job → worker → AI v2 → intelligence; approval two-level; copilot query), document state diagram v2, component diagram v2 (with worker).

### 11.3 Technical Specifications

* FastAPI (current), Pydantic v2, psycopg 3, existing repository/service layering.
* New libraries: `pyotp`, `segno`, `cryptography`, `prometheus-fastapi-instrumentator`, `pytest-cov`.
* Configuration (all via environment, validated at start): `DATABASE_URL` (app role), `MIGRATION_DATABASE_URL`, `JWT_SECRET`, `MFA_ENCRYPTION_KEY`, `ACCESS_TOKEN_MINUTES=15`, `SESSION_IDLE_MINUTES=30`, `SESSION_ABSOLUTE_HOURS=8`, `COOKIE_SECURE=true` (prod), `CORS_ORIGINS`, `TRUSTED_PROXY_IPS`, `WORKER_CONCURRENCY`, `AI_MODE=RULES_ONLY` (default), existing upload limits.
* `AUTH_STORAGE=memory` remains for unit tests only; production refuses to start with memory storage.

### 11.4 Required Deliverables

| Deliverable | Location |
|---|---|
| Permissions, security, session, MFA, audit, approval, notification, document, intelligence, analytics, report, copilot services and routers | `backend/app/` |
| Worker entry point | `backend/app/worker.py` |
| OpenAPI export and API reference | `docs/openapi.json`, `docs/api.md` |
| Backend tests (unit + API + PostgreSQL) | `backend/tests/` |
| Backend docs and UML | `docs/backend/`, `docs/diagrams/` |

### 11.5 Dependencies on Other Members

| From | Need | When |
|---|---|---|
| M1 | Migrations 100–107 (H-05), RLS + functions (H-07), 120–131 (H-10), analytics views | W2, W3, W4, W5 |
| M2 | Contract v2 (H-02), extraction v2 (H-08), intelligence v1 (H-11), forecasting + copilot (H-13) | W1–W5 |
| M5 | Staging environment, secrets (`JWT_SECRET`, `MFA_ENCRYPTION_KEY`, DB users), worker container, proxy rate limits, `/metrics` scraping | W2–W4 |
| M4 | Feedback on contract usability (within 2 days of H-03) | W2 |
| M6 | RBAC test matrix and security test cases (H-06) | W2 |

Until a dependency arrives, M3 develops against the agreed contract with the fake AI adapter, in-memory fixtures and seeded data — never by changing another member's module.

### 11.6 Integration Responsibilities and Handoffs

| Handoff | Content | Receiver | Due |
|---|---|---|---|
| H-03 | OpenAPI v2 draft, permission matrix code, mock examples | M4, M6 | W2 mid |
| — | Auth v2 (login + MFA + refresh) on staging (early slice) | M4 | W3 mid |
| H-09 | Auth v2, sessions, users, company settings, approvals, audit, notifications, document management, AI v2 evidence on staging | M4, M6 | W4 end |
| H-14 | Intelligence, analytics, forecast, supplier, reports, copilot APIs on staging | M4, M6 | W6 mid |

M3 leads the **weekly integration session** (Section 15.2) and owns the integration branch health: `dev` must stay deployable to staging at all times.

### 11.7 Suggested Sprint Plan and Priority

| Sprint | Work | Priority |
|---|---|---|
| F1 | BE-02-A (permissions), B, C, D (service), K (worker), I (draft), P (cleanup) | P0 |
| F2 | BE-02-A (RLS switch with M1), D (API), E, F, G, H, J, L (suppliers, duplicates, matching); H-09 | P0 |
| F3 | BE-02-L (anomalies), M, N, O; H-14; final OpenAPI | P0 |
| F4 | Performance and security fixes from QA-02-E/F; docs and UML (P) | P0 / P1 |
| F5 | Defect fixes from UAT (Critical/High only after code freeze), demo support | P0 |

### 11.8 Automated and Manual Testing Requirements

Automated (`backend/tests/`, run in `backend-ci.yml` against PostgreSQL 16 **as `docflow_app`**; coverage ≥ 85% lines, reported in CI):

1. Existing 381 tests pass (updated only where behaviour intentionally changed, e.g. ADMIN-only approval → policy).
2. Permission matrix: every endpoint × every role → expected 2xx/403 (table-driven).
3. MFA: setup/enable/disable, wrong code, replay of a used code, recovery code single use, `mfa_token` expiry, privileged enrollment enforcement.
4. Sessions: rotation, reuse detection revokes family, idle and absolute expiry, logout-all, revocation on password/role change, CSRF missing/mismatch → 403.
5. Lockout and rate limiting (with time control); generic error messages.
6. Audit: each mandatory action writes exactly one entry with correct outcome; no secrets in `details` (scan test); verification endpoint.
7. Approval policy: table-driven cases for limits, dual approval, SoD, high risk, foreign currency, revision invalidation, rejection and reopen.
8. Notifications: correct recipients for N1–N10; preferences respected; N9 not disableable.
9. Worker: enqueue → process → success; failure → retry → DEAD; stuck recovery; two workers never process the same job; SIGTERM behaviour.
10. Intelligence integration with fake adapter: flags, risk score, suggestions persisted; accept suggestion creates match.
11. Analytics/report/copilot: fixed-fixture numbers; copilot permission per intent; copilot cannot return another company's data; CSV/XLSX formula-injection protection.
12. Query-count tests for list endpoints (no N+1).

Manual: Swagger walkthrough of every new endpoint on staging; review of logs for secret leakage after an E2E run.

### 11.9 Acceptance Criteria

* Every endpoint enforces the Section 6.2 matrix; the automated matrix test passes.
* Login with 2FA, refresh, logout-all and revocation work through the real frontend on staging.
* Killing the worker during processing loses no job; the document completes after restart.
* Audit log contains every mandatory action and verifies as intact.
* Approval rules behave exactly as Section 6.4 in tests and in the E2E scenarios.
* All APIs used by M4 are documented in `docs/api.md` and `docs/openapi.json`.
* Performance targets in Section 6.12 met in M6's load test; security tests pass with no open Critical/High.

### 11.10 Definition of Done

* Merged through reviewed PRs; `backend-ci.yml` (lint, unit, PostgreSQL, QA job) green; coverage threshold enforced.
* Deployed to staging and production by the CD pipeline; smoke test passes.
* No dead code (`documents.py` removed); no TODOs for required behaviour.
* Docs and UML updated; handoffs H-03, H-09, H-14 confirmed by M4 and M6.

### 11.11 Final Expected Outcome

A secure FastAPI backend that enforces four-role permissions and database-level isolation, provides 2FA and revocable sessions, accounts for every sensitive action in a tamper-evident log, runs AI processing durably, and exposes the complete workflow, intelligence, analytics and copilot APIs that the final product needs.

---

## 12. M4 — Frontend Engineer — Final Assignment (FE-02)

**UI/UX Overhaul and Dark Mode, Secure Authentication UI, Management and Settings, Explainable Review, Intelligence Interfaces, Dashboards and Reports, Copilot, Notifications, Accessibility and UGRF Visual Materials**

**Assigned Role:** Frontend Engineer (M4)  
**Sprints:** F1 (design system, auth UI on mocks) · F2 (management, review v2, approvals, notifications) · F3 (dashboards, reports, intelligence UI, copilot) · F4 (accessibility, performance, manual) · F5 (poster, slides, video, demo)  
**Priority:** Critical — the demo is seen through the UI  
**Feature Owner of:** F-11 User profiles and settings, F-17 UI/UX and dark mode, F-18 Dashboards, analytics and reports  
**Primary Handoffs:** M6 (testable UI, screenshots), M3 (contract feedback)  
**Reviewers:** M3 (API usage), M6 (testability, accessibility), M2 (explanations wording)

### 12.1 Final Task Objectives

1. Deliver a consistent, accessible, responsive UI with light and dark themes.
2. Implement all new user flows: 2FA, sessions, profiles, employee and company management, audit log, approval workflow v2, notifications, document management.
3. Make AI decisions visible: evidence highlighting, confidence reasons, Arabic content, duplicates, risks and PO suggestions with explanations.
4. Deliver role-aware dashboards, financial reports, forecasting and supplier insights, and the copilot.
5. Update the user manual and produce the visual UGRF materials (poster/slide design and demo video).

### 12.2 Detailed Features and Implementation Requirements

#### FE-02-A — Design system and dark mode (F-17) — P0, F1

* Design tokens as CSS variables (colours, spacing, radius, typography, elevation) in `src/styles/tokens.css`; light and dark palettes; all components use tokens (no hard-coded colours).
* Theme switcher: Light / Dark / System; saved to the profile (`theme_preference`) and applied before first paint (no flash).
* Shared components: Button, Input, Select, Table (sortable, paginated), Badge (status, risk, confidence), Modal/Dialog (focus-trapped), Toast, Tabs, EmptyState, Skeleton loaders, ErrorState, ConfirmDialog, DateRange picker, Pagination.
* Charts (`recharts`) themed for light/dark with colour-blind-safe palettes; every chart has a text alternative (table toggle).
* Navigation: role-aware sidebar, top bar with notifications bell, copilot button, user menu (profile, security, theme, logout).

#### FE-02-B — Accessibility, responsiveness and frontend performance (F-17, F-27) — P0, F1→F4

* WCAG 2.1 AA: keyboard access for every action, visible focus, labels for all inputs, `aria-live` for processing status and toasts, contrast ≥ 4.5:1 in both themes, no information by colour alone (icons + text on badges).
* Responsive from 360 px: tables collapse to cards; review page stacks viewer above fields on small screens.
* Route-level code splitting (`React.lazy`) for heavy pages (review, analytics, reports, copilot, audit); initial JS ≤ 350 KB gzip; images lazy-loaded; polling paused when the tab is hidden.
* Fix the 3 existing `react-hooks/exhaustive-deps` warnings (lint must be 0 errors, 0 warnings at release).

#### FE-02-C — Authentication UI, sessions and role-aware routing (F-09, F-12, F-13) — P0, F1/F2

* Login step 1 (email/password) → step 2 (6-digit code, "use a recovery code" link).
* Forced flows: change temporary password; 2FA enrollment for privileged users (QR code, manual key, verify code, display recovery codes once with copy/download and an "I saved them" confirmation).
* Session handling: access token in memory only; silent refresh before expiry and on 401 (single in-flight refresh, request queue); redirect to login with a message on session expiry or revocation; logout and "log out of all devices".
* Route guards and menu visibility from the permission list in `/auth/me`; direct URL to a forbidden page shows a 403 page (server still enforces).
* Remove any token persistence to `localStorage`/`sessionStorage` (test).

#### FE-02-D — Profile, security settings, employee and company management, audit log (F-10, F-11, F-14) — P0, F2 (Feature Owner of F-11)

* **Profile:** name, phone, theme; change password (with policy hints).
* **Security:** 2FA status, enable/disable, regenerate recovery codes; active sessions list (device, IP, last used, current marker) with revoke.
* **Notification preferences:** per event type (security events locked on).
* **Employees (Owner/Admin):** list with search and filters (role, status), create user (shows temporary password once with copy button), edit name/role/approval limit, deactivate/reactivate with confirmation, reset password, reset 2FA; disabled actions explain why (e.g. "Admins can be managed only by the Owner").
* **Company (Owner/Admin):** company profile, approval policy and security policy (Section 6.4) with validation and impact hints; ownership transfer (Owner, password + code, double confirmation).
* **Audit log (Owner/Admin):** filterable table, detail drawer (JSON details rendered safely), CSV export, "Verify integrity" button showing result and first broken entry if any.

#### FE-02-E — Notifications centre (F-19) — P0, F2

* Bell with unread count (poll `unread-count` every 30 s; paused when hidden), dropdown with latest 10, full page with filters, mark read / mark all read, deep links to the related document or page.
* Toast for new high-priority notifications (N4, N8, N9) when the app is open.

#### FE-02-F — Role-aware dashboards and document management (F-18, F-20; review item 12) — P0, F2/F3

* Dashboard sections by permission:
  * **Everyone:** my uploads in progress, my documents needing review, my rejected documents, notifications.
  * **Approvers:** approval queue with the step and reason; "approve" link.
  * **Analytics users:** KPIs per currency (spend this month, pending amount, approved count), monthly spend chart with forecast band, top suppliers, open risks by level, duplicates, **two separate counters: unacknowledged validation errors and low-confidence warnings**.
* Documents page: advanced filters (supplier, date range, amount range, status, risk level, language, open flags, uploader, archived), sortable columns, risk and language badges, bulk select with reprocess/archive/export, saved filter state in the URL.
* Document detail: activity timeline (audit + steps + comments), comments panel (plain text, author edit/delete), archive/restore.

#### FE-02-G — Explainable review page v2 with Arabic support (F-02, F-03) — P0, F2

* Page preview with an **evidence overlay**: boxes from `/documents/{id}/evidence` drawn on the page image (scaled from normalized coordinates); hovering/focusing a field highlights its box and scrolls the viewer to the page; clicking a box focuses the field. Line items highlight their row box.
* Confidence badge per field (calibrated value) with a popover listing reason codes in plain English (mapping file `src/utils/reasonCodes.ts` from M2's list) and the extraction method.
* "Show all evidence" toggle; keyboard alternative for the overlay (list of fields with "show on page").
* Arabic and mixed documents: language badge; text inputs use `dir="auto"`; Arabic supplier names and descriptions render RTL correctly; numbers stay left-to-right.
* `NO_EVIDENCE` shown explicitly ("No source location found — please verify manually").
* Edits record corrections (backend) — UI shows "edited by you" marker vs AI value with a revert option.

#### FE-02-H — Duplicates v2, anomalies/risk and smart matching UI (F-05, F-06, F-08) — P0, F3

* **Duplicates:** side-by-side comparison of the two documents (preview + key fields), basis and similarity score, field-level match explanation, actions (confirm duplicate / not a duplicate with note) per permission.
* **Risk panel:** risk score and level badge on list and review page; list of signals with severity, explanation and values used; resolve/dismiss with note (`flags:resolve`); a banner when HIGH risk changes the approval requirement.
* **PO suggestions:** top 3 suggestions with score bars and breakdown (PO reference, supplier, amount, date, lines), line alignment table with differences highlighted, accept/dismiss; manual PO selection still available.

#### FE-02-I — Approval workflow UI (F-15) — P0, F2

* Approval panel: required steps ("Approval 1 of 2 — final approval by Admin or Owner"), completed steps with who/when, the user's ability with the **reason code explained** when they cannot act (e.g. "You uploaded this document; another approver is required").
* Approve (with optional comment) and Reject (reason ≥ 10 characters) dialogs; conflict (`409`) handling that reloads and explains.
* Approval queue page for approvers.

#### FE-02-J — Analytics, forecasting, supplier insights and reports (F-07, F-08, F-18) — P0, F3

* **Analytics page:** period and currency selectors; monthly spend chart with forecast (point + 80% band, method and backtest error shown, "insufficient data" state); month-over-month change; top suppliers (Pareto); anomaly trend; approval turnaround.
* **Suppliers:** list with KPIs and risk; supplier profile page (spend trend, documents, price-change items, match rate, duplicates, anomalies).
* **Reports:** the six report types (BE-02-M) with filters, table + chart, export CSV/XLSX, print-friendly view (print CSS, light theme forced when printing).

#### FE-02-K — Copilot UI (F-04) — P0, F3

* Side panel available from every page; message list; input with automatic `dir="auto"` (Arabic questions right-to-left); suggested questions (from `/copilot/suggestions`) in both languages.
* Answers show text, an optional small chart/table (`chart_spec`), citations as links to documents or filtered lists, and an expandable "How this was calculated" (intent, period, filters, currency).
* Unsupported questions show the suggestions; errors and rate limits handled gracefully; conversation kept only in memory for the session (no storage of questions client-side).

#### FE-02-L — Frontend documentation and user manual v2 — P1, F4

* Update `frontend/README.md`, `docs/frontend/architecture.md` (state, auth/refresh flow, permissions, theming), `docs/frontend/pages.md` (all pages and roles).
* `docs/user-manual.md` v2 with a chapter per role (Owner, Admin, Manager, Employee) and per feature; screenshots regenerated by the reproducible script (`tests/e2e/user-manual.screenshots.ts`, extended) in light **and** dark mode for key pages.
* Navigation map diagram (Mermaid) in `docs/diagrams/src/`.

#### FE-02-M — UGRF visual materials (F-30) — P0, F5 (design starts F4)

* Poster layout (A0 or the size required by UGRF) and slide template in the project's visual identity, with content from M6/M2 (QA-02-J). Sources committed (`docs/ugrf/poster/`, `docs/ugrf/slides/`), exported PDF.
* Demo video (≤ 5 minutes, 1080p, captions) following the demo script (QA-02-K), recorded on the production deployment with demo data; stored as described in Section 17.4.
* High-resolution screenshots for paper and poster.

### 12.3 Technical Specifications

* React 19, TypeScript, Vite 8, React Router 7 (current). New: `recharts`; `@vitest/coverage-v8`. No global state library unless agreed (context + hooks are sufficient).
* API client: one module handles base URL, access token injection, refresh with single-flight, CSRF header for `/auth/refresh`/`/auth/logout`, error mapping to user messages.
* The production build uses live mode only (existing rule); local/demo modes stay test-only and are excluded from production bundles.
* No `dangerouslySetInnerHTML` for user or document content (lint rule enforced).
* All user-visible text in English (X-03); Arabic content displayed with correct direction.

### 12.4 Required Deliverables

| Deliverable | Location |
|---|---|
| Design tokens, theme, shared components | `frontend/src/styles/`, `frontend/src/components/common/` |
| New/updated pages and components (auth, profile, security, employees, company, audit, notifications, documents, review v2, approvals, analytics, suppliers, reports, copilot) | `frontend/src/pages/`, `frontend/src/components/` |
| Component tests | `frontend/src/**/*.test.tsx` |
| Frontend docs, user manual v2 with screenshots | `frontend/README.md`, `docs/frontend/`, `docs/user-manual.md`, `docs/user-manual/images/` |
| Poster, slides, video | `docs/ugrf/` |

### 12.5 Dependencies on Other Members

| From | Need | When |
|---|---|---|
| M3 | OpenAPI v2 draft and mocks (H-03); staging APIs (H-09, H-14) | W2, W4, W6 |
| M2 | Contract v2 sample outputs with evidence (H-02); reason-code list; chart-ready forecast output | W1, W2, W5 |
| M5 | Staging URL with HTTPS (cookies need `Secure`) | W2 |
| M6 | Accessibility and E2E feedback; demo script for video | W5–W8 |

M4 starts all screens against mocks from H-02/H-03 and switches to live APIs as each handoff lands.

### 12.6 Integration Responsibilities and Handoffs

| Handoff | Content | Receiver | Due |
|---|---|---|---|
| — | Contract feedback on H-03 (missing fields, awkward shapes) | M3 | W2 end |
| — | Auth/2FA/session UI against staging | M6 | W3 end |
| — | Management, review v2, approvals, notifications against staging | M6 | W4 end |
| H-16 | All UI features integrated against staging; `data-testid` on key controls | M6 | W6 end |
| — | User manual v2 and screenshots | M6 | W7 end |
| H-20 (part) | Demo video and poster/slide design | M6 | W8 mid |

### 12.7 Suggested Sprint Plan and Priority

| Sprint | Work | Priority |
|---|---|---|
| F1 | FE-02-A, FE-02-C (on mocks), FE-02-B foundations | P0 |
| F2 | FE-02-C (live), D, E, G, I; F (documents) | P0 |
| F3 | FE-02-F (dashboards), H, J, K; H-16 | P0 |
| F4 | FE-02-B (a11y + performance audit and fixes), L, defect fixes; start M | P0 / P1 |
| F5 | FE-02-M; UAT fixes (Critical/High), demo support | P0 |

### 12.8 Automated and Manual Testing Requirements

Automated (Vitest + Testing Library, `frontend-ci.yml`; coverage ≥ 75% statements, enforced):

1. All existing 73 tests pass (updated where flows changed).
2. Auth: 2-step login, recovery code, forced password change, forced 2FA enrollment, refresh single-flight with concurrent 401s, logout-all, no token in web storage.
3. Permission-based rendering for each role (menus, buttons, guard redirects).
4. Profile/security/employees/company/audit pages: validation, success and error states, disabled-action explanations.
5. Review v2: overlay box placement from normalized coordinates (unit-tested math), field ↔ box linking, reason-code popover, `NO_EVIDENCE`, RTL input direction.
6. Duplicates/risk/suggestions/approvals: rendering from fixtures, actions call the right endpoints, 409 handling.
7. Analytics/reports/copilot: charts render with data, empty and insufficient-data states, citations link correctly, Arabic question direction.
8. Theme: tokens applied; dark mode snapshot of key components; `vitest-axe` (or `jest-axe`) checks on key pages in both themes.
9. Lint 0 errors/0 warnings; typecheck; production build.

Manual: keyboard-only walkthrough of every main flow; screen-reader spot check (NVDA) on login, documents and review; Lighthouse on staging for login, dashboard, documents, review (results recorded in `docs/frontend/quality.md`).

### 12.9 Acceptance Criteria

* Every feature in Sections 12.2 C–K is usable in the browser against production, by the correct roles only.
* Dark and light themes complete on every page; no contrast failures.
* Evidence highlighting works on English, Arabic and mixed demo documents.
* Lighthouse and bundle targets met (Section 6.12); axe shows 0 serious/critical issues.
* User manual v2 covers every role and feature with current screenshots.

### 12.10 Definition of Done

* Merged through reviewed PRs; `frontend-ci.yml` green with coverage threshold.
* E2E scenarios touching the UI pass (QA-02-G).
* Docs, manual and screenshots updated; poster, slides and video delivered.

### 12.11 Final Expected Outcome

A polished, accessible, light/dark web application that lets each role do its job and makes the AI transparent: users see where every value came from, why it is trusted or flagged, and what the numbers mean, in English and Arabic documents.

---

## 13. M5 — DevOps Engineer — Final Assignment (OPS-02)

**Production Deployment with HTTPS, Continuous Deployment, Monitoring and Alerting, Backup and Recovery, Security Hardening, Performance Tuning, CI Governance and UGRF Demo Environments**

**Assigned Role:** DevOps Engineer (M5)  
**Sprints:** F1 (hosting, HTTPS, CI governance, Docker verification) · F2 (CD, worker, monitoring, backups) · F3 (hardening, production) · F4 (release candidate, performance) · F5 (release, demo kits)  
**Priority:** Critical — without deployment there is no demo  
**Feature Owner of:** F-23 Deployment/HTTPS/CD, F-24 Monitoring, F-25 Backup and recovery, F-26 Security hardening, F-27 Performance optimization  
**Primary Handoffs:** All members (staging/production), M6 (environments for testing), M3 (runtime config)  
**Reviewers:** M3 (runtime config), M1 (DB roles, backups), M6 (smoke, security scans)

### 13.1 Final Task Objectives

1. Run DocFlow AI on a public HTTPS URL in **staging** and **production** environments, deployed automatically from GitHub.
2. Make releases and rollbacks safe and repeatable (`v1.0.0-rc.N`, `v1.0.0`).
3. Monitor server, containers, database, application and backups, with alerts.
4. Back up production on a schedule, encrypted and off-site, with a drilled restore.
5. Harden host, containers, network, headers and the supply chain.
6. Close all review carry-over items 1–7 and 14.
7. Provide an offline demo kit and demo-reset tooling for UGRF.

### 13.2 Detailed Features and Implementation Requirements

#### OPS-02-A — Production architecture and images (F-21, F-23, F-02) — P0, F1/F2

* `compose.prod.yaml` (production/staging) next to the existing `compose.yaml` (development):

```text
Internet ─443/80→ caddy ──→ frontend (static, Nginx)        [edge network]
                   └──/api/→ backend (uvicorn)               [app network]
                              worker (python -m app.worker)  [app network]
                   db (postgres:16, volume) ← migrate (dbmate, one-shot)   [db network, internal]
                   monitoring profile: prometheus, grafana, node-exporter, cadvisor,
                                       postgres-exporter, blackbox-exporter  [monitoring network]
```

* New `worker` service using the backend image with a different command; healthcheck based on a heartbeat timestamp.
* Backend, worker and `ai-tests` images include Tesseract `eng` + `ara` data (pinned versions, recorded in `docs/devops/images.md`); image build fails if `tesseract --list-langs` lacks `ara`.
* All images: non-root user, pinned base digests, multi-stage builds, `HEALTHCHECK`, no build secrets, OCI labels with git SHA and version. Multi-architecture (amd64 + arm64) if the chosen VM is ARM.
* Separate DB users from secrets: `docflow_owner` (migrations), `docflow_app` (backend, worker) — matches DB-02-H.

#### OPS-02-B — Hosting, domain, HTTPS and environments (F-23; review item 1) — P0, F1

* **Hosting decision by W1 day 3** (recorded in `docs/devops/hosting-decision.md` with cost = 0 or covered by student credits): one Linux VM, Ubuntu 24.04 LTS, ≥ 2 vCPU / 4 GB RAM (recommended 4 vCPU / 8 GB), ≥ 40 GB disk. Candidates: GitHub Student Developer Pack credits (DigitalOcean/Azure for Students), Oracle Cloud Always Free, or a university server. Fallback (Section 8.6): any team machine + Cloudflare Tunnel.
* Domain: a free subdomain (e.g. DuckDNS) or a Student-Pack domain. Hostnames: `docflow.<domain>` (production), `staging.docflow.<domain>` (staging), `grafana.docflow.<domain>` (monitoring, protected).
* **Caddy** reverse proxy with automatic Let's Encrypt certificates, HTTP→HTTPS redirect, HTTP/2, compression.
* Staging and production are separate compose projects with separate databases, volumes, secrets and URLs on the same VM (staging may be stopped outside test windows if resources are tight).
* Server secrets in `/opt/docflow/<env>/.env` (mode 600, owned by a deploy user), never in git; generated with strong random values; a `secrets-inventory.md` lists names (not values) and owners.

#### OPS-02-C — Continuous deployment, releases and rollback (F-23; review items 1, 4) — P0, F2/F4

* `.github/workflows/deploy.yml`:
  1. Trigger: push to `dev` → staging; tag `v*` (created from `main`) → production (with a GitHub Environment approval by M5 or M6).
  2. Build and push images to **GHCR** tagged with git SHA and version.
  3. SSH to the VM (deploy key in GitHub Environment secrets; restricted deploy user).
  4. **Backup before migrate** (production) → `migrate` → pull images → `up -d` → wait for health.
  5. Run `devops/scripts/smoke-test.sh` against the public URL (extended to v2 checks: login with an Employee account of a dedicated smoke company, which needs no 2FA; worker processing; Arabic OCR runtime, `/metrics` not publicly reachable, security headers present).
  6. On smoke failure: **automatic rollback** to the previous image tag (migrations are expand/contract compatible, DB-02-K) and a failed workflow.
* `devops/scripts/deploy.sh` and `rollback.sh` usable manually with the same steps.
* Release process (`docs/devops/release.md`): `dev` → PR to `main` → tag `v1.0.0-rc.N` → production RC → UAT → `v1.0.0`. CHANGELOG maintained (with M6).
* **Rollback drill** in F4: deploy RC2, roll back to RC1, verify smoke; evidence in `docs/devops/rollback.md`.

#### OPS-02-D — Monitoring and alerting (F-24) — P0, F2

* Compose profile `monitoring`: Prometheus (15-day retention), Grafana (provisioned dashboards and datasources from git), node-exporter, cAdvisor, postgres-exporter, blackbox-exporter (HTTPS probes of production and staging), textfile metric for "last successful backup".
* Dashboards (JSON in `devops/monitoring/grafana/`): **Server** (CPU, RAM, disk, network), **Containers** (per-service CPU/memory/restarts), **Application** (request rate, p95 latency by route, 5xx rate, auth failures, lockouts), **Processing** (queue depth, oldest job age, job duration, failures, OCR time), **Database** (connections, size, slow queries, cache hit), **Availability** (probe success, certificate expiry).
* Alert rules (Grafana or Alertmanager) to a free channel (Discord/Telegram/Slack webhook): site down > 2 min; 5xx rate > 5% for 5 min; p95 > 1 s for 10 min; CPU > 85% for 10 min; memory > 90%; disk > 80%; queue oldest job > 10 min; backup older than 26 h; certificate expiry < 14 days; container restart loop.
* Grafana behind Caddy with authentication; `/metrics` reachable only on the monitoring network.
* `docs/devops/monitoring.md`: what each panel means, alert runbook per alert.

#### OPS-02-E — Backup and recovery (F-25; review item 2) — P0, F2

* Nightly production backup (systemd timer or cron) using `devops/scripts/backup.sh` (existing, extended): `pg_dump -Fc` including roles/grants via `pg_dumpall --roles-only` (without passwords) + checksum + **encryption** (`age` public key; private key held offline by M5 and the team lead) + upload to an **off-site** location (second machine or free cloud storage via `rclone`) + retention (7 daily, 4 weekly, 3 monthly).
* Backup before every production migration (OPS-02-C).
* Weekly automated restore test on the VM into `docflow_restore` (`restore.sh`), checking counts, RLS policies, functions and the audit chain (`verify_audit_chain`), result pushed as a metric.
* **Disaster-recovery drill** in F4: new empty VM/compose project → restore latest backup → smoke test; measured RTO ≤ 1 h and RPO ≤ 24 h; evidence in `docs/devops/backup-recovery.md`.

#### OPS-02-F — Security hardening (F-26, F-13 edge) — P0, F3

* **Host:** SSH keys only, root login off, `ufw` allows 22 (restricted if possible), 80, 443 only; `fail2ban` for SSH; unattended security upgrades; time sync; disk encryption if the provider supports it (documented otherwise).
* **Containers:** non-root, `no-new-privileges`, drop all capabilities except needed, read-only root filesystem where possible (`tmpfs` for temp), CPU/memory limits, restart policies, log rotation (`json-file` max-size/max-file).
* **Network:** DB and monitoring not exposed publicly; only Caddy publishes ports.
* **Headers at Caddy:** HSTS (1 year, after HTTPS verified), CSP (`default-src 'self'`; `img-src 'self' data: blob:`; `frame-ancestors 'none'`; no inline scripts), `X-Content-Type-Options`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`; remove `Server` details.
* **Edge rate limiting** for `/api/auth/*` (Caddy rate-limit module or Nginx `limit_req` in the frontend container) as a second layer to BE-02-C.
* **Supply chain in CI:** Trivy image scan (fail on fixable CRITICAL/HIGH), `pip-audit`, `npm audit --audit-level=high`, gitleaks secret scan, Dependabot (or Renovate) for dependencies and actions; CodeQL if the repository is public.
* `docs/devops/security-hardening.md` checklist with evidence (commands and outputs).

#### OPS-02-G — Docker verification and OBS-01 (review items 5, 6) — P0, F1

* Run `devops/tests/*` and a full `docker compose up` in CI on every PR (`infrastructure-ci.yml`), including a smoke test against the composed stack.
* Verify OBS-01 (`db` on an `internal` network with a host port mapping): decide and implement — either remove the host port (recommended; use `docker compose exec` / a debug profile for local access) or move the mapping to a separate dev-only profile. Update `docs/devops/docker-architecture.md` with the evidence.

#### OPS-02-H — GitHub governance and CI evidence (review items 3, 7) — P0, F1

* Branch protection on `main` and `dev`: PR required, ≥ 1 review (≥ 2 for `main`), required status checks (db, ai, backend, frontend, infrastructure, security-scan, e2e-staging for `main`), no force-push, linear history or merge-commit policy agreed.
* CODEOWNERS mapping folders to members (Section 4 owners).
* All workflows green on GitHub with links recorded in `docs/devops/ci-cd.md`.
* Nightly workflow: full E2E against staging (with M6), dependency scans.
* Path filters are **not** used for required checks (avoids "required check never ran" deadlocks).

#### OPS-02-I — Performance tuning (F-27) — P1, F3/F4

* Uvicorn worker count and DB pool size sized for the VM (documented calculation), worker concurrency tuned with M2's timings.
* Caddy/Nginx: gzip/zstd, long-term caching for hashed static assets, no caching for `index.html` and API.
* PostgreSQL configuration tuned to VM memory (`shared_buffers`, `work_mem`, `effective_cache_size`), `pg_stat_statements` enabled for slow-query analysis (exported to Grafana).
* Support M6's load tests (QA-02-F) on staging sized like production; fix infrastructure bottlenecks found.

#### OPS-02-J — UGRF demo environments (F-30) — P0, F4/F5

* `make demo-reset` on production demo company and staging (with M1's demo seed), < 2 minutes.
* **Offline demo kit:** a laptop running `compose.prod.yaml` with `mkcert` HTTPS, demo data and images pre-pulled; works with networking disabled; `docs/ugrf/offline-demo.md` step-by-step; tested twice by someone other than M5.
* Pre-demo checklist automation: `devops/scripts/predemo-check.sh` (health, certificate validity, disk space, backup freshness, demo accounts log in, worker processes a test document).

#### OPS-02-K — Documentation, diagrams tooling (review item 14) — P1, F2/F4

* `make diagrams`: renders all `docs/diagrams/src/*.mmd` to PNG with a pinned `@mermaid-js/mermaid-cli` in Docker; CI check that PNGs are up to date.
* Update/add: `docs/deployment.md` (no longer BLOCKED), `docs/devops/`: `hosting-decision.md`, `images.md`, `release.md`, `monitoring.md`, `security-hardening.md`, `operations-runbook.md` (start/stop, logs, common incidents, on-call contacts), `incident-response.md`, `backup-recovery.md`, `rollback.md`, `ci-cd.md`; diagrams: deployment v2, CI/CD v2, monitoring architecture, network diagram.

### 13.3 Technical Specifications

* Docker Engine + Compose v2; Caddy 2; PostgreSQL 16; dbmate 2.37.0 (pinned).
* GitHub Actions; GHCR; GitHub Environments `staging` and `production` with protection rules and secrets.
* Monitoring images pinned by version. Grafana provisioning as code.
* Secrets: generated (`openssl rand`), stored only on the VM and in GitHub Environment secrets; rotation procedure documented for `JWT_SECRET`, `MFA_ENCRYPTION_KEY` (with re-encryption note), DB passwords, deploy key.
* All tooling free and open-source; cost recorded as 0 (or student credit) in the hosting decision.

### 13.4 Required Deliverables

| Deliverable | Location |
|---|---|
| Production compose, Caddyfile, monitoring configuration | `compose.prod.yaml`, `devops/caddy/`, `devops/monitoring/` |
| Deploy, rollback, backup, restore, pre-demo, demo-reset scripts | `devops/scripts/`, Makefile |
| Workflows (deploy, security scans, nightly E2E) and updated CI | `.github/workflows/` |
| Branch protection and CODEOWNERS | GitHub settings, `.github/CODEOWNERS` |
| Live staging and production URLs over HTTPS | recorded in `docs/deployment.md` |
| Drill evidence (rollback, DR, restore) | `docs/devops/` |
| DevOps docs and diagrams | `docs/devops/`, `docs/diagrams/` |
| Offline demo kit guide | `docs/ugrf/offline-demo.md` |

### 13.5 Dependencies on Other Members

| From | Need | When |
|---|---|---|
| M3 | Worker command, health/metrics endpoints, config variables list | W2 |
| M1 | DB roles design, demo seed (H-15), restore checks for RLS/audit | W2, W6 |
| M2 | Tesseract language/model versions; processing timings | W2, W7 |
| M6 | Smoke/E2E suites to run in pipelines; load test plans; ZAP configuration | W3–W7 |
| Team | Approval of hosting decision (cost and data location) | W1 day 3 |

### 13.6 Integration Responsibilities and Handoffs

| Handoff | Content | Receiver | Due |
|---|---|---|---|
| H-04 | Staging over HTTPS running the current app; CI green on GitHub; branch protection; env contract (variables, secrets names) | All | W2 end (IM1) |
| — | Automatic staging deploy on every merge to `dev` | All | W3 end |
| H-12 | Monitoring + alerts + scheduled backups on staging | M6 | W4 end |
| — | Production environment ready (empty), security hardening applied | M6 | W6 end |
| H-17 | `v1.0.0-rc.1` in production | M6 | W7 end (IM4) |
| H-20 (part) | Offline demo kit + pre-demo check + demo reset | M6 | W8 mid |

M5 owns environment health: if staging breaks, M5 coordinates the fix the same day (with the owner of the breaking change).

### 13.7 Suggested Sprint Plan and Priority

| Sprint | Work | Priority |
|---|---|---|
| F1 | OPS-02-B, G, H; OPS-02-A (Arabic OCR in images, prod compose draft); H-04 | P0 |
| F2 | OPS-02-A (worker), C (staging CD), D, E; H-12; OPS-02-K tooling | P0 |
| F3 | OPS-02-F, I; production environment; ZAP/Trivy in CI | P0 / P1 |
| F4 | Production RC (H-17), rollback drill, DR drill, performance fixes, docs | P0 |
| F5 | `v1.0.0` release, OPS-02-J demo kits, UGRF-week monitoring | P0 |

### 13.8 Automated and Manual Testing Requirements

Automated:

1. `infrastructure-ci.yml`: image builds (all), `tesseract --list-langs` includes `ara`, compose up + health, `devops/tests/*`, smoke test against composed stack, Caddyfile validation, shellcheck on scripts, YAML lint.
2. Security workflow: Trivy, pip-audit, npm audit, gitleaks (fail on policy violations).
3. Deploy workflow: post-deploy smoke; automatic rollback path tested by a deliberately failing smoke on staging once.
4. Weekly restore test (automated on the VM, result metric + alert).

Manual (with evidence in `docs/devops/`):

* SSL Labs (or `testssl.sh`) grade A or better; security headers check.
* Port scan of the VM shows only 22/80/443.
* Rollback drill, DR drill (RTO/RPO measured), alert test (each alert fired once in staging and received).
* Offline demo kit test with Wi-Fi disabled.

### 13.9 Acceptance Criteria

* Production and staging reachable over valid HTTPS; HTTP redirects to HTTPS.
* Merge to `dev` deploys staging automatically; tagging deploys production after approval; failed smoke rolls back automatically.
* All five original workflows plus deploy/security/nightly workflows green on GitHub; branch protection enforced.
* Monitoring dashboards show live data; every alert verified once.
* Backups run nightly, encrypted, off-site; restore and DR drills pass with RTO ≤ 1 h and RPO ≤ 24 h.
* No Critical/High open findings from Trivy/ZAP/audits; only ports 22/80/443 open; TLS grade ≥ A.
* OBS-01 resolved; `devops/tests` pass in CI.
* Offline demo kit works without internet.

### 13.10 Definition of Done

* Everything is defined as code in the repository (compose, Caddy, monitoring, workflows, scripts); the only manual items are documented one-time steps (VM creation, DNS, secrets).
* Another member (M6) can deploy and roll back by following `docs/devops/release.md` without help.
* Docs and diagrams updated; `docs/deployment.md` no longer says BLOCKED.

### 13.11 Final Expected Outcome

DocFlow AI runs publicly and securely over HTTPS. It deploys automatically, can be rolled back in minutes, is monitored with alerts, is backed up and recoverable within an hour, and can be demonstrated even without venue internet.

---

## 14. M6 — QA/Testing Engineer — Final Assignment (QA-02)

**Requirements Baseline and Traceability, Integration/Security/E2E/Performance Testing, Threat Model, UAT and Usability Study, Independent AI Verification, Release Readiness and UGRF Research and Demo Package**

**Assigned Role:** QA/Testing Engineer (M6)  
**Sprints:** F1 (baseline, plan, matrix) · F2 (integration and security tests) · F3 (E2E, load, ZAP, a11y) · F4 (full regression, AI reproduction) · F5 (UAT, release decision, UGRF package and rehearsals)  
**Priority:** Critical — decides release readiness and leads the UGRF package  
**Feature Owner of:** F-28 Automated and E2E testing, F-29 UAT, F-30 UGRF research and demonstration package  
**Primary Handoffs:** All members (defects, test results), the team and supervisor (release decision, UGRF package)  
**Reviewers:** M3 (security tests), M5 (pipelines), M2 (research protocol), feature owners

### 14.1 Final Task Objectives

1. Establish the signed-off requirements baseline and full traceability (closing review item 8).
2. Independently verify every feature F-01…F-27 with automated integration, security, E2E, accessibility and performance tests.
3. Produce a threat model and verify security controls (OWASP ASVS Level 1 subset + ZAP).
4. Run UAT with real participants, including the explainability study and SUS.
5. Reproduce the AI research results independently.
6. Decide release readiness with evidence and lead the UGRF research and demo package.

### 14.2 Detailed Features and Implementation Requirements

#### QA-02-A — Requirements baseline and traceability (review item 8) — P0, F1

* Obtain the approved SRS (FR-01…FR-30) from the team/supervisor by W1 end and add it to `docs/requirements/srs.md` (or a link if it may not be copied).
* If it cannot be obtained by W1 end, the team formally adopts `docs/testing/requirements-checklist.md` + this document's feature IDs (F-01…F-30, with sub-requirements) as the baseline, signed off by all six members and the supervisor in `docs/requirements/baseline-signoff.md`. **Either way, traceability is no longer blocked.**
* Requirement IDs: `F-xx.y` sub-requirements derived from Sections 6, 9–13 (e.g. `F-12.3 Recovery codes are single-use`). Published as `docs/testing/requirements-v2.md` (H-06).
* `docs/testing/traceability.md` v2: requirement → test cases → latest result → defects, for **every** FR/F requirement; no "blocked" column at release.

#### QA-02-B — Master test plan v2 and quality gates — P0, F1

* `docs/testing/test-plan.md` v2: scope, levels (unit by owners; integration, security, E2E, performance, accessibility, UAT by QA), environments (local, CI, staging, production), entry/exit criteria per milestone, defect severity definitions, regression policy, data management.
* Quality gates (enforced in CI where possible): all suites pass; coverage thresholds (Section 6.12); 0 lint errors; 0 open Critical/High defects at IM4 and IM5; security scans clean; performance targets met.
* `docs/testing/test-environment.md` v2 (staging/production details, test accounts, datasets).

#### QA-02-C — Integration test expansion (F-28) — P0, F2/F3

Extend `tests/integration/` (real PostgreSQL as `docflow_app`, real OCR including Arabic, LLM disabled). Minimum new test groups:

| Group | Examples |
|---|---|
| Auth v2 | 2-step login, MFA enroll/disable, recovery code, forced password change, refresh rotation, logout-all |
| Management | create/edit/deactivate users per role rules, ownership transfer, settings effects |
| Approval v2 | limits, dual approval, SoD, high-risk escalation, foreign currency, rejection/reopen, revision invalidation |
| Processing | job queue end to end, worker restart mid-job, DEAD job → manual entry |
| AI v2 | Arabic scanned invoice, mixed document, evidence present and within page, calibrated confidence, `po_reference` |
| Intelligence | each duplicate basis, each anomaly signal on seeded history, suggestion accept → match |
| Analytics | report numbers vs hand-calculated fixtures; forecast insufficient data; currency grouping |
| Copilot | each intent EN + AR returns correct numbers and citations |
| Notifications | N1–N10 recipients |
| Audit | mandatory actions logged; chain verifies; tamper detected |

#### QA-02-D — Security and isolation tests (F-09, F-16, F-13) — P0, F2/F3

Extend `tests/security/`:

* **RBAC matrix:** generated from the OpenAPI document — every endpoint × every role × own/other company → expected status. Any new endpoint without a matrix entry fails the test.
* **Isolation:** IDOR on every ID-bearing endpoint (documents, users, comments, flags, suggestions, notifications, sessions, audit); copilot cross-tenant questions (another company's supplier name) → no data; RLS proof with an application filter deliberately bypassed in a test build.
* **Sessions:** stolen refresh token reuse, CSRF without/with wrong token, expired/idle sessions, revoked `sid` with a still-valid access token → 401.
* **2FA:** brute force (lockout), code replay, `mfa_token` reuse, privileged user without 2FA restricted.
* **Input:** XSS payloads in comments, supplier names, file names and copilot questions (stored and reflected), SQL injection on filters and copilot, CSV/XLSX formula injection, upload attacks (existing + Arabic file names), oversized requests.
* **Information leakage:** error bodies, logs (no secrets/document content), headers.

#### QA-02-E — Threat model and security verification (F-26) — P0, F3

* `docs/security/threat-model.md`: data-flow diagram, trust boundaries, STRIDE analysis per component (with M3, M5), mitigations mapped to tasks and tests.
* `docs/security/asvs-checklist.md`: OWASP ASVS 4.0 Level 1 items relevant to DocFlow (authentication, session, access control, validation, error handling, data protection, communications, files, API, configuration) with status and evidence.
* OWASP ZAP baseline scan (and authenticated API scan using the OpenAPI file) against **staging** in CI (manual trigger + nightly); findings triaged; 0 open High.
* Manual security test session (2 hours, with M3 and M5) on staging; findings logged as defects.

#### QA-02-F — Performance, load and resilience tests (F-27) — P0, F3/F4

* k6 scripts in `tests/performance/`:
  * **Mixed read load:** 20 virtual users for 10 minutes (login, list with filters, document detail, evidence, dashboard, analytics overview, copilot) → Section 6.12 targets.
  * **Upload burst:** 30 documents (mixed EN/AR, PDF/scans) → all processed ≤ 10 min, 0 lost.
  * **Soak:** 5 virtual users for 60 minutes → no memory growth beyond 10%, no errors.
* Resilience: restart worker, backend and database containers during load → no lost jobs, clean recovery, alerts fire (with M5).
* Results with graphs in `docs/testing/performance-report.md`; regressions reported to M3/M5/M1/M2 as defects.

#### QA-02-G — End-to-end, cross-browser and accessibility automation (F-28) — P0, F3/F4

Playwright suite (`tests/e2e/`) keeps the 5 existing scenarios and adds:

| ID | Scenario |
|---|---|
| E2E-06 | Owner registers company → forced 2FA enrollment (TOTP via `otplib`) → logout → 2-step login → recovery code login |
| E2E-07 | Two browser contexts: revoke session from security page → other context is logged out; logout-all |
| E2E-08 | Admin creates Manager and Employee → Employee first login forced password change → Employee cannot see approve/analytics → direct URL shows 403 |
| E2E-09 | Approval limits: Manager approves ≤ limit; high amount needs Manager then Admin; uploader blocked by SoD; reasons shown |
| E2E-10 | Rejection with reason → notification to uploader → edit → re-review → approve |
| E2E-11 | Arabic scanned invoice upload → processing → evidence highlight on page → correct total → RTL supplier name |
| E2E-12 | Re-scanned duplicate (SAME_CONTENT) detected → side-by-side comparison → resolve with note |
| E2E-13 | Anomaly (price increase / split invoice from demo data) → risk HIGH → admin approval required → dismiss with note |
| E2E-14 | Smart PO suggestion accepted → match shown with line alignment and differences |
| E2E-15 | Notifications bell count, mark read, deep link |
| E2E-16 | Copilot English and Arabic questions → correct numbers → citation opens filtered documents; Employee gets permission message for financial intents |
| E2E-17 | Dashboard/analytics/forecast/supplier profile render; report export CSV and XLSX downloaded and parsed |
| E2E-18 | Audit log shows the session's actions; integrity verification passes; CSV export |
| E2E-19 | Archive/restore, comments, timeline, bulk reprocess |
| E2E-20 | Theme switch persists across reload and login; dark mode on main pages |
| E2E-21 | Company isolation across the new pages (two companies, all list/detail pages, copilot) |
| E2E-22 | Session expiry handling: silent refresh during long review; expired session → login → return to page |

* Browsers: full suite on Chromium; smoke subset (E2E-01, 06, 09, 11, 16) on Firefox and WebKit.
* Accessibility: `@axe-core/playwright` on every main page in light and dark → 0 serious/critical.
* Runs: on every PR against a composed stack (with M5), nightly against staging, and as the release gate against production (`v1.0.0-rc.N`, read-mostly scenarios using the smoke company).
* Stability rule: the suite must pass **3 consecutive full runs** at IM4 and IM5 with no retries needed.

#### QA-02-H — User acceptance testing and explainability study (F-29, RQ3, RQ9) — P0, F5 (prepared in F3/F4)

* Participants: **≥ 6** classmates or authorised users not on the team, covering the four roles (at least 1 Owner/Admin, 2 Managers, 3 Employees). Informed-consent form (fictional data, no personal data recorded beyond first name/initials, right to stop).
* Environment: production (demo company copies per participant) with the offline kit as fallback.
* Tasks (≈ 30 minutes): register/2FA (Owner), user management (Admin), upload EN + AR documents, review with evidence, correct seeded errors, approve/reject per role, resolve a duplicate and an anomaly, accept a PO suggestion, ask the copilot two questions (one Arabic), export a report.
* **Explainability study (within-subject, counterbalanced):** each participant verifies 4 documents with seeded errors, 2 with evidence highlighting on and 2 off; measure time-to-verify and errors found. Reported as exploratory with descriptive statistics.
* SUS questionnaire after the session; observer notes; defects logged.
* `docs/testing/uat-results.md` and `docs/research/usability-study.md` filled with real results (task success, times, SUS mean/SD, study results, quotes, defects).
* UAT exit: task success ≥ 85%, SUS ≥ 70, no open Critical/High from UAT.

#### QA-02-I — Independent AI evaluation verification (F-01…F-08) — P0, F4

* From a clean checkout, run `make eval-final` and confirm identical results to M2's H-18 numbers.
* Verify test-set manifest hashes unchanged since IM2.
* Sample review: 30 random predictions checked by hand against documents (evidence boxes included); disagreements reported.
* Run the copilot held-out set (D8-test, written by M4/M6) and confirm the reported accuracy.
* Report in `docs/testing/ai-verification.md`.

#### QA-02-J — UGRF research package lead (F-30) — P0, F4/F5

Coordinate, integrate and quality-check (contributions from all members):

| Item | Content | Contributors |
|---|---|---|
| `docs/ugrf/abstract.md` | Abstract within UGRF word limit (default 250 words), title, authors, keywords | All; M6 edits |
| `docs/ugrf/paper.md` (+ PDF) | Short paper (4–6 pages): problem, related work, system architecture, methods (F-01…F-08), evaluation RQ1–RQ9, results, limitations, ethics, conclusion | M2 (methods/results), M3/M1/M5 (architecture, security, deployment), M4 (UI), M6 (evaluation, usability) |
| `docs/ugrf/poster/` | Poster content and final PDF | M6 content, M4 design |
| `docs/ugrf/slides/` | 8–10 minute presentation | M6 content, M4 design |
| `docs/ugrf/qa-preparation.md` | 30 likely questions with agreed answers (research validity, synthetic data, Arabic OCR limits, security, privacy, cost) | All |
| `docs/ugrf/evidence-pack.md` | Links to test reports, CI runs, research results, drills, UAT, deployment | M6 |

All numbers in the package come from the final results files; M6 checks every number against its source (traceable citation per number).

#### QA-02-K — Demonstration plan and rehearsals (F-30) — P0, F5

* `docs/ugrf/demo-script.md`: the storyline in Section 17.2 with exact clicks, accounts, documents, expected results, timings and fallback steps.
* Three full rehearsals (W8), the last one at the venue time of day if possible; timings recorded; issues fixed or worked around.
* Fallback ladder: production → offline kit → recorded video → screenshots in slides.

#### QA-02-L — Defect management, regression and release readiness (review item 3) — P0, continuous

* All defects as GitHub Issues with severity, owner, steps, evidence; project board kept current (labels per feature ID).
* Regression: full suites after every merge to `dev` (CI) and before each milestone.
* `docs/testing/test-report.md` v2 (final measured results, all suites, coverage, performance, security, UAT) and `docs/testing/release-readiness.md` v2 with the go/no-go recommendation for `v1.0.0` and for the UGRF demo.

### 14.3 Technical Specifications

* pytest (integration/security), Playwright (Chromium, Firefox, WebKit), `@axe-core/playwright`, `otplib`, k6, OWASP ZAP (Docker), coverage tools from each stack.
* Test data: fictional only; `tests/` refuses databases not ending in `_test` (existing rule) except staging/production runs, which use the dedicated smoke/demo companies and never modify other data.
* All suites runnable locally with one command each and in CI.

### 14.4 Required Deliverables

| Deliverable | Location |
|---|---|
| Requirements baseline, IDs and sign-off | `docs/requirements/`, `docs/testing/requirements-v2.md` |
| Test plan, environment, cases, traceability, reports | `docs/testing/` |
| Integration, security, E2E, performance suites | `tests/integration/`, `tests/security/`, `tests/e2e/`, `tests/performance/` |
| Threat model, ASVS checklist, ZAP reports | `docs/security/` |
| UAT, usability study, AI verification | `docs/testing/uat-results.md`, `docs/research/usability-study.md`, `docs/testing/ai-verification.md` |
| UGRF package | `docs/ugrf/` |
| Release readiness decision | `docs/testing/release-readiness.md` |

### 14.5 Dependencies on Other Members

| From | Need | When |
|---|---|---|
| Supervisor/team | SRS or baseline sign-off | W1 |
| M3 | OpenAPI (for matrix generation), test hooks (time control in test builds), staging APIs | W2–W6 |
| M5 | Composed stack in CI, staging/production, nightly pipeline, ZAP target | W2–W7 |
| M1 | Demo and performance datasets (H-15) | W6 |
| M2 | Methodology (W2), final results (H-18) | W2, W7 |
| M4 | Stable selectors (`data-testid`), integrated UI (H-16), manual screenshots | W6–W7 |

### 14.6 Integration Responsibilities and Handoffs

| Handoff | Content | Receiver | Due |
|---|---|---|---|
| H-06 | Requirement IDs, test plan v2, RBAC test matrix | All | W2 end |
| — | Integration and security results for IM2 features | All | W4 end |
| — | E2E, load, ZAP results for IM3 | All | W6 end |
| — | Full regression + AI verification for IM4 | All | W7 end |
| H-19 | UAT results and release-readiness decision | All, supervisor | W8 mid |
| — | Final UGRF package and rehearsals complete | Team | W8 end (IM5) |

M6 runs the **milestone gate review** at each IM (Section 15.1) and can block a milestone with evidence.

### 14.7 Suggested Sprint Plan and Priority

| Sprint | Work | Priority |
|---|---|---|
| F1 | QA-02-A, B; RBAC matrix framework; UAT plan and consent form draft; H-06 | P0 |
| F2 | QA-02-C, D for IM2 features; methodology review (with M2); D8 test questions (with M4) | P0 |
| F3 | QA-02-C/D remainder, E, F (first run), G | P0 |
| F4 | Full regression, F (final), I, J (draft), L; IM4 gate | P0 |
| F5 | QA-02-H (UAT), J (final), K (rehearsals), L (release decision); IM5 gate | P0 |

### 14.8 Automated and Manual Testing Requirements

This assignment *is* testing; the required evidence is:

* Automated: all suites in 14.2 C, D, F, G green in CI and against staging/production as specified; 3 consecutive green E2E runs at IM4 and IM5.
* Manual: exploratory sessions per feature (≥ 30 minutes per feature group, charter + notes), security session, keyboard/screen-reader checks with M4, UAT sessions, demo rehearsals.

### 14.9 Acceptance Criteria

* 100% of requirements in the baseline have ≥ 1 passing test or a documented manual verification; traceability has no blocked rows.
* All automated suites pass; coverage gates met; E2E stable.
* 0 open Critical/High defects; Medium/Low defects documented with workarounds.
* Performance, security and accessibility targets met with reports.
* UAT executed with ≥ 6 participants; SUS ≥ 70; task success ≥ 85%.
* AI results independently reproduced.
* UGRF package complete; three rehearsals done; fallback ladder tested.

### 14.10 Definition of Done

* All QA documents final and consistent with the measured results.
* Release-readiness recommendation signed by all six members.
* Final Acceptance Checklist (Section 20) completed with evidence links.

### 14.11 Final Expected Outcome

Independent, documented evidence that DocFlow AI v1.0 meets every requirement, is secure, performs within its targets, is usable by real people, and that its research claims are reproducible. The team also has a rehearsed, fail-safe UGRF presentation and demonstration.

---

## 15. Integration Plan

### 15.1 Milestone gate reviews

M6 chairs each gate. A gate passes only with evidence (links to CI runs, staging URLs, reports). A failed gate gets a recovery plan with owners and dates within 24 hours; the next sprint starts with that plan.

| Gate | Exit criteria |
|---|---|
| **IM1** (W2 end) | AI contract v2, OpenAPI v2 draft, schema v2 design and permission matrix merged and confirmed by receivers; migrations `100`–`107` merged; staging over HTTPS running the current app; all workflows green on GitHub; branch protection on; OBS-01 resolved; requirement baseline (or sign-off) and test plan v2 published; methodology draft |
| **IM2** (W4 end) | On staging, end to end through the UI: 4 roles, 2FA, sessions/revocation, lockout, audit + verification, employee/company management, approval v2, notifications, document management, durable worker, RLS active (app runs as `docflow_app`), extraction v2 with Arabic and evidence highlighting; integration/security tests for these green; monitoring + backups running on staging; **research test sets frozen** |
| **IM3** (W6 end) — feature freeze | Every feature F-01…F-24 integrated on staging; first full `evaluate_final.py` run; E2E-06…22 implemented; first load test and ZAP scan run; demo dataset loaded; no new features after this gate |
| **IM4** (W7 end) | `v1.0.0-rc.1` in production via CD; all automated suites green (3 consecutive E2E runs); coverage, performance, accessibility and security targets met or defects assigned with fix dates within W8 day 2; rollback and DR drills done; final research results; docs and UML updated; AI results reproduced by M6 |
| **IM5** (W8, ≥ 7 days before UGRF) — code freeze | UAT done and reported; 0 open Critical/High; `v1.0.0` tagged and deployed; Final Acceptance Checklist complete; UGRF package complete; 3 rehearsals done; offline kit tested |

### 15.2 Integration rhythm

* **`dev` is always deployable.** Every PR merges only with green CI and deploys to staging automatically; a broken staging is fixed or reverted the same day.
* **Contract tests** guard the seams: AI contract v2 schema tests (M2 ↔ M3), OpenAPI drift check (M3 ↔ M4), RBAC matrix generated from OpenAPI (M3 ↔ M6), migration rebuild test (M1 ↔ M3).
* **Weekly integration session** (60 min, led by M3, all members): demo of newly integrated slices on staging, contract issues, blocker review. Notes in `docs/coordination/integration-log.md`.
* **Daily asynchronous stand-up** in the team channel: done / next / blocked (with the blocking handoff ID).
* **Pairing for seams:** M1+M3 for RLS switch (W3), M2+M3 for each AI handoff, M3+M4 for auth/refresh (W3), M5+M6 for pipelines (W2–W3).

### 15.3 Change control

Any change to a shared decision (Section 6), a frozen contract (after IM1) or a frozen research test set (after IM2) requires:

1. A GitHub Issue labelled `change-request` describing the change, reason and affected members.
2. Approval by every affected owner and by M6 (for testability) within 2 working days.
3. Updates to this document's affected section (version note), the contract docs and tests **in the same PR** as the change.

After IM3, only defect fixes are allowed. After IM5, only Critical fixes approved by all six members.

### 15.4 Integration proof matrix

| Seam | Proven by |
|---|---|
| DB ↔ Backend | Backend PostgreSQL suite as `docflow_app`; migration rebuild test |
| AI ↔ Backend | Contract v2 tests; integration tests with real OCR (EN + AR) |
| Intelligence ↔ Backend ↔ DB | Integration tests on seeded history (duplicates, anomalies, suggestions, forecast, copilot) |
| Backend ↔ Frontend | E2E-01…22 on staging; OpenAPI drift check |
| Security across layers | RBAC matrix + IDOR + RLS tests; ZAP; threat model |
| App ↔ Infrastructure | Smoke test after every deploy; monitoring probes; restore test |
| Whole system ↔ users | UAT and usability study |

---

## 16. Global Quality Gates and Commands

| Gate | Command / location | Owner | Required result |
|---|---|---|---|
| Database | `pytest database/tests` + rebuild verify (PostgreSQL 16) | M1 | All pass, twice |
| AI | `pytest ai/tests`; regression on D0 | M2 | All pass (live-LLM skips allowed and documented); D0 no regression; coverage ≥ 85% (`ai/intelligence/` ≥ 90%) |
| Research | `make eval-final` | M2, verified by M6 | Results generated; Section 7.2 gates met or handled per 7.2 |
| Backend | `ruff check .`; `pytest --cov` (PostgreSQL, `docflow_app`) | M3 | Clean; all pass; ≥ 85% |
| Frontend | `npm run lint`; `npm test -- --coverage`; `npm run build` | M4 | 0 errors/0 warnings; all pass; ≥ 75%; build OK |
| Integration / security | `pytest tests/integration tests/security` | M6 | All pass, 0 skipped in CI |
| E2E + a11y | `npx playwright test` (Chromium full; Firefox/WebKit subset) | M6 | All pass, 3 consecutive runs; 0 serious/critical axe issues |
| Performance | `k6 run tests/performance/*.js` on staging | M6 | Section 6.12 targets |
| Infrastructure | `infrastructure-ci.yml`, `devops/tests/*`, smoke | M5 | All pass |
| Supply chain | Trivy, pip-audit, npm audit, gitleaks, ZAP | M5, M6 | 0 open Critical/High |
| Deployment | `deploy.yml` → smoke on public URL | M5 | Green, rollback path verified |
| Recovery | restore test, DR drill | M5 | Pass, RTO ≤ 1 h, RPO ≤ 24 h |

---

## 17. UGRF Research and Demonstration Plan

### 17.1 UGRF deliverables and internal deadlines

| Deliverable | Internal deadline | Owner |
|---|---|---|
| Title, abstract, author list | W6 (or the UGRF abstract deadline if earlier — then drafted from IM2 results and updated) | M6 (all contribute) |
| Paper draft with placeholders only for final numbers | W7 | M6, M2 |
| Final numbers inserted, every number traced to a results file | W8 day 2 | M2, M6 |
| Poster and slides final PDFs | W8 day 4 | M4 (design), M6 (content) |
| Demo video | W8 day 4 | M4 |
| Q&A preparation, evidence pack | W8 day 5 | M6 (all) |
| 3 rehearsals | W8 | All |

If UGRF requires a different format (e.g. extended abstract only, specific poster size or template), M6 adapts the package in W1 after reading the UGRF call; content requirements here stay the same.

### 17.2 Live demo storyline (≈ 10 minutes)

| # | Step | Shows | Presenter | Time |
|---|---|---|---|---|
| 1 | Owner logs in with password + authenticator code | F-12, F-13 | M3 | 0:30 |
| 2 | Owner dashboard (dark mode): KPIs, forecast band, risks, two validation counters | F-17, F-18, F-07 | M4 | 1:00 |
| 3 | Employee uploads an Arabic scanned invoice and an English PDF; processing status updates | F-02, F-21 | M2 | 1:00 |
| 4 | Review page: click total → evidence highlighted on the Arabic scan; confidence reasons | F-03, F-01 | M2 | 1:30 |
| 5 | Re-scanned copy flagged as duplicate (side by side); price-increase anomaly raises risk to HIGH | F-06, F-05 | M2 | 1:00 |
| 6 | Smart PO suggestion accepted; line differences shown | F-08 | M2 | 0:45 |
| 7 | Approval: Employee cannot approve; Manager approves step 1; Admin gives final approval because of HIGH risk; notifications appear | F-15, F-19, F-09 | M3 | 1:30 |
| 8 | Copilot: "How much did we spend with Nile Supplies last quarter?" and an Arabic question; citations open documents | F-04 | M2 | 1:00 |
| 9 | Audit log: today's actions; integrity verification passes | F-14 | M3 | 0:30 |
| 10 | Grafana health dashboard and HTTPS padlock; one research results slide | F-23, F-24, RQ1–RQ9 | M5 / M6 | 0:45 |

Isolation (F-16) is demonstrated in Q&A on request by logging in as the second demo company.

### 17.3 Demo accounts and data

* Demo companies "Nile Valley Trading" and "Delta Office Supplies" from DB-02-J; accounts for every role listed in `docs/ugrf/demo-accounts.md` (demo-only passwords, rotated after UGRF).
* The Owner demo account's authenticator is enrolled on two team phones (redundancy).
* `make demo-reset` before every rehearsal and before the event.

### 17.4 Media storage

The demo video and large binaries are not committed to git. They are stored in the team's shared drive with a link and SHA-256 checksum in `docs/ugrf/README.md`, plus a copy on the demo laptop and a USB drive.

### 17.5 Day-of-event checklist (owner M6, executed with M5)

* [ ] `predemo-check.sh` green against production (health, certificate, backup freshness, worker test document, demo logins).
* [ ] `make demo-reset` done; screenshots of the starting state taken.
* [ ] Offline laptop kit started and verified with Wi-Fi off.
* [ ] Video and slides available offline on two devices.
* [ ] Two phones with the Owner authenticator charged.
* [ ] Presenter order and timings confirmed; Q&A owners per topic assigned.
* [ ] Monitoring alerts routed to a phone that is with M5 at the event.

### 17.6 Roles at the event

M6 — host and timekeeper; M2 — AI and research questions; M3 — security and architecture; M4 — UI and live driving; M5 — environment, fallback switching; M1 — data model, privacy and isolation questions.

---

## 18. Risk Register

| # | Risk | Likelihood | Impact | Mitigation | Owner |
|---|---|---|---|---|---|
| R1 | Fewer than 8 weeks before UGRF | Medium | High | Compress sprints, pair on critical path, keep scope (MVPs already minimal); escalate early to supervisor | M6 |
| R2 | Hosting not available or blocked | Medium | High | Decision by W1 day 3; Cloudflare Tunnel fallback; offline kit | M5 |
| R3 | RLS breaks existing queries | Medium | High | Done in F2 with pairing; full suites as `docflow_app`; fail-closed tests | M1, M3 |
| R4 | Arabic OCR accuracy low | Medium | Medium | `tessdata_best` comparison; preprocessing; honest reporting; demo uses a clean Arabic scan plus a degraded one | M2 |
| R5 | Ranker gives no gain | Medium | Low | Fallback in Section 8.6; negative result reported; calibration and evidence still delivered | M2 |
| R6 | Refresh/CSRF/cookie issues in browsers | Medium | Medium | Early auth slice on staging (W3); E2E-06/07/22; cross-browser subset | M3, M4 |
| R7 | Worker/OCR too slow on small VM | Medium | Medium | AI-02-K optimizations; concurrency tuning; VM size recommendation; load test in F3 | M2, M5 |
| R8 | UAT participants unavailable | Low | Medium | Recruit in W5, schedule in W8 day 1–3, 8 invited for ≥ 6 sessions | M6 |
| R9 | Demo account lockout or 2FA phone missing | Low | High | Two enrolled phones; recovery codes printed and sealed; demo reset script | M5, M6 |
| R10 | Secret leaked in git | Low | High | gitleaks in CI; secrets only in env files and GitHub Environments; rotation procedure | M5 |
| R11 | Member unavailable (illness) | Medium | High | Every component has a reviewer who knows it (Section headers); docs kept current; pairing on seams | All |
| R12 | Research results overstated | Low | High | Frozen test sets, independent reproduction (QA-02-I), every number traced (QA-02-J), limitations section | M2, M6 |

---

## 19. Submission and Support Routing

* Work items are GitHub Issues labelled with the task ID (e.g. `BE-02-F`) and feature ID (e.g. `F-15`), tracked on the project board (columns: Backlog, Ready, In progress, Review, On staging, Verified by QA, Done).
* One branch and one PR per task item from `dev`; PR description includes: task/feature IDs, what changed, tests added and results, docs updated, screenshots for UI, migration/rollback notes, known limitations. CODEOWNERS reviewers are requested automatically.
* A task item is **Done** only after M6 marks it "Verified by QA" on staging.
* Routing: schema questions → M1; AI outputs, evidence, intelligence, research → M2; APIs, permissions, workflow → M3; UI/UX and accessibility → M4; environments, CI/CD, secrets, monitoring → M5; requirements, tests, UAT, UGRF package → M6. Scope changes → change control (15.3).

---

## 20. FINAL PROJECT ACCEPTANCE CHECKLIST

DocFlow AI is **complete and ready for UGRF** only when every item below is ticked and has an evidence link (CI run, report, URL, screenshot or document). M6 maintains this list in `docs/testing/final-acceptance.md` with the evidence column; all six members sign it at IM5.

### A. Features — AI & Intelligence

* [ ] F-01 Layout-aware ranker and calibrated confidence in production; ablation reported; no regression on D0.
* [ ] F-02 Arabic and bilingual invoices/POs (PDF, scan, photo) extracted end to end in production; Tesseract `ara` present in all images.
* [ ] F-03 Every extracted value has evidence (page + box + reasons) or an explicit `NO_EVIDENCE`; highlighting works in the review UI.
* [ ] F-04 Copilot answers all 13 intents in English and Arabic with citations; unsupported questions handled; permission per intent enforced.
* [ ] F-05 Anomaly signals A1–A8 detected, explained, scored; HIGH risk escalates approval; resolution with notes.
* [ ] F-06 Duplicate detection covers same file, same supplier+number (fuzzy), same content (re-scan) and probable duplicates with explanations.
* [ ] F-07 Monthly spend analysis and 3-month forecast with interval, method and backtest error; insufficient-data state.
* [ ] F-08 Ranked PO suggestions with breakdown and line alignment; supplier entity, profiles and price-change insights.

### B. Features — Security & Management

* [ ] F-09 Four roles; permission matrix enforced on every endpoint (matrix test green); UI reflects permissions.
* [ ] F-10 Employee management (create, edit, role/limit, deactivate/reactivate, reset password, reset 2FA) and company settings/ownership transfer.
* [ ] F-11 Profiles and settings (name, phone, theme, password, notification preferences, security page).
* [ ] F-12 TOTP 2FA with recovery codes; enforced for Owner/Admin in production.
* [ ] F-13 15-min access tokens, rotating refresh cookies, reuse detection, idle/absolute expiry, session list/revoke, logout-all, lockout, rate limits (app + proxy), CSRF protection.
* [ ] F-14 Audit log records all mandatory actions; append-only; hash chain verifies; viewer, filters and export for Owner/Admin.
* [ ] F-15 Approval policy: limits, dual approval, separation of duties, high-risk and foreign-currency rules, rejection with reason, revision invalidation.
* [ ] F-16 RLS on all tenant tables; app runs as `docflow_app`; cross-tenant access fails at database level (test evidence).

### C. Features — Frontend & Business

* [ ] F-17 Consistent design system; light/dark/system themes on every page; responsive ≥ 360 px; WCAG 2.1 AA checks pass.
* [ ] F-18 Role-aware dashboards; analytics, supplier and six report types with CSV/XLSX export and print view; two separate validation counters.
* [ ] F-19 In-app notifications N1–N10 with preferences, unread count and deep links.
* [ ] F-20 Advanced filters/sorting, bulk actions, archive/restore, comments, activity timeline.
* [ ] F-21 Durable job queue and worker; no job lost on restart (resilience test evidence).
* [ ] F-22 Analytics views; deterministic demo dataset; performance dataset; `make demo-reset` < 2 min.

### D. Integration

* [ ] All handoffs H-01…H-20 confirmed by their receivers.
* [ ] Milestone gates IM1–IM5 passed with recorded evidence.
* [ ] AI contract v2 tests, OpenAPI drift check and migration rebuild test green.
* [ ] No mocks, fake adapters or demo modes active in the production build/configuration (`AI_MODE=RULES_ONLY` default, real AI adapter, PostgreSQL storage).
* [ ] Carry-over items 1–14 from the task review all closed (Section 3 table, with evidence).

### E. Security (F-26)

* [ ] Threat model and ASVS L1 checklist complete; every High risk mitigated.
* [ ] ZAP baseline + authenticated API scan: 0 open High.
* [ ] Trivy (fixable Critical/High), pip-audit, npm audit, gitleaks: clean or documented exception approved by M6 and M5.
* [ ] TLS grade ≥ A; HSTS, CSP and other headers verified; only ports 22/80/443 open; DB and `/metrics` not public.
* [ ] No secrets in the repository; secrets inventory and rotation procedure documented.
* [ ] Logs and audit entries contain no passwords, tokens, TOTP secrets or document contents (test evidence).

### F. Testing and quality (F-27, F-28, F-29)

* [ ] All suites green: database, AI, backend, frontend, integration, security, E2E (3 consecutive runs), accessibility, infrastructure.
* [ ] Coverage gates met: backend ≥ 85%, `ai/` ≥ 85% (`ai/intelligence/` ≥ 90%), frontend ≥ 75%.
* [ ] Performance targets (Section 6.12) met in load, burst and soak tests on the production-sized environment.
* [ ] Cross-browser subset green on Firefox and WebKit.
* [ ] Traceability: 100% of baseline requirements covered; no blocked rows.
* [ ] 0 open Critical/High defects; remaining Medium/Low documented with workarounds.
* [ ] UAT with ≥ 6 participants: task success ≥ 85%, SUS ≥ 70; results documented.

### G. Deployment and operations (F-23, F-24, F-25)

* [ ] Production and staging live over HTTPS; `v1.0.0` deployed by the CD pipeline from a tag.
* [ ] Post-deploy smoke test green on production; automatic rollback verified once.
* [ ] Monitoring dashboards live; each alert tested and received.
* [ ] Nightly encrypted off-site backups running; weekly restore test passing; DR drill RTO ≤ 1 h, RPO ≤ 24 h.
* [ ] Branch protection and required checks active; all workflows green on GitHub.
* [ ] OBS-01 resolved; `devops/tests` pass in CI.
* [ ] Operations runbook, incident response and release/rollback guides usable by a member other than M5 (verified by M6).

### H. Documentation and UML

* [ ] READMEs (root, backend, frontend, ai, database, devops, tests) current.
* [ ] `docs/api.md` + `docs/openapi.json` cover every endpoint.
* [ ] Database: ERD v2, data dictionary, RLS, audit, performance, migration guide.
* [ ] AI: architecture v2, contract v2, Arabic, reason codes, intelligence, copilot, datasets, evaluation, limitations.
* [ ] Backend: architecture, business rules, security; Frontend: architecture, pages, quality; DevOps: all `docs/devops/` documents; `docs/deployment.md` not blocked.
* [ ] UML/diagrams regenerated with `make diagrams`: use cases per role, class v2, component v2, deployment v2, ERD v2, state v2, sequences (2FA login/refresh, upload→worker→AI v2, two-level approval, copilot), AI pipeline v2, CI/CD v2, monitoring, network, navigation map, threat-model data flow.
* [ ] User manual v2 per role with current light/dark screenshots.

### I. Research (F-30)

* [ ] Methodology frozen at IM2; test-set manifests unchanged (hash check).
* [ ] RQ1–RQ8 results generated by `make eval-final`; RQ9 from UAT; all gates met or handled per Section 7.2 and reported as measured.
* [ ] Statistical reporting (CIs, McNemar, ECE) and ablation included; ≥ 20 analysed errors; limitations and threats to validity written.
* [ ] Results independently reproduced by M6 with identical numbers.
* [ ] Every number in the abstract, paper, poster and slides traced to a results file.

### J. UGRF demonstration readiness (F-30)

* [ ] Abstract, paper, poster, slides and Q&A document final and submitted per UGRF rules.
* [ ] Demo script final; three full rehearsals within time.
* [ ] Production demo environment reset and verified with `predemo-check.sh`.
* [ ] Offline demo kit verified with internet disabled; demo video and slides available offline on two devices.
* [ ] Demo accounts work; Owner authenticator on two phones; recovery codes secured.
* [ ] Event roles assigned (Section 17.6).

### K. Project closure

* [ ] All six assignments (DB-02, AI-02, BE-02, FE-02, OPS-02, QA-02) meet their Acceptance Criteria and Definition of Done.
* [ ] Release-readiness recommendation: **GO** for `v1.0.0` and the UGRF demonstration, signed by all six members.
* [ ] No remaining required development phase, unassigned responsibility, open blocker or unresolved critical bug.

**When every box above is ticked, DocFlow AI is a complete, secure, deployed, tested, documented and research-evaluated product ready for UGRF.**
