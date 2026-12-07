# DocFlow AI — Requirements Verification Checklist

QA-01 §A. Testability review of the agreed DocFlow AI functional areas.

## Source documents reviewed

| Document | Location | Available |
|---|---|---|
| Approved project proposal / SRS (FR-01 … FR-30) | — | **No — not in the repository** |
| Database schema contract | `docs/database/data-dictionary.md`, `database/migrations/` | yes |
| AI extraction contract | `docs/ai/extraction-contract.md`, `docs/ai/fields.md` | yes |
| Backend API contract | `docs/api.md` (updated 2026-12-04 with document endpoints) | yes |
| Frontend workflows | `docs/frontend/pages.md`, `docs/user-manual.md` | yes |
| Team assignments | DB-01, AI-01, BE-01, FE-01, OPS-01, QA-01 task documents | yes (provided for review) |

**Important:** the SRS with the definitions of FR-01 … FR-30 was not available.
Following QA-01 ("do not invent requirement descriptions based solely on their
IDs"), requirements below are identified by functional area (`REQ-…`) taken
from the assignment documents. Mapping `REQ-…` to `FR-…` is **BLOCKED** until
the SRS is supplied (clarification item CL-01).

## Functional requirements (testable behaviours)

| Req ID | Area | Testable behaviour / acceptance criteria | Test cases |
|---|---|---|---|
| REQ-AUTH-1 | Registration | A company and its ADMIN are created in one step; e-mail unique case-insensitively; invalid input → 422 | TC-AUTH-01..03, TC-E2E-01 |
| REQ-AUTH-2 | Login | Valid login returns an 8-hour JWT; wrong password and unknown e-mail give the same 401; inactive users cannot log in | TC-AUTH-04, 05, 08, TC-SEC-01..04 |
| REQ-AUTH-3 | Roles | ADMIN creates/lists employees; employees cannot use admin routes or approve | TC-AUTH-06, 07, TC-SEC-05 |
| REQ-ISO-1 | Company isolation | No read, write, list, dashboard or export access across companies (404 for foreign IDs) | TC-ISO-01..03, TC-DUP-04, TC-MATCH-04, TC-EXP-04, TC-E2E-05 |
| REQ-UP-1 | Upload | PDF/JPG/PNG ≤ 10 MB and ≤ 10 pages accepted for INVOICE or PO; file stored unchanged with SHA-256 | TC-UP-01..04 |
| REQ-UP-2 | Upload rejection | Unsupported, spoofed, corrupt, oversized, too-long or missing files rejected without creating a record | TC-SEC-06..09 |
| REQ-AI-1 | Extraction | Digital PDFs via text layer, images/scans via OCR; fields, items and per-field confidence stored | TC-UP-01, 03, TC-DOC-02, AI unit suite |
| REQ-AI-2 | Failure handling | Unreadable document ends as `FAILED` outcome, remains reviewable, manual entry possible | TC-PROC-02, TC-APP-07, TC-E2E-04 |
| REQ-PROC-1 | Status | Status polling and reprocessing work | TC-PROC-01 |
| REQ-VAL-1 | Validation | R1 total, R2 subtotal, R3 line, R4 required, R5 invalid values, R6 low confidence | TC-VAL-01..07, TC-DASH-02 |
| REQ-VAL-2 | Acknowledgement | Errors can be acknowledged with a note; user and time recorded | TC-VAL-08, TC-APP-05 |
| REQ-DUP-1 | Duplicates | Same file or same supplier + normalized number flagged; different supplier not flagged | TC-DUP-01..03, TC-E2E-02 |
| REQ-DUP-2 | Duplicate decision | Confirm → DUPLICATE, read-only; flags not repeated on reprocess | TC-DUP-05, 06, TC-E2E-02 |
| REQ-MATCH-1 | PO matching | Supplier, currency, totals, items, quantity, unit price compared; differences shown and stored | TC-MATCH-01..03, TC-E2E-03 |
| REQ-REV-1 | Review/approval | Review before approval; approval blocked by missing fields, unacknowledged errors, unresolved duplicates; approver recorded; approved is read-only | TC-APP-01..06 |
| REQ-REV-2 | Concurrency | Stale revision → 409 | TC-APP-08 |
| REQ-DOC-1 | History/search | Search by file/number/supplier, filters, pagination | TC-DOC-01 |
| REQ-EXP-1 | Export | CSV and XLSX of approved documents only, with line items; filters; formula injection neutralised | TC-EXP-01..05, TC-E2E-01 |
| REQ-DASH-1 | Dashboard | Six counters, company-scoped, no double counting | TC-DASH-01, 02, TC-ISO-03 |

## Non-functional requirements

| Req ID | Requirement | Verification |
|---|---|---|
| NFR-SEC-1 | Passwords hashed (Argon2), JWT validated (signature, alg, iss, aud, exp) | TC-SEC-01..04, backend security tests |
| NFR-SEC-2 | Input validation and safe errors (no SQL injection, no internal leaks) | TC-SEC-10..13 |
| NFR-PRIV-1 | No document sent to external AI by default; tests make no external calls | AI suite "outbound network attempts blocked: 0", `DOCFLOW_ENABLE_LLM=0` |
| NFR-OPS-1 | Health/readiness, smoke test, backup/restore | `devops/scripts/smoke-test.sh`, `docs/devops/backup-recovery.md` |
| NFR-USE-1 | Usable by new users for the main workflow | UAT — **NOT RUN** (`uat-results.md`) |
| NFR-PERF-1 | Response/processing times | **Not specified** in the available documents (CL-03) |

## Ambiguities and clarification items

| ID | Item | Impact | Status |
|---|---|---|---|
| CL-01 | SRS with FR-01 … FR-30 definitions not available | Traceability cannot use FR IDs | Open — needs team/instructor |
| CL-02 | "Validation warnings" dashboard counter counts only `WARNING` (R6) issues, not `ERROR` issues | A document with R1 errors is not counted as "with warnings" | Documented DB decision; confirm with product owner |
| CL-03 | No performance targets (processing time, page load) defined | Performance not tested | Open |
| CL-04 | Duplicate basis names differ between API (`SUPPLIER_AND_NUMBER`, `SAME_FILE_HASH`) and database (`SAME_SUPPLIER_AND_NUMBER`, `SAME_FILE`) | Integration consumers must use the API names | Documented; no defect |
| CL-05 | Purchase orders are not checked for duplicates | Duplicate POs are not flagged | Confirm scope |

GitHub Issues for these items have **not** been created (no GitHub write
access was used in this review); the team should open them.
