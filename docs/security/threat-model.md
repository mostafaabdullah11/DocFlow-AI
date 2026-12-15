# DocFlow AI — Threat Model (QA-02-E)

| | |
|---|---|
| Version | 1.0 — 2026-12-15 |
| Owner | M6 (QA) with input from M3 (backend) and M5 (DevOps) |
| Scope | Release configuration: `compose.prod.yaml` (Caddy → frontend/Nginx → backend → PostgreSQL, worker), email and ETA connectors |
| Method | Data-flow diagram, trust boundaries, STRIDE per component; each mitigation is mapped to the code that implements it and the automated test that proves it |
| Status | Reviewed against the code on 2026-12-15. The joint 2-hour manual session with M3/M5 on staging and the OWASP ZAP scans are **NOT RUN** (no staging environment was available); see §6 |

## 1. Data-flow diagram

```mermaid
flowchart LR
    subgraph Internet["Untrusted: Internet"]
        U[Browser user<br/>Owner/Admin/Manager/Employee]
        A[Attacker]
        MP[Mail providers<br/>Gmail / Microsoft Graph]
        ETA[Egyptian ETA<br/>eInvoicing API]
    end
    subgraph Edge["Boundary 1: public edge (TLS)"]
        C[Caddy<br/>HTTPS, HSTS, headers]
    end
    subgraph App["Boundary 2: application network"]
        F[Frontend SPA<br/>Nginx static]
        B[Backend API<br/>FastAPI]
        W[Worker<br/>OCR / extraction child process]
    end
    subgraph Data["Boundary 3: internal database network (no egress)"]
        P[(PostgreSQL<br/>RLS, audit chain,<br/>file bytes)]
    end
    U -- HTTPS --> C
    A -. HTTPS .-> C
    C --> F
    C -- /api --> B
    B -- SQL as docflow_app, SET app.company_id --> P
    W -- claim jobs / store results --> P
    B -- OAuth2 tokens (encrypted at rest) --> MP
    B -- read-only API --> ETA
    MP -- attachments (untrusted) --> B
```

Trust boundaries: (1) Internet → edge; (2) edge → application containers;
(3) application → database (internal network, `internal: true`); (4) backend →
external providers (outbound only); (5) document content → AI/OCR (all file and
mail content is untrusted data, never instructions).

## 2. Assets

| Asset | Why it matters |
|---|---|
| Company financial documents and extracted data | Confidential per tenant; integrity drives payments |
| Approval decisions and ledger postings | Fraud target (approve own invoice, over-limit, double posting) |
| Credentials, refresh sessions, TOTP secrets, recovery codes | Account takeover |
| OAuth tokens for mailboxes, ETA credentials | Access to third-party systems |
| Audit log | Non-repudiation; tamper evidence |
| Availability of processing queue | Business continuity |

## 3. STRIDE analysis

