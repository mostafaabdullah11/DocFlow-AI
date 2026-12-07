# tests — Independent QA Suites (QA-01)

Owner: QA Engineer (M6). These suites test the **integrated** system from the
outside; component unit tests stay with their owners (`backend/tests`,
`frontend/src/**/*.test.tsx`, `ai/tests`, `database/tests`).

| Folder | Tool | What it covers |
|---|---|---|
| `integration/` | pytest + FastAPI `TestClient`, real PostgreSQL, real AI/OCR (LLM disabled) | Authentication (8), document upload/processing/search (8), business workflow: validation R1–R5, acknowledgement, duplicates, matching, approval rules, export, dashboard (33) |
| `security/` | pytest | JWT (missing, expired, tampered, `alg: none`, 8-hour lifetime), role checks, company isolation, upload attacks (spoofed/corrupt files, size and page limits), SQL-injection probes, malformed input, no internal error leakage (16 test functions, 20 cases with parametrization) |
| `e2e/` | Playwright (Chromium) | 5 browser scenarios against the running frontend + backend |
| `conftest.py`, `qa_support.py` | — | Shared fixtures: isolated database guard, fictional tenants, upload/save helpers |

Test documents come from `ai-eval/documents/` (fictional, generated) and
`test-data/documents/`.

## 1. Integration and security tests

Requirements: Python 3.12+, `pip install -r backend/requirements.txt -r ai/requirements.txt`,
Tesseract OCR on `PATH`, and a **migrated, disposable** PostgreSQL database
whose name ends in `_test`.

```bash
# create and migrate the test database once (dbmate, or `make db-test-up`)
export DOCFLOW_TEST_DATABASE_URL=postgres://docflow_user:<password>@127.0.0.1:5432/docflow_ai_test
python -m pytest tests/integration tests/security -q
```

* Without `DOCFLOW_TEST_DATABASE_URL` every test is **skipped** with a
  "NOT RUN" reason — a skipped run is not a pass.
* The fixture refuses database names that do not end in `_test`.
* Each test registers its own fictional company (`@example.com` addresses),
  so tests do not depend on each other or on seed data.
* No external AI service is called (`DOCFLOW_ENABLE_LLM=0`, empty `GEMINI_API_KEY`).

CI: job *Backend PostgreSQL and QA Integration Tests* in
`.github/workflows/backend-ci.yml` runs these suites and fails if any test is
skipped.

## 2. End-to-end browser tests (Playwright)

The E2E suite drives a running stack. Start it in three terminals:

```bash
# 1) backend on :8000 against a migrated *_test database
cd backend
APP_ENV=testing AUTH_STORAGE=postgres \
DATABASE_URL=postgresql+psycopg://<user>@127.0.0.1:5432/docflow_e2e_test \
JWT_SECRET=<random 32+ byte test secret> AI_PROCESSING_MODE=real DOCFLOW_ENABLE_LLM=0 \
ALLOWED_ORIGINS=http://127.0.0.1:5173 \
python -m uvicorn app.main:app --host 127.0.0.1 --port 8000

# 2) frontend on :5173 in live mode
cd frontend
VITE_API_BASE_URL=http://127.0.0.1:8000 VITE_DOCUMENTS_MODE=live npx vite --host 127.0.0.1 --port 5173

# 3) tests
cd tests/e2e
npm ci
npx playwright install chromium     # first time only
npx playwright test
```

Against Docker Compose instead: `E2E_BASE_URL=http://127.0.0.1:8080 E2E_API_URL=http://127.0.0.1:8000 npx playwright test`.

| Scenario | Spec |
|---|---|
| 1. Register → login → upload → review → R1 error → correct → review → approve → CSV export | `test_invoice_workflow.spec.ts` |
| 2. Same invoice uploaded twice → duplicate warning → view matched → confirm duplicate (read-only) | `test_duplicate_workflow.spec.ts` |
| 3. PO 100 × 50 EGP vs invoice 100 × 55 EGP → differences 5.00 / 500.00 displayed and stored | `test_po_matching.spec.ts` |
| 4. Unreadable PDF → extraction FAILED → manual entry → review → approve | `test_failed_extraction.spec.ts` |
| 5. Company B cannot list, open or download Company A's document | `test_company_isolation.spec.ts` |

Reports: `playwright-report/` (HTML), `test-results/junit.xml`; traces and
screenshots are kept for failures. These folders are git-ignored.

The User Manual screenshots are produced from the same stack with
`npx playwright test --config screenshots.config.ts`
(`user-manual.screenshots.ts`).

## 3. Results

Latest execution results, defects and open items are in
[`docs/testing/test-report.md`](../docs/testing/test-report.md).
