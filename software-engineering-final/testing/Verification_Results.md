# DocFlow AI: Verification Results

Date of the run: 20 December 2026

**Summary.** The application runs locally and the main workflow works in the browser (23 of 23 steps). In the main run, 3,220 automated tests passed, 10 were skipped and 1 failed because of its timing (ISS-13). There is no public deployment.

## 1. How to read the results

- **Automated test**: a program checked the result on 20 December 2026.
- **Browser run**: a script used the real pages in Chromium, with the real backend, worker and database.
- **Manual inspection**: a person read the code, the page or the document.
- **Earlier team result**: taken from a dated team report and not repeated here. The date is always given.
- **Assumption**: the test documents are synthetic. Results with real company documents may differ.

## 2. Web application status

| Part | Address | Result on 20 December 2026 |
|---|---|---|
| Frontend | http://127.0.0.1:5173 | Running, page returns 200 |
| Backend | http://127.0.0.1:8000 | Running, /health returns 200 |
| Database connection | http://127.0.0.1:8000/ready | 200, database connected, schema ready |
| API description | http://127.0.0.1:8000/docs | Available |
| Worker | no address | Running, processes jobs |
| Public HTTPS address | none | Not deployed |

Environment: Windows 11, Python 3.13, Node.js 24, PostgreSQL 18, Tesseract 5.5 with English only. All 48 migrations were already applied. No code change was needed to start the application. The optional hosted AI model was switched off. These addresses work only on the development computer while the services are running.

The automated tests and the browser run used separate, temporary databases.

## 3. Automated tests

| Code | Area | Folder | Tests | Passed | Failed | Skipped | Covers |
|---|---|---|---|---|---|---|---|
| DB | Database | database/tests | 165 | 165 | 0 | 0 | Migrations from empty, constraints, isolation, views, seeds |
| BE | Backend | backend/tests | 1,251 | 1,251 | 0 | 0 | Services, API, permissions, approval, worker, connectors (simulated) |
| QA-INT | Integration and contract | tests/integration, tests/contract | 104 | 103 | 1 | 0 | Whole application with PostgreSQL. One timing failure, see ISS-13 |
| QA-SEC | Security | tests/security | 62 | 62 | 0 | 0 | Tokens, roles, isolation, unsafe input, sessions, two-factor login |
| AI | AI and OCR | ai/tests | 1,203 | 1,193 | 0 | 10 | Extraction, OCR, confidence, line items, offline protection |
| FE | Frontend | frontend/src | 446 | 446 | 0 | 0 | Components, pages, services (34 files) |

- The failed test passed when it was run alone. The cause is explained in ISS-13.
- The skipped tests need a live AI service or an Arabic OCR model, or are switched off by default.
- One AI self-check needs two test files in the same run. It failed when the suite was split and passed when both files were run together.
- The backend tests were first started with the wrong local settings and then run again correctly (ISS-16). Only the correct run is counted.
- Static checks: frontend ESLint 0 errors, TypeScript 0 errors, backend Ruff with the project rules 0 errors. The AI, database and QA folders have no agreed lint rules yet.

## 4. Browser run

| ID | Step | Expected | Actual | Status |
|---|---|---|---|---|
| B-01 | Register a company on the page | Confirmation is shown | Company ready message shown | Pass |
| B-02 | Log in with a wrong password | Refused with a message | “Invalid email or password.” | Pass |
| B-03 | Log in with password and two-factor set-up | Dashboard opens | Dashboard opened | Pass |
| B-04 | Open an API session for test preparation | Token issued | Token issued | Pass |
| B-05 | New employee logs in | Dashboard opens | Dashboard opened | Pass |
| B-06 | Upload an invoice PDF on the page | Document is stored | Link to the new document shown | Pass |
| B-07 | Worker processes the invoice | PENDING_REVIEW | PENDING_REVIEW | Pass |
| B-08 | Open the review page | INV-EVAL-001, 3420.00 | INV-EVAL-001, 3420.00 | Pass |
| B-09 | Enter a wrong total and save | Issue R1 appears | Issue R1 shown | Pass |
| B-10 | Correct the total and save | Issue R1 disappears | Issue removed | Pass |
| B-11 | Mark the document as reviewed | REVIEWED | REVIEWED | Pass |
| B-12 | Employee tries to approve | 403 | 403 | Pass |
| B-13 | Admin rejects with a reason | REJECTED, reason shown | REJECTED, reason shown | Pass |
| B-14 | Reopen the rejected document | PENDING_REVIEW | PENDING_REVIEW | Pass |
| B-15 | Approval offered to a different person | Button is active | Button active | Pass |
| B-16 | Approve the document | APPROVED | APPROVED | Pass |
| B-17 | Edit an approved document | 409 | 409 | Pass |
| B-18 | Export approved data as CSV | File contains the invoice | Header and three item rows | Pass |
| B-19 | Upload the same invoice again | Duplicate warning | Warning shown | Pass |
| B-20 | Upload a purchase order | PENDING_REVIEW | PENDING_REVIEW | Pass |
| B-21 | Compare 100 × 55 with PO 100 × 50 | Differences 5.00 and 500.00 | 5.00 and 500.00 shown | Pass |
| B-22 | Another company opens the document | 404 | 404 | Pass |
| B-23 | Watch for page errors and server errors | None | None | Pass |

