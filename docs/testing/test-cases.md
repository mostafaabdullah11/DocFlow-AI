# DocFlow AI — Test Cases

QA-01 §C. Every test case below is automated; the *Evidence* column names the
test function (`tests/integration/…`, `tests/security/…`) or Playwright spec
(`tests/e2e/…`). *Actual/Status* is the result of the run on **2026-12-04**
([test-report.md](test-report.md)). No defects were open against these cases
at the end of the run, so the *Bug* column is omitted (all "—").

**Common preconditions:** migrated `_test` PostgreSQL database; backend with
`AUTH_STORAGE=postgres`, `AI_PROCESSING_MODE=real`, `DOCFLOW_ENABLE_LLM=0`;
each test registers its own fictional company (`tenant`) and, where needed, a
second company (`other_tenant`). **Test data:** fictional documents from
`ai-eval/documents/` (e.g. `invoice_with_items_01.pdf`: INV-EVAL-001, ABC
Supplies, 3 items, total 3420.00 EGP) and generated invoice data
(`qa_support.invoice_data`: 3 × 1000.00, tax 420.00, total 3420.00).

Type: P = positive, N = negative, B = boundary, I = invalid input,
A = authorization, INT = integration, E = error handling, R = recovery,
E2E = end-to-end.

## Authentication and users — `tests/integration/test_auth_integration.py`

| ID | Req | Type | Title / objective | Steps (summary) | Expected | Status |
|---|---|---|---|---|---|---|
| TC-AUTH-01 | REQ-AUTH-1 | P | Registration creates company and admin | POST /auth/register-company with valid data; inspect DB | 201; company and ADMIN user rows; password stored as Argon2 hash | PASS |
| TC-AUTH-02 | REQ-AUTH-1 | N | Duplicate e-mail regardless of case | Register twice, second time upper-case e-mail | 409 conflict | PASS |
| TC-AUTH-03 | REQ-AUTH-1 | I | Invalid registration input | Missing fields, invalid e-mail, short password | 422, nothing created | PASS |
| TC-AUTH-04 | REQ-AUTH-2 | P | Login and current user | Login; GET /auth/me with token | 200; correct user, role, company | PASS |
| TC-AUTH-05 | REQ-AUTH-2 | N | Wrong password / unknown e-mail | Login with both | 401 with identical error body (no enumeration) | PASS |
| TC-AUTH-06 | REQ-AUTH-3 | P | Admin creates employee; list is company-scoped | POST /users; GET /users in both companies | Employee listed only in own company | PASS |
| TC-AUTH-07 | REQ-AUTH-3 | A | Employee cannot use admin routes | Employee calls POST/GET /users | 403 | PASS |
| TC-AUTH-08 | REQ-AUTH-2 | N | Inactive account cannot log in | Deactivate user in DB; login | 401 | PASS |

## Upload, processing and retrieval — `tests/integration/test_document_processing.py`

| ID | Req | Type | Title / objective | Steps (summary) | Expected | Status |
|---|---|---|---|---|---|---|
| TC-UP-01 | REQ-UP-1, REQ-AI-1 | P/INT | Searchable PDF stored and processed | Upload invoice PDF | 201; SHA-256 stored; extraction SUCCESS via PDF text; status PENDING_REVIEW | PASS |
| TC-UP-02 | REQ-UP-1 | P | Original file returned unchanged | GET /documents/{id}/file | Bytes identical, no-store headers | PASS |
| TC-UP-03 | REQ-AI-1 | P/INT | Image processed with OCR | Upload PNG invoice | Extraction via OCR, fields populated | PASS |
| TC-UP-04 | REQ-UP-1 | P | Purchase order upload | Upload PO PDF as `PO` | PO fields and items extracted | PASS |
| TC-PROC-01 | REQ-PROC-1 | P/R | Status endpoint and reprocess | GET status; POST reprocess | Terminal status; reprocess returns 202 and completes | PASS |
| TC-PROC-02 | REQ-AI-2 | E/R | Unreadable document fails safely | Upload blank PDF | Outcome FAILED, status PENDING_REVIEW, editable | PASS |
| TC-DOC-01 | REQ-DOC-1 | P/B | Search, filters, pagination | Several uploads; search, type/status filters, page_size | Correct subsets and totals | PASS |
| TC-DOC-02 | REQ-AI-1 | P | OCR text endpoint | GET /documents/{id}/ocr-text | Extracted text returned | PASS |

## Business workflow — `tests/integration/test_business_workflow.py`

