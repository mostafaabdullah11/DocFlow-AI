# DocFlow AI: Requirements, Modeling and Validation

Date: 20 December 2026

**Summary.** 30 functional requirements: 28 passed, 2 partially verified. 17 non-functional requirements: 9 passed, 7 partially verified, 1 not tested. All 30 functional requirements are implemented. "Implemented" means the feature exists in the code. "Passed" means a test or a browser step confirmed it.

## A. Project overview

**What it is.** DocFlow AI is a web application that reads invoices and purchase orders, checks the data, and guides each document through review and approval.

**Problem.** Companies often type invoice data by hand. This takes time and causes wrong totals, invoices that are paid twice, and prices that do not match the order.

**Users.** Employees who upload and review documents, managers who approve them, administrators who manage the company, and the company owner.

**Why it is useful.** It reduces typing, finds common mistakes automatically, and keeps a record of who decided what. A person always makes the final decision.

**Main objectives**

- Read invoices and purchase orders from PDF files, scans and photos.
- Detect wrong calculations, missing data and duplicate invoices.
- Compare invoices with purchase orders.
- Support human review, correction and approval.
- Export approved data as CSV and Excel.
- Keep the data of each company separate and secure.

**Architecture.** The React frontend calls a FastAPI backend. The backend stores users, files, jobs and extracted data in PostgreSQL. A separate worker takes jobs from the database, runs the AI/OCR pipeline and saves the result.

**Technologies.** React 19, TypeScript, Vite; Python, FastAPI, SQLAlchemy; PostgreSQL with 48 SQL migrations; PyMuPDF, Tesseract, OpenCV; pytest, Vitest, Playwright; Docker Compose and GitHub Actions. A hosted AI model (Gemini) is optional and off by default.

**Source of the requirement numbers.** FR-01 to FR-30 and NFR-01 to NFR-15 come from the team's project plan of 24 October 2026. NFR-16 and NFR-17 were added in this document to cover compatibility and scalability. The plan text was not stored in the repository, which is why older test documents use their own numbers (REQ and F).

## Evidence codes

| Code | Meaning |
|---|---|
| DB, BE, QA-INT, QA-SEC, AI, FE | Automated test suites, run again on 20 December 2026 |
| B-01 to B-23 | Steps of the browser run on 20 December 2026 (Chromium, 1366 × 768) |
| PERF | Local time measurements on 20 December 2026 |
| AI-EVAL | Team evaluation of extraction quality, 11 to 15 December 2026 (synthetic documents) |
| QA-02 | Team test report of 15 December 2026 (docs/testing/) |
| OPS-02 | Team local acceptance report of 14 December 2026 (docs/ugrf/) |
| TC-… | Test cases defined in docs/testing/test-cases.md |

## B. Functional requirements

### FR-01 Company registration

| Item | Content |
|---|---|
| Description | A visitor registers a company together with its first administrator. |
| User role or actor | Visitor |
| Module | Auth API, register page |
| Expected behaviour | The company and its first account (role OWNER) are created together. A used e-mail is refused. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-AUTH-01 to 03 (QA-INT, B-01) |
| Actual result | Company and owner created through the page. Duplicate e-mail returns 409, invalid input 422. |
| Verification | **Passed** |

### FR-02 Login and logout

| Item | Content |
|---|---|
| Description | A user logs in and out with secure, expiring tokens. |
| User role or actor | All roles |
| Module | Auth, session and two-factor services |
| Expected behaviour | Correct credentials open a session. Wrong ones get one common message. Tokens expire. |
| Implementation status | Implemented, extended with two-factor login |
| Validation method | Automated + browser |
| Test case and evidence | TC-AUTH-04, 05; TC-SEC-01 to 03, 14, 15 (QA-INT, QA-SEC, B-02, B-03) |
| Actual result | Login with a two-factor code reached the dashboard. A wrong password was refused. The access token lasts 15 minutes. |
| Verification | **Passed** |

### FR-03 Employee management

| Item | Content |
|---|---|
| Description | An administrator adds, lists and deactivates employees. |
| User role or actor | Admin, Owner |
| Module | Users API, team page |
| Expected behaviour | Employees belong to one company. An inactive account cannot log in. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-AUTH-06 to 08 (QA-INT, BE, B-05) |
| Actual result | A created employee logged in. An inactive account gets 401. An employee cannot manage users (403). |
| Verification | **Passed** |

### FR-04 Company isolation

| Item | Content |
|---|---|
| Description | Each company sees only its own data. |
| User role or actor | All roles |
| Module | Tenant filter, row-level security, composite foreign keys |
| Expected behaviour | Data of another company looks as if it does not exist (404). |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-ISO-01 to 03 (QA-SEC, DB, B-22) |
| Actual result | A second company received 404 for the document. All isolation tests passed. |
| Verification | **Passed** |

### FR-05 Document upload