## 5. Functional validation

| ID | Scenario | Expected result | Actual result | Status | Evidence |
|---|---|---|---|---|---|
| FR-01 | Company registration | The company and its first account (role OWNER) are created together. A used e-mail is refused. | Company and owner created through the page. Duplicate e-mail returns 409, invalid input 422. | Passed | QA-INT, B-01 |
| FR-02 | Login and logout | Correct credentials open a session. Wrong ones get one common message. Tokens expire. | Login with a two-factor code reached the dashboard. A wrong password was refused. The access token lasts 15 minutes. | Passed | QA-INT, QA-SEC, B-02, B-03 |
| FR-03 | Employee management | Employees belong to one company. An inactive account cannot log in. | A created employee logged in. An inactive account gets 401. An employee cannot manage users (403). | Passed | QA-INT, BE, B-05 |
| FR-04 | Company isolation | Data of another company looks as if it does not exist (404). | A second company received 404 for the document. All isolation tests passed. | Passed | QA-SEC, DB, B-22 |
| FR-05 | Document upload | The original file is stored and a processing job is created. | An invoice PDF uploaded through the page was stored and processed. PNG and purchase order uploads pass in the tests. | Passed | QA-INT, B-06 |
| FR-06 | Invalid file rejection | Type, signature, size (10 MB) and pages (10) are checked. Nothing is stored on failure. | Renamed, damaged, oversized and 11-page files were refused with 413, 415 or 422, and no row was created. | Passed | QA-SEC |
| FR-07 | Processing status | The state moves from PROCESSING to PENDING_REVIEW and the page follows it. | The status changed to PENDING_REVIEW after the worker finished. | Passed | QA-INT, B-07 |
| FR-08 | OCR of scanned documents | A scan produces usable text. A PDF with a text layer is read directly. | English images are read correctly in the tests. Arabic scans are weak: 34.6 % header accuracy without the Arabic language model. | Partially Verified | AI, AI-EVAL |
| FR-09 | Invoice header extraction | Each value is stored with its confidence and its position in the document. | English held-out documents: 97.0 % of header fields correct (synthetic data). The browser run showed number and total correctly. | Passed | AI, AI-EVAL, B-08 |
| FR-10 | Invoice line items | One row per line of the invoice table. | Line items were extracted for the test invoices and can be edited on the review page. | Passed | AI, QA-INT |
| FR-11 | Purchase order extraction | Order number, supplier, date, total and lines are stored. | A sample purchase order was extracted and reached PENDING_REVIEW. | Passed | QA-INT, AI, B-20 |
| FR-12 | Varied layouts | Documents with new layouts still give usable data. | English held-out set 97.0 %. Arabic held-out set 60.9 % without the Arabic model and 79.7 % with it, below the team's 85 % gate. | Partially Verified | AI-EVAL |
| FR-13 | Confidence scores | A field below 0.80 gets a warning. | Scores are shown next to each field. Calibration error (ECE) measured as 0.035 on synthetic data. | Passed | AI, AI-EVAL |
| FR-14 | Document total check | A difference creates an ERROR on the total field. | A wrong total created issue R1. Correcting it removed the issue. | Passed | QA-INT, B-09, B-10 |
| FR-15 | Line item check | The wrong line or the subtotal is marked. | Both errors were detected with the line number. | Passed | QA-INT |
| FR-16 | Required fields | An ERROR is created and review is blocked. | A missing invoice number created R4 and blocked approval. | Passed | QA-INT |
| FR-17 | Invalid values | The value is refused or marked as an ERROR. | A negative quantity and invalid numbers were refused or marked. | Passed | QA-INT, QA-SEC |
| FR-18 | Warnings near fields | The field is highlighted and shows the message. | The review page shows the issue at the field and in the issue list. | Passed | FE, B-09 |
| FR-19 | Duplicate detection | Also detects the same file. Ignores spacing and letter case in numbers. | A second upload of the same invoice showed a duplicate warning. Other companies are never compared. | Passed | QA-INT, B-19 |
| FR-20 | Duplicate decision | Confirmed: state DUPLICATE. Dismissed: the document continues. | Confirmation set the state DUPLICATE and made the document read-only. | Passed | QA-INT |
| FR-21 | Invoice and PO matching | Supplier, currency, total and each line are compared. Differences are shown. | 100 × 55 against 100 × 50 showed a price difference of 5.00 and a total difference of 500.00. | Passed | QA-INT, B-21 |
| FR-22 | Review screen | File preview on the left, editable fields on the right. | Preview, highlighted evidence and editable fields were shown at 1366 × 768. | Passed | FE, B-08 |
| FR-23 | Review and approval | Only valid, reviewed documents are approved, by an allowed person. | Correct, review, reject, reopen and approve all worked. Employee approval returned 403 and editing after approval 409. | Passed | QA-INT, BE, B-10 to B-17 |
| FR-24 | Manual entry | The file is kept and the state becomes PENDING_REVIEW with outcome FAILED. | A blank document failed safely, was completed by hand and approved. | Passed | QA-INT |
| FR-25 | Document history | The original file is returned unchanged. | The list and the review page opened. The returned file was byte-identical. | Passed | QA-INT, B-21 |
| FR-26 | Search | Only matching documents of the company are returned. | Correct subsets were returned, also with 995 documents. | Passed | QA-INT, PERF |
| FR-27 | Status filter | Only documents in the selected state are shown. | Type and status filters returned the correct subsets. | Passed | QA-INT, PERF |
| FR-28 | CSV export | Only APPROVED documents, one row per line item, formulas escaped. | The downloaded CSV contained the approved invoice and its three lines. | Passed | QA-INT, B-18 |
| FR-29 | XLSX export | One sheet for documents and one for line items. | Both sheets were present with correct data. | Passed | QA-INT |
| FR-30 | Dashboard | The six counters follow the documents of the company. | All six counters matched the test data, with no double counting. | Passed | QA-INT, DB |