| # | Component / flow | Threat (STRIDE) | Mitigation (implementation) | Verification |
|---|---|---|---|---|
| T1 | Login | **S** credential stuffing / brute force | Per-IP throttle 20/min (`auth_ip_attempts_recent`), per-account lockout after 5 failures, dummy hash for unknown users | `tests/security/test_api_security.py::test_tc_sec_14`, `test_tc_auth_05` |
| T2 | Privileged login | **S** stolen password of Owner/Admin | Mandatory TOTP (`require_2fa_for_privileged`), challenge burned after 5 wrong codes, TOTP step replay refused (`users.mfa_last_step`) | `tests/security/test_sessions_mfa.py` (3 tests), `test_tc_sec_15` |
| T3 | Refresh session | **S/E** stolen refresh token reused | Rotation on every refresh; reuse of a rotated token revokes the whole family and is audited (`auth.refresh_reuse`) | `test_refresh_rotates_and_reuse_revokes_the_whole_family` |
| T4 | Cookie-authenticated endpoints | **T** CSRF | Double-submit token (`docflow_csrf` cookie = `X-CSRF-Token`), `SameSite=Strict`, refresh cookie scoped to `/auth`, `HttpOnly` | `test_refresh_and_logout_require_matching_csrf_token` |
| T5 | Access token | **S** token used after logout / revocation | Access token carries session family `sid`, validated against `user_sessions` on every request | `test_logout_revokes_access_and_refresh`, `test_logout_all_…`, `test_admin_revoking_sessions_…` |
| T6 | Any ID-bearing endpoint | **I/E** IDOR across companies | Company from token only; PostgreSQL Row-Level Security with `app.company_id`; not-found (404) for foreign IDs | `test_tc_iso_01..03`, `tests/security/test_isolation_v2.py` (5 tests), `database/tests/test_company_isolation.py` |
| T7 | Role-restricted actions | **E** Employee approves, Manager manages users | `require_permission` / `check_permission` from the single matrix `backend/app/core/permissions.py` | `tests/security/test_rbac_matrix.py` (169 operations × 4 roles), `test_rbac_behaviour.py` (13 tests) |
| T8 | Approval | **E/R** self-approval, over-limit, single approver for large amounts | SoD (uploader/reviewer), manager limits, dual approval ≥ threshold, admin for foreign currency/high risk, revision and progress checks | `tests/integration/test_approval_v2.py` (10 tests) |
| T9 | Upload | **T/D** malicious files, zip bombs, oversized | Magic-byte validation, size limit (413), page limit, OCR in a child process with a timeout | `test_tc_sec_06..09` |
| T10 | Comments, supplier names, file names | **T** stored XSS | JSON-only API, `X-Content-Type-Options: nosniff`, React escaping; the only `dangerouslySetInnerHTML` renders a static navigation-icon map (`AriesWorkspace.tsx`), never user data | `test_markup_in_comments_is_returned_as_inert_json` |
| T11 | Exports (CSV/XLSX, audit CSV) | **T** formula injection | Cells starting with `= + - @` / control characters prefixed with `'` | `test_every_formula_trigger_is_neutralised_in_exports[csv,xlsx]`, `test_audit_export_neutralises_hostile_user_agent` |
| T12 | Copilot / document text / email bodies | **T/E** prompt injection | Deterministic NLU + parameterised SQL templates; copilot is read-only; LLM disabled by default; untrusted text never selects an action | `test_prompt_injection_in_document_text_is_inert`, `test_copilot_question_bounds` |
| T13 | Filters and copilot slots | **T** SQL injection | SQLAlchemy bound parameters; RLS as second line | `test_tc_sec_10` |
| T14 | Audit log | **R/T** deletion or edit of evidence | Append-only trigger, no UPDATE/DELETE grant to `docflow_app`, per-company hash chain with verification endpoint | `tests/integration/test_audit_and_jobs.py` (tamper detected at exact row) |
| T15 | Errors and logs | **I** stack traces, secrets, document content | Uniform error envelope, structured logs without bodies, job errors sanitised | `test_tc_sec_13`, `test_failing_extraction_is_retried_then_dead_…` |
| T16 | Processing queue | **D** stuck or poison jobs | Lease + retry with backoff, DEAD after max attempts, document stays reviewable for manual entry | `test_failing_extraction_…`, `test_successful_job_runs_once_…` |
| T17 | ETA connector | **T/E** DocFlow altering tax records | Integration exposes read/sync only; no submit/cancel endpoints | `test_eta_integration_exposes_no_submission_or_mutation_of_tax_records` |
| T18 | Mail connector | **I** over-collection, token theft | OAuth consent; granted scopes must be a subset of the requested set and provider URLs are allow-listed (`backend/app/integrations/mail_oauth.py`); tokens encrypted at rest (Fernet); retention endpoint | `backend/tests/test_mail_oauth.py`, `test_email_ingestion.py` (M3). Live provider access: see `docs/testing/external-access-readiness.md` |
| T19 | Edge / transport | **I** downgrade, clickjacking | HTTPS only via Caddy, HSTS on HTTPS, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Permissions-Policy` | Header assertions in `test_markup_in_comments_…`; HSTS needs the staging check in §6 |
| T20 | Database network | **E** direct DB access | DB on an `internal` network, ports bound to 127.0.0.1, least-privilege `docflow_app` role | `compose.prod.yaml`; `database/tests/test_security_workflow_v2.py` |

## 4. Residual risks and findings

| ID | Finding | Severity | Status |
|---|---|---|---|
| R1 | Several role-restricted endpoints validate the request body before checking the permission, so an unauthorised role receives `422` with field names instead of `403` for an invalid body. With a valid body the response is `403` (proven by `test_rbac_behaviour.py`). Disclosure is limited to the public OpenAPI schema. | Low | Open — recommend authorisation dependencies before body parsing (M3) |
| R2 | ZAP baseline/API scans and the manual staging session have not been run. | — | NOT RUN — needs staging (M5) |
| R3 | Dependency vulnerability audit (`pip-audit`, `npm audit`) not run locally, to avoid sending the dependency inventory to an external service from a developer machine. | — | Assigned to CI |
| R4 | A laptop going to sleep during a long test run expires 15-minute access tokens and makes one test fail (observed 2026-12-15, Windows Kernel-Power event 42). Not a product defect. | Info | Documented in the test report |

## 5. Mapping to tasks

T1–T5 → BE-02-B/C, QA-02-C/D · T6–T8 → DB-02-H, BE-02-A, QA-02-D/T · T9–T13 → BE-02-O, AI-02, QA-02-D/N ·
T14 → DB-02, BE-02, QA-02-C · T16 → BE-02 worker, QA-02-C · T17–T18 → OPS-02, QA-02-M/O/T · T19–T20 → OPS-02-F.

## 6. Not yet verified (needs staging)

* OWASP ZAP baseline scan and authenticated API scan using `docs/openapi.production.json`.
* HSTS, TLS configuration and certificate on the public hostname.
* The joint 2-hour manual security session (M3, M5, M6).