| Item | Content |
|---|---|
| Description | A user uploads a PDF, JPG or PNG and selects invoice or purchase order. |
| User role or actor | Employee |
| Module | Document API, upload page |
| Expected behaviour | The original file is stored and a processing job is created. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-UP-01 to 04 (QA-INT, B-06) |
| Actual result | An invoice PDF uploaded through the page was stored and processed. PNG and purchase order uploads pass in the tests. |
| Verification | **Passed** |

### FR-06 Invalid file rejection

| Item | Content |
|---|---|
| Description | Unsupported, oversized or damaged files are rejected with a clear message. |
| User role or actor | Employee |
| Module | File service |
| Expected behaviour | Type, signature, size (10 MB) and pages (10) are checked. Nothing is stored on failure. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-SEC-06 to 09 (QA-SEC) |
| Actual result | Renamed, damaged, oversized and 11-page files were refused with 413, 415 or 422, and no row was created. |
| Verification | **Passed** |

### FR-07 Processing status

| Item | Content |
|---|---|
| Description | The system shows the processing status of a document. |
| User role or actor | Employee |
| Module | Status endpoint, worker, review page |
| Expected behaviour | The state moves from PROCESSING to PENDING_REVIEW and the page follows it. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-PROC-01 (QA-INT, B-07) |
| Actual result | The status changed to PENDING_REVIEW after the worker finished. |
| Verification | **Passed** |

### FR-08 OCR of scanned documents

| Item | Content |
|---|---|
| Description | Text is read from scans and photos. |
| User role or actor | System |
| Module | Tesseract OCR engine, image preprocessing |
| Expected behaviour | A scan produces usable text. A PDF with a text layer is read directly. |
| Implementation status | Implemented |
| Validation method | Automated + evaluation |
| Test case and evidence | TC-UP-03; AI suite (AI, AI-EVAL) |
| Actual result | English images are read correctly in the tests. Arabic scans are weak: 34.6 % header accuracy without the Arabic language model. |
| Verification | **Partially Verified** |

### FR-09 Invoice header extraction

| Item | Content |
|---|---|
| Description | Supplier, number, date, currency, subtotal, tax, discount and total are extracted. |
| User role or actor | System |
| Module | Rule extractor, ranker |
| Expected behaviour | Each value is stored with its confidence and its position in the document. |
| Implementation status | Implemented |
| Validation method | Automated + evaluation + browser |
| Test case and evidence | TC-UP-01; AI suite (AI, AI-EVAL, B-08) |
| Actual result | English held-out documents: 97.0 % of header fields correct (synthetic data). The browser run showed number and total correctly. |
| Verification | **Passed** |

### FR-10 Invoice line items

| Item | Content |
|---|---|
| Description | Description, quantity, unit price and line total are extracted for each line. |
| User role or actor | System |
| Module | Line-item extractor |
| Expected behaviour | One row per line of the invoice table. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-UP-01; AI line-item tests (AI, QA-INT) |
| Actual result | Line items were extracted for the test invoices and can be edited on the review page. |
| Verification | **Passed** |

### FR-11 Purchase order extraction

| Item | Content |
|---|---|
| Description | The same kind of data is extracted from purchase orders. |
| User role or actor | System |
| Module | Purchase order extractor |
| Expected behaviour | Order number, supplier, date, total and lines are stored. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-UP-04 (QA-INT, AI, B-20) |
| Actual result | A sample purchase order was extracted and reached PENDING_REVIEW. |
| Verification | **Passed** |

### FR-12 Varied layouts

| Item | Content |
|---|---|
| Description | Extraction works on different layouts without a template per supplier. |
| User role or actor | System |
| Module | Extraction pipeline |
| Expected behaviour | Documents with new layouts still give usable data. |
| Implementation status | Implemented |
| Validation method | Evaluation on held-out documents |
| Test case and evidence | AI evaluation RQ1 (AI-EVAL) |
| Actual result | English held-out set 97.0 %. Arabic held-out set 60.9 % without the Arabic model and 79.7 % with it, below the team's 85 % gate. |
| Verification | **Partially Verified** |

### FR-13 Confidence scores

| Item | Content |
|---|---|
| Description | Every field has a confidence score and unreliable fields are flagged. |
| User role or actor | System, Employee |
| Module | Calibration, validation rule R6 |
| Expected behaviour | A field below 0.80 gets a warning. |
| Implementation status | Implemented |
| Validation method | Automated + evaluation |
| Test case and evidence | AI confidence tests; TC-DASH-02 (AI, AI-EVAL) |
| Actual result | Scores are shown next to each field. Calibration error (ECE) measured as 0.035 on synthetic data. |
| Verification | **Passed** |

### FR-14 Document total check

| Item | Content |
|---|---|
| Description | Subtotal + tax − discount must equal the total. |
| User role or actor | System |
| Module | Validation service, rule R1 |
| Expected behaviour | A difference creates an ERROR on the total field. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-VAL-01, 02, 07 (QA-INT, B-09, B-10) |
| Actual result | A wrong total created issue R1. Correcting it removed the issue. |
| Verification | **Passed** |

### FR-15 Line item check