| ID | Req | Type | Title / objective | Expected | Status |
|---|---|---|---|---|---|
| TC-VAL-01 | REQ-VAL-1 | P | Correct invoice | No R1–R5 errors | PASS |
| TC-VAL-02 | REQ-VAL-1 | N | Wrong total | R1 ERROR on `total_amount` | PASS |
| TC-VAL-03 | REQ-VAL-1 | N | Wrong line total | R3 ERROR with line number | PASS |
| TC-VAL-04 | REQ-VAL-1 | N | Wrong subtotal | R2 ERROR | PASS |
| TC-VAL-05 | REQ-VAL-1 | N | Missing invoice number | R4 ERROR | PASS |
| TC-VAL-06 | REQ-VAL-1 | I | Negative quantity | Rejected (422) or R5 ERROR | PASS |
| TC-VAL-07 | REQ-VAL-1 | R | Correction re-runs validation | Errors cleared after fix; no stale duplicate flags | PASS |
| TC-VAL-08 | REQ-VAL-2 | P | Acknowledge error | User, note and time recorded | PASS |
| TC-DUP-01 | REQ-DUP-1 | P | Same file twice | Flag with `SAME_FILE_HASH` | PASS |
| TC-DUP-02 | REQ-DUP-1 | B | Same supplier + number, different formatting (`INV-2026-105` vs `inv 2026 105`) | Flag with `SUPPLIER_AND_NUMBER` | PASS |
| TC-DUP-03 | REQ-DUP-1 | N | Same number, different supplier | No flag | PASS |
| TC-DUP-04 | REQ-ISO-1 | A | Other company's identical invoice | Never compared | PASS |
| TC-DUP-05 | REQ-DUP-2 | P | Confirm duplicate | Status DUPLICATE; edits → 409 | PASS |
| TC-DUP-06 | REQ-DUP-2 | R | Reprocess | Flags not duplicated | PASS |
| TC-MATCH-01 | REQ-MATCH-1 | P | PO 100 × 50 vs invoice 100 × 55 EGP | HAS_DIFFERENCES; unit price diff 5.00; total diff 500.00; stored | PASS |
| TC-MATCH-02 | REQ-MATCH-1 | P | Identical values | MATCHED | PASS |
| TC-MATCH-03 | REQ-MATCH-1 | N | Missing product and different currency | Both differences reported | PASS |
| TC-MATCH-04 | REQ-ISO-1 | A | PO of another company | 404 | PASS |
| TC-APP-01 | REQ-REV-1 | P | Review then approve | Reviewer and approver identities and times recorded | PASS |
| TC-APP-02 | REQ-REV-1 | N | Edit approved document | 409, read-only | PASS |
| TC-APP-03 | REQ-REV-1 | N | Approve before review | 409 "Review the document before approval." | PASS |
| TC-APP-04 | REQ-REV-1 | N | Missing required field | Approval blocked | PASS |
| TC-APP-05 | REQ-REV-1, REQ-VAL-2 | N/P | Unacknowledged error | Blocked until acknowledged, then allowed | PASS |
| TC-APP-06 | REQ-REV-1 | N | Unresolved duplicate | Approval blocked | PASS |
| TC-APP-07 | REQ-AI-2 | R | Failed extraction completed manually | Manual data saved, reviewed and approved; FAILED outcome preserved | PASS |
| TC-APP-08 | REQ-REV-2 | E | Stale revision | 409 CONFLICT | PASS |
| TC-EXP-01 | REQ-EXP-1 | P | CSV | Only approved documents, one row per line item, Subtotal/Tax/Discount columns | PASS |
| TC-EXP-02 | REQ-EXP-1 | P | XLSX | Documents and line-items sheets | PASS |
| TC-EXP-03 | REQ-EXP-1 | N | Formula injection (`=HYPERLINK…` supplier) | Cell escaped | PASS |
| TC-EXP-04 | REQ-EXP-1, REQ-ISO-1 | P/A | Supplier filter, other company | Filter applied; foreign data absent | PASS |
| TC-EXP-05 | REQ-EXP-1 | I | Invalid format | 422 | PASS |
| TC-DASH-01 | REQ-DASH-1 | B | New company | All six counters 0 | PASS |
| TC-DASH-02 | REQ-DASH-1 | P | Counters follow documents | uploaded/processed/awaiting/approved/duplicates/warnings exact, no double counting (R6 warning from low-quality JPG) | PASS |

## Security — `tests/security/test_api_security.py`