FR-08 and FR-12 are only partially verified because Arabic scans stay below the team's quality target.

## 6. Non-functional validation

| ID | Category | Acceptance criteria | Measured result | Status | Evidence |
|---|---|---|---|---|---|
| NFR-01 | Security | Argon2id hashes; access token of 15 minutes; rotating, revocable refresh token of at most 7 days. | All tests passed. The session ends after 8 hours, which is stricter than the plan. | Passed | QA-SEC, BE |
| NFR-02 | Security | Every cross-company request returns 404 and changes nothing. | All cross-company requests returned 404. | Passed | QA-SEC, DB, B-22 |
| NFR-03 | Security | Content signature is checked; at most 10 MB and 10 pages; files are never public. | All unsafe files were refused. File access needs a valid token. | Passed | QA-SEC |
| NFR-04 | Data integrity | Money is stored as exact decimals; related changes succeed or fail together. | 165 of 165 database tests passed. Old revisions are refused with 409. | Passed | DB, BE |
| NFR-05 | Performance | Upload of 10 MB below 2 s; list and search p95 below 1 s with 1,000 documents; one-page invoice ready below 60 s on staging. | Upload of 9.27 MB: 0.34 to 0.39 s. List p95 139 ms and search p95 213 ms with 995 documents. Invoice ready in 3.4 to 7.8 s. Measured on one local computer, not on staging. | Partially Verified | PERF |
| NFR-06 | Reliability | A failed job is retried up to 3 times; the file is never lost; the document always becomes reviewable. | One attempt and three retries, then PENDING_REVIEW with outcome FAILED. The original file is kept. | Passed | QA-INT, BE |
| NFR-07 | Usability | The review page works at 1366 × 768 and shows warnings beside their fields. | The whole review was completed at 1366 × 768. No test with real users has taken place. | Partially Verified | Browser run |
| NFR-08 | Maintainability | No lint errors; at least 70 % line coverage of backend services. | Backend and frontend lint: 0 errors. Type check: 0 errors. Backend coverage 73 % (measured 15 December). | Passed | FE, BE, QA-02 |
| NFR-09 | Maintainability | The system starts from empty with Docker Compose, migrations and seed data. | All migrations and seeds ran from empty. The Compose stack passed on 14 December on another computer; it was not repeated here because Docker is not installed. | Partially Verified | DB, OPS-02 |
| NFR-10 | Security | Secret scanning runs in CI and finds no real secret. | 0 real secrets found on 15 December. | Passed | QA-02 |
| NFR-11 | Data integrity | Approver, approval time, corrections and key actions are recorded. | Every decision stores person, role and time. Tests detect a changed audit row. | Passed | QA-INT, BE, B-13, B-16 |
| NFR-12 | Availability | A public HTTPS address with a health endpoint is online during the evaluations. | There is no public deployment. Health and readiness return 200 on the local computer only. | Not Tested | None |
| NFR-13 | Security | Keys of a hosted AI service stay on the server; only document content is sent. | The hosted service is off by default. The tests blocked and counted network access: 0 attempts. | Passed | AI |
| NFR-14 | Usability | Inputs have labels and the review form works with the keyboard. | Most form controls were found by their label. Keyboard use and an accessibility scan were not tested. | Partially Verified | Browser run |
| NFR-15 | Maintainability | Every issue, pull request and test case names a requirement ID. | Every requirement is linked to tests in this report. Issues and pull requests were not inspected. | Partially Verified | This report |
| NFR-16 | Compatibility | The system works with PostgreSQL 16 and with current Chromium, Firefox and Safari browsers. | Everything passed on PostgreSQL 18 and Chromium. The current schema has not been tested again on version 16, and other browsers were not tested. | Partially Verified | DB, browser run |
| NFR-17 | Scalability | List and search stay below 1 s as data grows and several users work at once. | Database queries took at most 4.14 ms with 10,521 documents (15 December). Load by several users at once was not tested. | Partially Verified | PERF, QA-02 |