| Item | Content |
|---|---|
| Description | Quantity × unit price equals the line total, and the lines add up to the subtotal. |
| User role or actor | System |
| Module | Validation service, rules R2 and R3 |
| Expected behaviour | The wrong line or the subtotal is marked. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-VAL-03, 04 (QA-INT) |
| Actual result | Both errors were detected with the line number. |
| Verification | **Passed** |

### FR-16 Required fields

| Item | Content |
|---|---|
| Description | Missing required fields are detected. |
| User role or actor | System |
| Module | Validation service, rule R4 |
| Expected behaviour | An ERROR is created and review is blocked. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-VAL-05; TC-APP-04 (QA-INT) |
| Actual result | A missing invoice number created R4 and blocked approval. |
| Verification | **Passed** |

### FR-17 Invalid values

| Item | Content |
|---|---|
| Description | Invalid numbers and dates are detected. |
| User role or actor | System |
| Module | Validation service, rule R5 |
| Expected behaviour | The value is refused or marked as an ERROR. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-VAL-06; TC-SEC-12 (QA-INT, QA-SEC) |
| Actual result | A negative quantity and invalid numbers were refused or marked. |
| Verification | **Passed** |

### FR-18 Warnings near fields

| Item | Content |
|---|---|
| Description | Warnings appear next to the affected fields. |
| User role or actor | Employee |
| Module | Document review page |
| Expected behaviour | The field is highlighted and shows the message. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | DocumentReviewPage tests (FE, B-09) |
| Actual result | The review page shows the issue at the field and in the issue list. |
| Verification | **Passed** |

### FR-19 Duplicate detection

| Item | Content |
|---|---|
| Description | An invoice with the same supplier and number is flagged. |
| User role or actor | System |
| Module | Duplicate service |
| Expected behaviour | Also detects the same file. Ignores spacing and letter case in numbers. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-DUP-01 to 04 (QA-INT, B-19) |
| Actual result | A second upload of the same invoice showed a duplicate warning. Other companies are never compared. |
| Verification | **Passed** |

### FR-20 Duplicate decision

| Item | Content |
|---|---|
| Description | A user confirms or dismisses a duplicate warning. |
| User role or actor | Manager |
| Module | Duplicate service, review page |
| Expected behaviour | Confirmed: state DUPLICATE. Dismissed: the document continues. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-DUP-05, 06 (QA-INT) |
| Actual result | Confirmation set the state DUPLICATE and made the document read-only. |
| Verification | **Passed** |

### FR-21 Invoice and PO matching

| Item | Content |
|---|---|
| Description | An invoice is compared with a purchase order. |
| User role or actor | Employee |
| Module | Matching service |
| Expected behaviour | Supplier, currency, total and each line are compared. Differences are shown. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-MATCH-01 to 04 (QA-INT, B-21) |
| Actual result | 100 × 55 against 100 × 50 showed a price difference of 5.00 and a total difference of 500.00. |
| Verification | **Passed** |

### FR-22 Review screen

| Item | Content |
|---|---|
| Description | The original document and the extracted data are shown side by side. |
| User role or actor | Employee |
| Module | Document review page |
| Expected behaviour | File preview on the left, editable fields on the right. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | DocumentReviewPage tests (FE, B-08) |
| Actual result | Preview, highlighted evidence and editable fields were shown at 1366 × 768. |
| Verification | **Passed** |

### FR-23 Review and approval

| Item | Content |
|---|---|
| Description | A user saves corrections, marks the document reviewed, and an approver approves it. |
| User role or actor | Employee, Manager |
| Module | Workflow API, approval policy |
| Expected behaviour | Only valid, reviewed documents are approved, by an allowed person. |
| Implementation status | Implemented, extended with rejection, reopening and two-step approval |
| Validation method | Automated + browser |
| Test case and evidence | TC-APP-01 to 06, 08 (QA-INT, BE, B-10 to B-17) |
| Actual result | Correct, review, reject, reopen and approve all worked. Employee approval returned 403 and editing after approval 409. |
| Verification | **Passed** |

### FR-24 Manual entry

| Item | Content |
|---|---|
| Description | When extraction fails, the document stays available for manual entry. |
| User role or actor | Employee |
| Module | Worker, review page |
| Expected behaviour | The file is kept and the state becomes PENDING_REVIEW with outcome FAILED. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-PROC-02; TC-APP-07 (QA-INT) |
| Actual result | A blank document failed safely, was completed by hand and approved. |
| Verification | **Passed** |

### FR-25 Document history

| Item | Content |
|---|---|
| Description | Users list previous documents and open the file and its data. |
| User role or actor | Employee |
| Module | Document list, file endpoint |
| Expected behaviour | The original file is returned unchanged. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-UP-02; TC-DOC-01, 02 (QA-INT, B-21) |
| Actual result | The list and the review page opened. The returned file was byte-identical. |
| Verification | **Passed** |

### FR-26 Search

| Item | Content |
|---|---|
| Description | Search by document number, supplier and date. |
| User role or actor | Employee |
| Module | Document list, search query |
| Expected behaviour | Only matching documents of the company are returned. |
| Implementation status | Implemented |
| Validation method | Automated + measurement |
| Test case and evidence | TC-DOC-01 (QA-INT, PERF) |
| Actual result | Correct subsets were returned, also with 995 documents. |
| Verification | **Passed** |

