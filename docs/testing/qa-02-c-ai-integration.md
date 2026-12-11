# QA-02-C tranche 5 — AI v2, bilingual OCR and evidence

Sources: master plan §6.7, AI-02-C/D/E, BE-02-J, QA-02-C; DB migration 121.
The fixtures are synthetic D2 **train** entries (not held-out). No model tuning,
paid LLM calls or research accuracy claims. Explicit rules+ranker+calibration profile.

| ID | Test | Scope |
|---|---|---|
| AI-V2-01 | Language and actual Arabic Tesseract OCR | 2 direct pipeline cases |
| AI-V2-02 | Number, supplier, total and PO reference against truth | 2 direct cases |
| AI-V2-03 | Currency against truth | 2 direct cases |
| AI-V2-04 | Date against truth | 2 direct cases |
| AI-V2-05 | Raw/calibrated confidence, model loaded, normalized evidence, reasons and rows | 2 direct cases |
| AI-V2-06 | Upload, real worker, API evidence/preview, PostgreSQL language, invoice and evidence persistence | 2 integrated cases |

## Measured local evidence (supplied dev 07950cb)

Linux, Python/pytest, installed Tesseract ara+eng; real offline pipeline.
`python -m pytest tests/integration/qa02_ai_v2.py -q -rs` with no test DB URL:
**8 passed, 2 failed, 2 skipped** (6.46 s). No v2 database/worker run.

| Candidate defect | Fixture | Expected | Observed | Suggested owner |
|---|---|---|---|---|
| QA-AI-AR-CURRENCY-01 | d2_13_ar_invoice_t2.pdf | EGP | null | M2 |
| QA-AI-MIXED-DATE-01 | d2_33_bi_invoice_t2.pdf | 2026-03-08 | null | M2 |

These are observed smoke-case regressions/gaps, not proof of failing the aggregate
research gate. Confirm severity and open Issues with M2; no remote Issues created.
The two failures are deliberately retained (not xfail). Train ground-truth hashes
match original CRLF bytes after Git newline normalization; document hashes are
checked exactly. This tolerance is for train smoke JSON only, never the frozen
IM2 research manifest. No dataset files modified.

## Reproduce

Install AI requirements and Tesseract with ara and eng traineddata. On Windows,
ensure the Tesseract executable is on PATH. Run direct tests without DB setup:

```bash
python -m pytest tests/integration/qa02_ai_v2.py -k 'not api_and_database' -v -rs
```

Integrated tests require H-09, BE-02-J/K, DB-02-F/H, migrated disposable `_test`
DB with restricted app role, and no other workers. Use the same exclusive-queue
conditions as tranche 4, then run explicitly:

```bash
QA02_QUEUE_EXCLUSIVE=1 python -m pytest tests/integration/qa02_ai_v2.py -k api_and_database -v -rs
```

API response shape and database mapping must be confirmed on integration; endpoint
payload content is only checked for presence in this draft. Still outstanding:
API-to-DB evidence equivalence, preview geometry, corrections/history, R6 calibrated
threshold, reprocessing evidence runs, Arabic numeric/date/RTL variants and held-out
accuracy/ECE/IoU evaluation (QA-02-I). Do not claim complete F-01–F-03 coverage.
