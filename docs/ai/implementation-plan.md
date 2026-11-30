# AI-01 — Sprint 1 Hybrid Implementation Plan (v0.3)

> **Status update (2026-11-30, AI-01 remediation):** stages 1-5 are implemented on the AI side: PDF/OCR, headers and line items, confidence, evaluation (21 documents incl. JPG/PNG), `process_document`, documentation and sequence diagram. Gemini is now **opt-in** (Rules only by default). Still open: M3 approval of the contract, merged Backend integration, live Gemini re-evaluation, and testing on approved real documents. Current state: [architecture.md](architecture.md), [evaluation.md](evaluation.md), [limitations.md](limitations.md). The text below is the original plan.

**Owner:** M2 AI/OCR Engineer. **Review:** M3 Backend + M6 QA. **Integration branch:** `development` through PR (team policy). The MVP supports English printed invoices and purchase orders, PDF/JPG/PNG, up to 10 MB and 10 PDF pages per project upload limits.

## Design choice

From the very first implementation, the information-extraction stage uses **both** a cloud-hosted LLM and rules/regex on the recognized text. Neither has authority to approve or change financial records. The model returns structured suggestions and exact evidence strings; rules return their own candidates. Arbitration records agreement, grounded unmatched values, or conflicts. Pydantic validates the output. No imaginary data, even if this means `PARTIAL`.

The default adapter uses a **hosted Cloud API** (Gemini Developer API). It requires approved API credentials and a configured model; no local LLM is needed. Do not send real documents before privacy, budget and provider permissions are reviewed.

## Ordered phases and acceptance gates

| Stage | Work | Exit / testable output | Handoff |
|---|---|---|---|
| 1. Contract + hybrid text slice | Fields, Pydantic models, rules, cloud API adapter, evidence validation and arbitration | `process_text(text, type)` works with a mocked AI model and deterministic tests; documented JSON | M3 reviews names, date policy, warning codes, `PO` vs `PURCHASE_ORDER`; M5 reviews secrets |
| 2. PDF/OCR | PyMuPDF, Tesseract, Pillow/OpenCV, page-level text fallback, format/limit checks | One text-extraction entry point works with searchable PDF, scanned PDF, JPG and PNG; safe errors | M3 receives text extraction API and runtime requirements; M5 installs Tesseract |
| 3. Headers + line items | Improve rules and LLM prompts for invoice/PO fields and row candidates, page/table evidence | Multiple layouts and item rows represented without invented quantities; conflict warnings | M3 receives structured sample outputs |
| 4. Confidence + testing + evaluation | 10 invoices, 5 POs, >=4 layouts, ground truth; pytest, OCR vs extraction metrics, output normalization | Reproducible tests, evaluated predictions and actual per-field accuracy (no invented metrics) | M6 independently verifies fixtures/results |
| 5. Unified pipeline + release | Final `process_document(file_path, document_type)`, docs, diagram, README, integration demo | Backend can import and call it without PostgreSQL, PR reviews passed | M3 / M6 receive final module |

### Stage 1 (this starter's scope)

- [x] Proposed `fields.md`, `architecture.md`, `extraction-contract.md`.
- [x] Pydantic schema for header, items, confidence, warnings and outcomes.
- [x] Rules + hosted Gemini structured-output adapter (cloud API).
- [x] Hybrid candidates with verbatim evidence checks and conflict warning.
- [x] Automated tests with mocked model; executed results recorded.
- [ ] Backend (M3) approves field contract and enum choices.
- [x] Live cloud model inference verified on synthetic documents (earlier session; see ai-eval/README.md). Not repeated for the remediation.

**Next implementation task:** implement `ai/pdf_reader.py`, `ai/ocr_engine.py`, `ai/preprocessing.py`, `ai/text_extraction.py`, then connect them to this text-only hybrid step.

### Integration boundaries

- M2 owns extraction logic and measurement, **not** upload/auth, PostgreSQL, duplicate detection, business validation or approval.
- M3 owns API/storage/status, and must sign off on contract changes.
- M5 installs runtime dependencies, configures CI and secrets.
- M6 independently tests/compares ground truth.

### Quality constraints

1. Cloud LLM output must pass JSON schema and evidence checks. A verbatim span alone does not prove semantic correctness.
2. Timeout/refusal/invalid output must trigger safe rules fallback and a warning.
3. Dates, amounts and currencies must be normalized; ambiguous dates must be documented.
4. Rule-vs-LLM conflicts remain reviewable, not silently accepted.
5. Heuristic confidence is **not** a calibrated probability.
6. No confidential real documents or secrets in the repo; mock inference in CI.
7. Report measured performance only after a ground-truth dataset is prepared.