### FR-27 Status filter

| Item | Content |
|---|---|
| Description | Filter documents by status. |
| User role or actor | Employee |
| Module | Document list |
| Expected behaviour | Only documents in the selected state are shown. |
| Implementation status | Implemented |
| Validation method | Automated + measurement |
| Test case and evidence | TC-DOC-01 (QA-INT, PERF) |
| Actual result | Type and status filters returned the correct subsets. |
| Verification | **Passed** |

### FR-28 CSV export

| Item | Content |
|---|---|
| Description | Approved data is exported as CSV. |
| User role or actor | Manager |
| Module | Export service |
| Expected behaviour | Only APPROVED documents, one row per line item, formulas escaped. |
| Implementation status | Implemented |
| Validation method | Automated + browser |
| Test case and evidence | TC-EXP-01, 03 to 05 (QA-INT, B-18) |
| Actual result | The downloaded CSV contained the approved invoice and its three lines. |
| Verification | **Passed** |

### FR-29 XLSX export

| Item | Content |
|---|---|
| Description | Approved data is exported as an Excel workbook. |
| User role or actor | Manager |
| Module | Export service |
| Expected behaviour | One sheet for documents and one for line items. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-EXP-02 (QA-INT) |
| Actual result | Both sheets were present with correct data. |
| Verification | **Passed** |

### FR-30 Dashboard

| Item | Content |
|---|---|
| Description | Shows uploaded, processed, awaiting review, approved, possible duplicates and documents with warnings. |
| User role or actor | Employee |
| Module | Dashboard view, dashboard page |
| Expected behaviour | The six counters follow the documents of the company. |
| Implementation status | Implemented |
| Validation method | Automated |
| Test case and evidence | TC-DASH-01, 02 (QA-INT, DB) |
| Actual result | All six counters matched the test data, with no double counting. |
| Verification | **Passed** |

### Additional features outside the 30 requirements

The team added these features later. The status comes from the team's test documents.

| Feature | Team ID | Status |
|---|---|---|
| Two-factor login, sessions and account lockout | F-12, F-13 | Verified |
| Four roles and permission matrix | F-09 | Verified |
| Approval policy with limits and two-step approval | F-15 | Verified |
| Tamper-evident audit log | F-14 | Verified |
| Risk and anomaly analysis | F-05 | Verified on synthetic data |
| Purchase order suggestions | F-08 | Verified on synthetic data |
| Read-only financial assistant | F-04 | Partly verified |
| E-mail and electronic invoice connectors | F-31, F-35 | Simulated services only |

## C. Non-functional requirements

### NFR-01 Passwords and sessions (Security)

| Item | Content |
|---|---|
| Acceptance criteria | Argon2id hashes; access token of 15 minutes; rotating, revocable refresh token of at most 7 days. |
| Implemented in | Auth and session services |
| Verification method | Automated tests, code inspection |
| Test case and evidence | TC-SEC-01 to 04, 14, 15 (QA-SEC, BE) |
| Measured result | All tests passed. The session ends after 8 hours, which is stricter than the plan. |
| Status | **Passed** |

### NFR-02 Company isolation (Security)

| Item | Content |
|---|---|
| Acceptance criteria | Every cross-company request returns 404 and changes nothing. |
| Implemented in | Tenant filter, row-level security, composite keys |
| Verification method | Automated tests, browser run |
| Test case and evidence | TC-ISO-01 to 03 (QA-SEC, DB, B-22) |
| Measured result | All cross-company requests returned 404. |
| Status | **Passed** |

### NFR-03 Safe file handling (Security)

| Item | Content |
|---|---|
| Acceptance criteria | Content signature is checked; at most 10 MB and 10 pages; files are never public. |
| Implemented in | File service |
| Verification method | Automated tests |
| Test case and evidence | TC-SEC-06 to 09 (QA-SEC) |
| Measured result | All unsafe files were refused. File access needs a valid token. |
| Status | **Passed** |

### NFR-04 Exact and transactional data (Data integrity)

| Item | Content |
|---|---|
| Acceptance criteria | Money is stored as exact decimals; related changes succeed or fail together. |
| Implemented in | PostgreSQL schema, repositories |
| Verification method | Automated tests |
| Test case and evidence | Database suite; TC-APP-08 (DB, BE) |
| Measured result | 165 of 165 database tests passed. Old revisions are refused with 409. |
| Status | **Passed** |

### NFR-05 Response and processing time (Performance)

| Item | Content |
|---|---|
| Acceptance criteria | Upload of 10 MB below 2 s; list and search p95 below 1 s with 1,000 documents; one-page invoice ready below 60 s on staging. |
| Implemented in | API, worker, indexes |
| Verification method | Local measurement |
| Test case and evidence | PERF (PERF) |
| Measured result | Upload of 9.27 MB: 0.34 to 0.39 s. List p95 139 ms and search p95 213 ms with 995 documents. Invoice ready in 3.4 to 7.8 s. Measured on one local computer, not on staging. |
| Status | **Partially Verified** |