| ID | Req | Type | Title / objective | Expected | Status |
|---|---|---|---|---|---|
| TC-SEC-01 | NFR-SEC-1 | A | Missing/malformed token | 401 | PASS |
| TC-SEC-02 | NFR-SEC-1 | A | Expired token | 401 | PASS |
| TC-SEC-03 | NFR-SEC-1 / F-13 | B | Access-token lifetime | exp − iat = 15 min, `sid` claim present (the 8 h bound is the absolute session lifetime, enforced server-side) | PASS (revised 2026-12-12) |
| TC-SEC-04 | NFR-SEC-1 | A | Tampered role, foreign key signature, `alg: none` | 401 | PASS |
| TC-SEC-05 | REQ-AUTH-3 | A | Employee approves | 403 | PASS |
| TC-ISO-01 | REQ-ISO-1 | A | Read another company's document, file, preview, checks, matches | 404 | PASS |
| TC-ISO-02 | REQ-ISO-1 | A | Write to another company's document/issue/flag | 404, data unchanged | PASS |
| TC-ISO-03 | REQ-ISO-1 | A | Users, dashboard, export | Company-scoped | PASS |
| TC-SEC-06 (×5) | REQ-UP-2 | I | EXE renamed to PDF, EXE, corrupt PDF, corrupt PNG, text file | 415/422; no document row | PASS |
| TC-SEC-07 | REQ-UP-2 | B | > 10 MB | 413 | PASS |
| TC-SEC-08 | REQ-UP-2 | B | 11-page PDF rejected, 10-page accepted | 422 / 201 | PASS |
| TC-SEC-09 | REQ-UP-2 | I/A | Invalid type, missing file, no auth | 422 / 422 / 401 | PASS |
| TC-SEC-10 | NFR-SEC-2 | I | SQL-injection strings in search/filters | Treated as text; no error, no extra data | PASS |
| TC-SEC-11 | NFR-SEC-2 | I | Invalid UUID, unexpected JSON fields | 422 | PASS |
| TC-SEC-12 | NFR-SEC-2 | B/I | Over-long strings, invalid numbers | 422 | PASS |
| TC-SEC-13 | NFR-SEC-2 | E | Error bodies | `{"error":{code,message}}`, no stack trace/SQL/paths | PASS |
| TC-SEC-14 | F-13 | B | Per-IP authentication limit | 20 attempts per address per minute, the 21st gets 429 with `Retry-After: 60`; another address is unaffected | PASS (added 2026-12-12) |
| TC-SEC-15 | F-13 | A | Privileged login requires TOTP | OWNER login returns an MFA challenge and no token; a wrong code gets 401 | PASS (added 2026-12-12) |

## End-to-end (browser) — `tests/e2e/`

Preconditions: backend + frontend running in live mode (see `tests/README.md`).

| ID | Req | Steps (summary) | Expected | Status | Evidence |
|---|---|---|---|---|---|
| TC-E2E-01 | REQ-AUTH-1/2, REQ-UP-1, REQ-VAL-1, REQ-REV-1, REQ-EXP-1 | Register (UI) → login → upload invoice → review → enter wrong total → save → correct → save → mark reviewed → approve (confirm dialog) → export CSV | R1 shown then cleared; "Document approved successfully."; fields disabled; CSV contains invoice number and line-item header | PASS | `test_invoice_workflow.spec.ts` |
| TC-E2E-02 | REQ-DUP-1/2 | Upload same invoice twice → open second → note → confirm duplicate | "Potential duplicate", link to first document; after confirm the card actions disappear and fields are disabled | PASS | `test_duplicate_workflow.spec.ts` |
| TC-E2E-03 | REQ-MATCH-1 | PO 100 × 50 and invoice 100 × 55 EGP (API setup) → select PO → compare | Unit-price row 55.00 / 50.00 / 5.00 highlighted; total difference 500.00; "Has differences"; stored as HAS_DIFFERENCES | PASS | `test_po_matching.spec.ts` |
| TC-E2E-04 | REQ-AI-2, REQ-REV-1 | Upload `blank_unreadable.pdf` → "Extraction failed" → manual entry of all fields and one line → save → review → approve | Approved; "Extraction failed" outcome still visible | PASS | `test_failed_extraction.spec.ts` |
| TC-E2E-05 | REQ-ISO-1 | Company A uploads; Company B logs in → document list, direct URL, API file download | Not listed; error alert; API 404 for document and file | PASS | `test_company_isolation.spec.ts` |

## Infrastructure and recovery (DevOps tooling, executed by QA)

| ID | Objective | Expected | Status |
|---|---|---|---|
| TC-OPS-01 | `smoke-test.sh` on healthy local stack | 11 checks pass, exit 0 | PASS |
| TC-OPS-02 | `smoke-test.sh` with backend unreachable | Failures reported, exit 1 | PASS |
| TC-OPS-03 | `backup.sh` + `restore.sh` into isolated database | Counts and file bytes identical | PASS |
| TC-OPS-04 | `restore.sh` guards (non-empty target, non-`_test` name) | Refused, exit 1 | PASS |
| TC-OPS-05 | Docker Compose build/start, `devops/tests` | Services healthy | **NOT RUN** (Docker unavailable) |
| TC-OPS-06 | Public HTTPS deployment smoke | Smoke passes on production URL | **BLOCKED** (no deployment) |
