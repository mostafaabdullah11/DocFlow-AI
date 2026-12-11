# DocFlow AI — Requirements Traceability Matrix

Execution date: 2026-12-04. Requirement IDs are the functional areas defined
in [requirements-checklist.md](../../requirements-checklist.md).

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

Defect IDs refer to the defect list in [test-report.md](../../test-report.md).