### NFR-06 Safe failure and retry (Reliability)

| Item | Content |
|---|---|
| Acceptance criteria | A failed job is retried up to 3 times; the file is never lost; the document always becomes reviewable. |
| Implemented in | Processing jobs, worker |
| Verification method | Automated tests |
| Test case and evidence | TC-PROC-01, 02; processing job tests (QA-INT, BE) |
| Measured result | One attempt and three retries, then PENDING_REVIEW with outcome FAILED. The original file is kept. |
| Status | **Passed** |

### NFR-07 Usable review screen (Usability)

| Item | Content |
|---|---|
| Acceptance criteria | The review page works at 1366 × 768 and shows warnings beside their fields. |
| Implemented in | Document review page |
| Verification method | Browser run, manual inspection |
| Test case and evidence | B-08 to B-11 (Browser run) |
| Measured result | The whole review was completed at 1366 × 768. No test with real users has taken place. |
| Status | **Partially Verified** |

### NFR-08 Clean and tested code (Maintainability)

| Item | Content |
|---|---|
| Acceptance criteria | No lint errors; at least 70 % line coverage of backend services. |
| Implemented in | Source code, CI |
| Verification method | Static checks, coverage |
| Test case and evidence | Lint, type check, coverage (FE, BE, QA-02) |
| Measured result | Backend and frontend lint: 0 errors. Type check: 0 errors. Backend coverage 73 % (measured 15 December). |
| Status | **Passed** |

### NFR-09 Reproducible system (Maintainability)

| Item | Content |
|---|---|
| Acceptance criteria | The system starts from empty with Docker Compose, migrations and seed data. |
| Implemented in | Compose files, 48 migrations, seeds |
| Verification method | Automated tests, earlier acceptance run |
| Test case and evidence | Migration and seed tests (DB, OPS-02) |
| Measured result | All migrations and seeds ran from empty. The Compose stack passed on 14 December on another computer; it was not repeated here because Docker is not installed. |
| Status | **Partially Verified** |

### NFR-10 No secrets in the repository (Security)

| Item | Content |
|---|---|
| Acceptance criteria | Secret scanning runs in CI and finds no real secret. |
| Implemented in | CI workflows, .gitignore |
| Verification method | Secret scan |
| Test case and evidence | Gitleaks scan (QA-02) |
| Measured result | 0 real secrets found on 15 December. |
| Status | **Passed** |

### NFR-11 Traceable decisions (Data integrity)

| Item | Content |
|---|---|
| Acceptance criteria | Approver, approval time, corrections and key actions are recorded. |
| Implemented in | Audit log, approval steps, correction history |
| Verification method | Automated tests, browser run |
| Test case and evidence | TC-APP-01; audit tests (QA-INT, BE, B-13, B-16) |
| Measured result | Every decision stores person, role and time. Tests detect a changed audit row. |
| Status | **Passed** |

### NFR-12 Live HTTPS deployment (Availability)

| Item | Content |
|---|---|
| Acceptance criteria | A public HTTPS address with a health endpoint is online during the evaluations. |
| Implemented in | Deployment files, health endpoints |
| Verification method | None possible |
| Test case and evidence | TC-OPS-06 (None) |
| Measured result | There is no public deployment. Health and readiness return 200 on the local computer only. |
| Status | **Not Tested** |

### NFR-13 Protected AI keys (Security)

| Item | Content |
|---|---|
| Acceptance criteria | Keys of a hosted AI service stay on the server; only document content is sent. |
| Implemented in | Optional Gemini adapter |
| Verification method | Automated tests, code inspection |
| Test case and evidence | AI privacy and offline tests (AI) |
| Measured result | The hosted service is off by default. The tests blocked and counted network access: 0 attempts. |
| Status | **Passed** |

### NFR-14 Basic accessibility (Usability)

| Item | Content |
|---|---|
| Acceptance criteria | Inputs have labels and the review form works with the keyboard. |
| Implemented in | Frontend components |
| Verification method | Browser run (labels only) |
| Test case and evidence | B-01 to B-21 (Browser run) |
| Measured result | Most form controls were found by their label. Keyboard use and an accessibility scan were not tested. |
| Status | **Partially Verified** |

### NFR-15 Requirement references (Maintainability)

| Item | Content |
|---|---|
| Acceptance criteria | Every issue, pull request and test case names a requirement ID. |
| Implemented in | Test documents, this report |
| Verification method | Manual inspection |
| Test case and evidence | Traceability matrix (This report) |
| Measured result | Every requirement is linked to tests in this report. Issues and pull requests were not inspected. |
| Status | **Partially Verified** |

### NFR-16 Supported platforms (Compatibility)

| Item | Content |
|---|---|
| Acceptance criteria | The system works with PostgreSQL 16 and with current Chromium, Firefox and Safari browsers. |
| Implemented in | Database scripts, frontend |
| Verification method | Automated tests, browser run |
| Test case and evidence | DB suite; browser run (DB, browser run) |
| Measured result | Everything passed on PostgreSQL 18 and Chromium. The current schema has not been tested again on version 16, and other browsers were not tested. |
| Status | **Partially Verified** |
| Origin | Added in this document |