### Time measurements

One local computer, one user at a time, 20 December 2026.

| Measurement | Target | Result |
|---|---|---|
| Upload of a 9.27 MB PDF (5 runs) | below 2 s | 0.34 to 0.39 s |
| One-page PDF invoice ready for review (5 runs) | below 60 s | 3.36 to 7.81 s |
| Document list, 995 documents (60 requests) | p95 below 1 s | median 107 ms, p95 139 ms |
| Search by number, 995 documents (60 requests) | p95 below 1 s | median 168 ms, p95 213 ms |
| Status filter, 995 documents (60 requests) | p95 below 1 s | median 76 ms, p95 81 ms |
| Dashboard (60 requests) | no target | median 15 ms, p95 21 ms |

## 7. AI and OCR quality

Results of the team evaluation, 11 to 15 December 2026, on synthetic documents. They were not measured again on 20 December.

| Measure | Result | Note |
|---|---|---|
| English documents, held-out set | 97.0 % | Header fields |
| Arabic PDFs with a text layer | 98.9 to 100 % | Header fields, two measurements |
| Arabic documents, held-out set, without Arabic model | 60.9 % | Includes scans at 34.6 % |
| Arabic documents, held-out set, with Arabic model | 79.7 % | Below the 85 % target |
| Duplicate detection | Recall 0.990, precision 1.0 | Synthetic pairs |
| Purchase order suggestion | 98.9 % | Correct order ranked first |

## 8. Not tested

- Public deployment and HTTPS
- Load with several users at the same time
- PostgreSQL 16 with the current schema
- Firefox and Safari
- Accessibility scan and keyboard use
- Dynamic security scan
- User acceptance test
- Live e-mail and electronic invoice services
- Arabic OCR on this computer (the language model is not installed)