### NFR-17 Growing data and users (Scalability)

| Item | Content |
|---|---|
| Acceptance criteria | List and search stay below 1 s as data grows and several users work at once. |
| Implemented in | Indexes, pagination, separate worker |
| Verification method | Local measurement |
| Test case and evidence | PERF; query measurements (PERF, QA-02) |
| Measured result | Database queries took at most 4.14 ms with 10,521 documents (15 December). Load by several users at once was not tested. |
| Status | **Partially Verified** |
| Origin | Added in this document |

## D. Requirements traceability matrix

### Functional requirements

| Requirement | Implementation module | Implemented | Test case | Test result | Evidence |
|---|---|---|---|---|---|
| FR-01 Company registration | Auth API, register page | Yes | TC-AUTH-01 to 03 | Passed | QA-INT, B-01 |
| FR-02 Login and logout | Auth, session and two-factor services | Yes | TC-AUTH-04, 05; TC-SEC-01 to 03, 14, 15 | Passed | QA-INT, QA-SEC, B-02, B-03 |
| FR-03 Employee management | Users API, team page | Yes | TC-AUTH-06 to 08 | Passed | QA-INT, BE, B-05 |
| FR-04 Company isolation | Tenant filter, row-level security, composite foreign keys | Yes | TC-ISO-01 to 03 | Passed | QA-SEC, DB, B-22 |
| FR-05 Document upload | Document API, upload page | Yes | TC-UP-01 to 04 | Passed | QA-INT, B-06 |
| FR-06 Invalid file rejection | File service | Yes | TC-SEC-06 to 09 | Passed | QA-SEC |
| FR-07 Processing status | Status endpoint, worker, review page | Yes | TC-PROC-01 | Passed | QA-INT, B-07 |
| FR-08 OCR of scanned documents | Tesseract OCR engine, image preprocessing | Yes | TC-UP-03; AI suite | Partially Verified | AI, AI-EVAL |
| FR-09 Invoice header extraction | Rule extractor, ranker | Yes | TC-UP-01; AI suite | Passed | AI, AI-EVAL, B-08 |
| FR-10 Invoice line items | Line-item extractor | Yes | TC-UP-01; AI line-item tests | Passed | AI, QA-INT |
| FR-11 Purchase order extraction | Purchase order extractor | Yes | TC-UP-04 | Passed | QA-INT, AI, B-20 |
| FR-12 Varied layouts | Extraction pipeline | Yes | AI evaluation RQ1 | Partially Verified | AI-EVAL |
| FR-13 Confidence scores | Calibration, validation rule R6 | Yes | AI confidence tests; TC-DASH-02 | Passed | AI, AI-EVAL |
| FR-14 Document total check | Validation service, rule R1 | Yes | TC-VAL-01, 02, 07 | Passed | QA-INT, B-09, B-10 |
| FR-15 Line item check | Validation service, rules R2 and R3 | Yes | TC-VAL-03, 04 | Passed | QA-INT |
| FR-16 Required fields | Validation service, rule R4 | Yes | TC-VAL-05; TC-APP-04 | Passed | QA-INT |
| FR-17 Invalid values | Validation service, rule R5 | Yes | TC-VAL-06; TC-SEC-12 | Passed | QA-INT, QA-SEC |
| FR-18 Warnings near fields | Document review page | Yes | DocumentReviewPage tests | Passed | FE, B-09 |
| FR-19 Duplicate detection | Duplicate service | Yes | TC-DUP-01 to 04 | Passed | QA-INT, B-19 |
| FR-20 Duplicate decision | Duplicate service, review page | Yes | TC-DUP-05, 06 | Passed | QA-INT |
| FR-21 Invoice and PO matching | Matching service | Yes | TC-MATCH-01 to 04 | Passed | QA-INT, B-21 |
| FR-22 Review screen | Document review page | Yes | DocumentReviewPage tests | Passed | FE, B-08 |
| FR-23 Review and approval | Workflow API, approval policy | Yes | TC-APP-01 to 06, 08 | Passed | QA-INT, BE, B-10 to B-17 |
| FR-24 Manual entry | Worker, review page | Yes | TC-PROC-02; TC-APP-07 | Passed | QA-INT |
| FR-25 Document history | Document list, file endpoint | Yes | TC-UP-02; TC-DOC-01, 02 | Passed | QA-INT, B-21 |
| FR-26 Search | Document list, search query | Yes | TC-DOC-01 | Passed | QA-INT, PERF |
| FR-27 Status filter | Document list | Yes | TC-DOC-01 | Passed | QA-INT, PERF |
| FR-28 CSV export | Export service | Yes | TC-EXP-01, 03 to 05 | Passed | QA-INT, B-18 |
| FR-29 XLSX export | Export service | Yes | TC-EXP-02 | Passed | QA-INT |
| FR-30 Dashboard | Dashboard view, dashboard page | Yes | TC-DASH-01, 02 | Passed | QA-INT, DB |

### Non-functional requirements

| Requirement | Implementation module | Implemented | Test case | Test result | Evidence |
|---|---|---|---|---|---|
| NFR-01 Passwords and sessions | Auth and session services | Yes | TC-SEC-01 to 04, 14, 15 | Passed | QA-SEC, BE |
| NFR-02 Company isolation | Tenant filter, row-level security, composite keys | Yes | TC-ISO-01 to 03 | Passed | QA-SEC, DB, B-22 |
| NFR-03 Safe file handling | File service | Yes | TC-SEC-06 to 09 | Passed | QA-SEC |
| NFR-04 Exact and transactional data | PostgreSQL schema, repositories | Yes | Database suite; TC-APP-08 | Passed | DB, BE |
| NFR-05 Response and processing time | API, worker, indexes | Yes | PERF | Partially Verified | PERF |
| NFR-06 Safe failure and retry | Processing jobs, worker | Yes | TC-PROC-01, 02; processing job tests | Passed | QA-INT, BE |
| NFR-07 Usable review screen | Document review page | Yes | B-08 to B-11 | Partially Verified | Browser run |
| NFR-08 Clean and tested code | Source code, CI | Yes | Lint, type check, coverage | Passed | FE, BE, QA-02 |
| NFR-09 Reproducible system | Compose files, 48 migrations, seeds | Yes | Migration and seed tests | Partially Verified | DB, OPS-02 |
| NFR-10 No secrets in the repository | CI workflows, .gitignore | Yes | Gitleaks scan | Passed | QA-02 |
| NFR-11 Traceable decisions | Audit log, approval steps, correction history | Yes | TC-APP-01; audit tests | Passed | QA-INT, BE, B-13, B-16 |
| NFR-12 Live HTTPS deployment | Deployment files, health endpoints | No live deployment | TC-OPS-06 | Not Tested | None |
| NFR-13 Protected AI keys | Optional Gemini adapter | Yes | AI privacy and offline tests | Passed | AI |
| NFR-14 Basic accessibility | Frontend components | Yes | B-01 to B-21 | Partially Verified | Browser run |
| NFR-15 Requirement references | Test documents, this report | Yes | Traceability matrix | Partially Verified | This report |
| NFR-16 Supported platforms | Database scripts, frontend | Yes | DB suite; browser run | Partially Verified | DB, browser run |
| NFR-17 Growing data and users | Indexes, pagination, separate worker | Yes | PERF; query measurements | Partially Verified | PERF, QA-02 |

## E. UML models

The editable sources are in the `diagrams` folder. They open in draw.io (diagrams.net).

### Use Case Diagram

File: [Use_Case_Diagram.drawio](../diagrams/Use_Case_Diagram.drawio)

**Why it was created.** It shows in one picture who uses DocFlow AI and what each person can do. It helps to agree on the scope before looking at technical details.

**Actors.** **Visitor** has no account and can only register a company. **Employee**, **Manager**, **Admin** and **Owner** are the four roles in the system. Each role can do everything the role above it in the diagram can do, plus its own tasks. **Gemini API** is an external service. It is optional and switched off by default. The background worker is part of the system, so it is not an actor.

**Requirements modelled.** Every use case shows its requirement numbers. The diagram covers FR-01 to FR-03 and FR-05 to FR-30. Company isolation (FR-04) applies to every use case, so it is not drawn as a separate one.

**Include and extend.** “Include” is used only for steps that always happen, such as checking an uploaded file. “Extend” is used for steps that happen only in some cases: the two-factor code, manual entry, and the second approval for totals of 50,000 or more.

**Scope.** Everything inside the box is part of the product. Paying suppliers and accounting are outside the box and are not part of the main workflow.

### Sequence Diagram A: User Login

File: [Sequence_Login.drawio](../diagrams/Sequence_Login.drawio)

**Scenario.** A registered user logs in with an e-mail address and password. Owners and administrators also need a two-factor code.

**Participants.** The user, the login page in React, the Auth API, the authentication, two-factor and session services, and the PostgreSQL database.

**Order of messages.** The page sends the credentials. The API first limits the number of requests per address. The service then loads the user and checks the Argon2 password hash. Depending on the role and settings, the user gets a token directly or must enter a code first.

**Failure handling.** An unknown e-mail, a wrong password and a locked account give the same answer, so nobody can find out which accounts exist. Five wrong passwords lock the account for 15 minutes. A two-factor request ends after 5 minutes or 5 wrong codes.

**Why it is useful.** It shows that a correct password alone is not enough for privileged accounts, and it shows where tokens are created. It supports FR-02 and NFR-01.

### Sequence Diagram B: Document Upload and AI/OCR Processing

File: [Sequence_Document_Processing.drawio](../diagrams/Sequence_Document_Processing.drawio)

**Scenario.** An employee uploads an invoice or purchase order. The system reads it in the background and prepares it for review.

**Participants.** The employee, the upload and review pages, the Document API, PostgreSQL, the separate processing worker and the AI/OCR pipeline.

**Order of messages.** The API checks and stores the file, and creates a job in the same transaction. It answers immediately. The worker takes the job, runs the pipeline and saves the result. This part is **asynchronous**: the page asks for the status until the work is finished.

**Conditions.** A PDF with a text layer is read directly. A scan is cleaned and read with Tesseract. The result can be complete (SUCCESS), partial (PARTIAL) or failed (FAILED).

**Failure handling.** A rejected file is not stored. A failed extraction is retried up to three times. After that the document still becomes available for manual entry. Nothing is lost.

**Why it is useful.** It explains why uploading is fast although OCR is slow, and why a worker failure does not stop the website. It supports FR-05 to FR-13, FR-24 and NFR-06.

### Sequence Diagram C: Review, Approval and Export

File: [Sequence_Review_Approval.drawio](../diagrams/Sequence_Review_Approval.drawio)

**Scenario.** An employee checks and corrects the extracted data. A second person approves or rejects it. Approved data is exported.

**Participants.** The employee as reviewer, a manager or administrator as approver, the review and export pages, the Workflow API, the checks and approval policy, and PostgreSQL.

**Order of messages.** Corrections run all checks again. The reviewer marks the document as reviewed. The approval policy then decides whether this person may approve this document.

**Conditions.** The uploader and the reviewer cannot approve their own document. Managers approve up to their limit, which is 10,000 by default. Totals of 50,000 or more need two different approvers.

**Failure handling.** A missing right returns 403. A wrong state, an open error, an open duplicate or an old revision returns 409. A rejected document keeps its reason and can be reopened.

**Why it is useful.** It shows that no document becomes final without human control, and that only approved data leaves the system. It supports FR-20, FR-22, FR-23, FR-28, FR-29 and NFR-11.

### Sequence Diagram D: Invoice and Purchase Order Matching

File: [Sequence_Invoice_PO_Matching.drawio](../diagrams/Sequence_Invoice_PO_Matching.drawio)

**Scenario.** An employee compares an invoice with the purchase order it belongs to.

**Participants.** The employee, the review page, the Workflow API, the matching service and PostgreSQL.

**Order of messages.** The page first asks for purchase orders of the same supplier. The employee selects one. The service compares supplier, currency and total, and then each pair of lines.

**Conditions and failures.** A small rounding difference of up to 0.01 is accepted. A document of another company returns 404. An approved document or an old revision returns 409, and nothing is saved.

**Why it is useful.** It shows how wrong prices and quantities are found before payment. A later change makes the comparison outdated and blocks approval until it is repeated. It supports FR-21.

### State Machine Diagram: Document Lifecycle

File: [State_Diagram.drawio](../diagrams/State_Diagram.drawio)

**Why it is important.** Almost every rule in the system depends on the state of a document. The diagram shows all seven states that the database allows, and every way to move between them.

**How the lifecycle works.** A valid upload creates the state UPLOADED. The job is created in the same transaction, so the document moves to PROCESSING at once. After extraction it waits in PENDING_REVIEW for a person. Review leads to REVIEWED, and then to APPROVED or REJECTED. APPROVED and DUPLICATE are final.

**Failure and recovery.** Failed attempts are retried. When all attempts fail, the document still moves to PENDING_REVIEW for manual entry. A user can also start processing again from any state in the inner box. A rejected document can be edited or reopened.

**How invalid transitions are prevented.** Each API operation checks the current state before it writes. It also compares the revision the user saw with the stored one. Both failures return 409. Final documents are read-only. In addition, the database refuses unknown states, an approved row without an approver, and a rejected row without a reason.

**Relation to the backend.** The names are the exact values of the status column in the documents table. The transitions were checked against the update statements in the workflow, processing and integration code of the backend.

### State transitions

| From | To | Trigger | Condition |
|---|---|---|---|
| Start | UPLOADED | Upload | File passes all checks |
| UPLOADED | PROCESSING | Extraction job created | Same transaction as the upload |
| PROCESSING | PROCESSING | Attempt failed | Attempts left; wait 30, 120 or 600 s |
| PROCESSING | PENDING_REVIEW | Extraction finished | SUCCESS or PARTIAL |
| PROCESSING | PENDING_REVIEW | All attempts failed | Outcome FAILED, manual entry |
| PENDING_REVIEW | REVIEWED | Mark reviewed | Required fields complete |
| REVIEWED | PENDING_REVIEW | Edit, reopen, new match | Earlier review no longer counts |
| REVIEWED | REVIEWED | First of two approvals | Total of 50,000 or more |
| REVIEWED | APPROVED | Final approval | Policy satisfied, nothing open |
| REVIEWED | REJECTED | Reject | Reason of 10 to 500 characters |
| REJECTED | PENDING_REVIEW | Edit or reopen | Allowed role or uploader |
| PENDING_REVIEW, REVIEWED, REJECTED | PROCESSING | Reprocess | Not final |
| Any state that is not final | DUPLICATE | Duplicate confirmed | Allowed role |
