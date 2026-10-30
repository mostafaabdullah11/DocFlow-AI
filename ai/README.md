# DocFlow AI — AI/OCR Extraction Module

> **Scope:** AI/OCR extraction, hybrid inference, validation, confidence, and evaluation. This README documents the AI team's work; it does not claim that the full frontend/backend application is complete.

## Overview

DocFlow AI extracts structured data from **invoices** and **purchase orders (POs)** supplied as text-based PDFs, scanned PDFs, or supported images. It uses a **mandatory hybrid extraction strategy** when Gemini is enabled: the local Regex/Rules branch and the live Gemini API branch **both execute**, then their results are reconciled and validated. A deterministic Rules-only mode remains available for offline operation and testing.

### Processing architecture

```text
Invoice / Purchase Order (PDF or image)
                 |
        PDF text extraction
          /             \
 Embedded text        Scanned / image
       |                     |
       |           Preprocessing + Tesseract OCR
       |                     |
       +------ Document text + OCR evidence ------+
                                                  |
                            +---------------------+---------------------+
                            |                                           |
                     Regex + Rules                             Live Gemini API
                     Header + items                            Header + items
                            |                                           |
                            +---------------------+---------------------+
                                                  |
                                   Evidence-aware hybrid merge
                                                  |
                                  Schema + financial validation
                                                  |
                               Field confidence + review decision
                                                  |
                                 Structured JSON + diagnostics
```

## Implemented functionality

- **Document ingestion:** embedded-text PDFs, image-only/scanned PDFs, supported image files, and multi-page documents.
- **OCR:** Tesseract with image preprocessing and OCR word-confidence signals; supports real image-only evaluation fixtures.
- **Rule-based extraction:** labeled fields, multiple header aliases, multiline values, multi-column layouts, varied dates and currencies, and US/European monetary formatting.
- **Line-item extraction:** descriptions, quantities, unit prices, line totals, repeated table headings, and multi-page item lists.
- **Live Gemini extraction:** structured extraction of both header fields and line items in one request per document where practical.
- **Mandatory Hybrid mode:** both Rules and Gemini are invoked even if Rules have already filled every field.
- **Evidence-aware merge:** agreement is recorded; Gemini-only values require source evidence; disagreements are handled using label context, financial and row arithmetic, and OCR confidence. Unresolved disagreements produce warnings and require review.
- **Validation:** Pydantic models, normalized dates and money, line-item arithmetic, and applicable subtotal/tax/discount/total checks.
- **Resilience:** bounded retries, timeouts, call budget, circuit breaker, and explicit degraded behavior when Gemini is unavailable.
- **Confidence and human review:** per-field heuristic confidence, OCR uncertainty detection, source provenance, and `review_required` metadata.
- **Evaluation:** document-level reporting and aggregate header/line-item metrics, with Rules-only, Gemini-only, and Hybrid comparisons.
- **Automated QA:** regression/unit tests, simulated API failures, extraction-mode tests, OCR-confidence tests, and opt-in live Gemini tests.

## Extraction modes and result semantics

| Mode | Execution behavior | Intended use |
| --- | --- | --- |
| `RULES_ONLY` | Regex/Rules only; **no Gemini call** | Offline execution, regression tests, baseline |
| `GEMINI_ONLY` | Gemini extraction without filling answers from Rules | Comparative benchmarking |
| `HYBRID` | **Both** Regex/Rules **and** live Gemini, followed by merge | Main configured online workflow |
| `HYBRID_DEGRADED` | Gemini failed; Rules result retained with explicit degraded/review status | Controlled failure handling |

Execution metadata is distinct from extraction completeness:

- `outcome` (`SUCCESS`, `PARTIAL`, `FAILED`) represents the extraction/completeness and validation outcome under the implemented policy.
- `extraction.execution` distinguishes `HYBRID_COMPLETED`, `HYBRID_DEGRADED`, `RULES_ONLY`, and `GEMINI_ONLY`.
- `review_required` indicates whether a human should verify the result. **A `SUCCESS` outcome alone does not guarantee that OCR was correct.**

For the precise, versioned output contract and warning codes, see [`docs/ai/extraction-contract.md`](../docs/ai/extraction-contract.md). For the detailed hybrid design, see [`docs/ai/hybrid-extraction.md`](../docs/ai/hybrid-extraction.md).

### Conflict handling

1. When Rules and Gemini **agree**, keep the validated value and record `BOTH_AGREE`.
2. When **only Rules** has a grounded value, retain it as not independently confirmed.
3. When **only Gemini** has a grounded value, use it if supported by the document and validation.
4. When they **disagree**, first check wrong-label evidence, then amount arithmetic, line-item arithmetic, and OCR word confidence. If still unresolved, keep the Rules candidate with `FIELD_CONFLICT` and `review_required`.
5. If Gemini is unavailable, return a clearly marked `HYBRID_DEGRADED` result; never claim both sources completed.

Gemini evidence must appear in the extracted document text; a plausible but unsupported value is not sufficient.

### Confidence scores

The current per-field scores are **heuristic indicators, not calibrated probabilities**. Representative policy values from the implementation report:

| Condition | Heuristic score |
| --- | ---: |
| Rules and Gemini agree | 0.90 |
| Both agree on OCR-derived text | Capped at 0.80 |
| Rules only, Gemini unavailable | 0.75 |
| Rules only, Gemini did not confirm | 0.70 |
| Gemini only | 0.65 |
| Conflict settled by validation | 0.60 |
| Unresolved conflict / inconsistent amount / uncertain OCR word | 0.40 |

OCR uncertainty may trigger `review_required` **without** changing `outcome`. The scores still need calibration on independent, real-world data.

## Project structure

```text
ai/
├── schemas.py                 # Pydantic data contracts
├── pdf_reader.py              # PDF reading and page detection
├── preprocessing.py           # Image preprocessing
├── ocr_engine.py              # Tesseract OCR and word confidence
├── text_extraction.py         # Text/OCR orchestration
├── rules_extractor.py         # Header regex/rules
├── line_items_extractor.py    # Product/item parsing
├── llm_extractor.py           # Gemini structured extraction
├── hybrid_extractor.py        # Extraction-mode orchestration
├── hybrid_merge.py            # Evidence-aware merging
├── arithmetic.py              # Financial consistency checks
├── confidence.py              # Confidence and review policy
├── llm_cache.py               # Evaluation/replay support
├── pipeline.py                # End-to-end entry point
├── evaluation.py              # Header metrics
├── line_items_evaluation.py   # Item metrics
├── batch_evaluation.py        # Dataset evaluation
└── tests/                     # Unit, regression, and opt-in live tests

ai-eval/
├── documents/                 # Evaluation PDFs (15)
├── ground_truth/              # Corresponding JSON annotations (15)
├── generate_dataset.py        # Deterministic fixture creation/verification
├── scan_robustness.py         # OCR stress testing
├── reports/                   # Mode comparisons, usage ledger, replay reports
└── README.md                  # Dataset-specific documentation

docs/ai/
├── extraction-contract.md     # Backend-facing schema and warnings
└── hybrid-extraction.md       # Architecture/merge behavior
```

## Local setup (Windows / PowerShell)

From the project root, activate the existing virtual environment:

```powershell
.\.venv\Scripts\Activate.ps1
```

Install dependencies using the **repository's existing dependency manifest** (inspect it before choosing a command). Tesseract must be installed and accessible as configured by the project; the development setup uses `C:\Program Files\Tesseract-OCR\tesseract.exe`.

### Gemini configuration

The API key is read from the project environment configuration. **Never paste the key into source code, logs, tests, this README, or Git.** Keep `.env` ignored by Git.

The latest live evaluation used `gemini-3.5-flash-lite` via a local environment override. The previous `.env` default, `gemini-3.8-flash`, experienced timeouts and 503/504 errors in that run. Verify model availability and pricing for your own account before deployment.

Example local `.env` configuration **without secrets**:

```dotenv
DOCFLOW_ENABLE_LLM=1
DOCFLOW_LLM_MODEL=gemini-3.5-flash-lite
# Keep the existing Gemini API key variable used by llm_extractor.py.
# Do not commit your real .env file.
```

`DOCFLOW_ENABLE_LLM=0` forces deterministic Rules-only mode. Normal unit tests are isolated from live network calls.

### Process one document

```powershell
@'
from pathlib import Path
from dotenv import load_dotenv
from ai.pipeline import process_document

load_dotenv(dotenv_path=Path('.env'), override=False)
result = process_document('ai-eval/documents/invoice_with_items_01.pdf', 'INVOICE')
print(result.model_dump_json(indent=2))
'@ | python
```

With LLM enabled and correctly configured, this calls both branches in Hybrid mode. Inspect `extraction.execution`, source statuses, warnings, confidence, and `review_required` in the result rather than relying on `outcome` alone. This example is **live and can consume API quota**.

## Evaluation and tests

### Run normal offline tests

```powershell
python -m pytest -q ai\tests
```

**Latest reported run:** `652 passed, 3 skipped, 0 failed`. The three skipped cases are opt-in live Gemini tests; ordinary test runs block outbound network attempts.

### Verify synthetic fixtures

```powershell
python ai-eval/generate_dataset.py --check
```

The generation checker reported **10 new fixtures, 25 new item rows, 0 problems**. The full dataset includes **5 original + 10 new = 15 document pairs**, with **36 expected line-item rows** in total.

### Run Rules-only batch evaluation

```powershell
$env:DOCFLOW_ENABLE_LLM = '0'
python -m ai.batch_evaluation
Remove-Item Env:DOCFLOW_ENABLE_LLM
```

Mode-specific evaluation and replay details are documented in [`ai-eval/README.md`](../ai-eval/README.md). The full Gemini-only and Hybrid comparisons were performed with a controlled call budget; **do not interpret the replayed timing as live API latency**.

### Dataset scenarios

| Document | Main scenario |
| --- | --- |
| `invoice_with_items_01.pdf` | Standard invoice and item table |
| `invoice_scanned_02.pdf` | Image-only scanned invoice |
| `invoice_alt_layout_03.pdf` | Alternative field labels |
| `invoice_discount_04.pdf` | Discount, VAT, due-date distractor |
| `invoice_multiline_05.pdf` | Values on lines below labels |
| `invoice_european_06.pdf` | European monetary formatting |
| `invoice_scanned_rotated_07.pdf` | Rotated/noisy scan |
| `invoice_multipage_08.pdf` | Multi-page invoice and items |
| `invoice_noisy_09.pdf` | Dense metadata and distractors |
| `invoice_table_columns_10.pdf` | Visually aligned PDF columns |
| `po_01.pdf` | Standard purchase order |
| `po_two_column_02.pdf` | Two-column header |
| `po_discount_03.pdf` | PO discount and delivery date |
| `po_multipage_04.pdf` | Multi-page PO and items |
| `po_scanned_05.pdf` | Image-only scanned PO |

All 15 PDFs have matching, separately defined ground-truth JSON files. Both new scanned PDFs were verified to contain no selectable text or fonts; both new multi-page fixtures were confirmed to have two pages.

### Latest reported metrics (synthetic evaluation set)

| Metric | Rules only | Gemini only | Hybrid |
| --- | ---: | ---: | ---: |
| Header accuracy | 100% | 100% | 100% |
| Header precision / recall | 100% / 100% | 100% / 100% | 100% / 100% |
| Item row precision / recall / F1 | 100% / 100% / 100% | 100% / 100% / 100% | 100% / 100% / 100% |
| Item field accuracy | 100% | 100% | 100% |
| Fully correct documents | 15/15 | 15/15 | 15/15 |
| Correct line-item rows | 36/36 | 36/36 | 36/36 |

**Evaluation provenance:** 15 live Hybrid Gemini requests were made successfully and shared with the Gemini-only comparison. Final-code Gemini-only and Hybrid results were also reproduced with saved response replay. The reports distinguish live calls from replayed results. The Rules-only evaluation has zero Gemini calls.

This **does not** establish 100% accuracy on unseen business documents. The synthetic fixtures were used during development of the extraction rules and merge logic; independent real-world testing is still required.

### Gemini live usage and performance

The reported controlled session used **39 of 40 allowed attempts**, with **32 successful generations** plus one metadata call. Most successful requests used `gemini-3.5-flash-lite`; `gemini-3.8-flash` showed several transient failures. On the 15-document Hybrid dataset run: **15 live requests, 0 failures, 0 retries**, with **7,775 input** and **7,787 output tokens** reported. Estimated list-price API usage was **about US$0.022** for that dataset run and **about US$0.045** for the broader session; actual billing may differ, including possible free-tier coverage. The Flash-Lite request latency averaged approximately **2.9 seconds** in the session.

### Noisy-scan robustness

On **12 additional mild-noise scan variants** outside the main dataset:

| Mode | Fully correct |
| --- | ---: |
| Rules only | 8/12 |
| Gemini only | 11/12 |
| Live Hybrid before final OCR-confidence rule | 10/12 |
| Hybrid after rule, replaying the same responses | 11/12 |

These are small exploratory results; the post-fix score reused the same samples and must not be treated as an independent test. OCR can still misread a character with high apparent confidence, and both Rules and Gemini may agree on the same wrong OCR text. OCR review flags also produce false positives. The larger earlier scan stress set yielded **22/40** fully correct mild-noise and **6/40** fully correct heavy-noise documents in Rules-only evaluation.

## Security and operational practices

- Keep `.env` and API keys out of Git; review staged changes before committing.
- Normal pytest runs must not call paid/live Gemini endpoints.
- Run live tests only as an explicit opt-in with a strict call budget and synthetic data.
- Do not send confidential invoices to external models without the required authorization/privacy review.
- Use retries, bounded timeouts, and a circuit breaker; show degraded execution in metadata.
- For the backend, process Hybrid extraction off the synchronous request thread, since it can take seconds per document.
- The backend should use `review_required` **in addition to** `outcome`.

## Known limitations / remaining handoff work

1. **OCR reliability:** shared/confident character mistakes remain possible; heavy-noise scans were not run through live Hybrid evaluation.
2. **Confidence calibration:** current scores are heuristic, not empirically calibrated probabilities; review flags can produce false positives.
3. **Evaluation scope:** synthetic data and a small additional noisy-scan sample are insufficient to establish real-world generalization.
4. **Document formats:** stacked labels without colons, three-decimal currencies, and item rows broken across several lines were not covered by the evaluation.
5. **Input limits:** current Gemini text request is limited to approximately 24,000 characters per document.
6. **Financial semantics:** unusual totals involving shipping or VAT-inclusive arrangements may need careful warning/contract review.
7. **Model choice:** select and verify a stable supported Gemini model; the earlier default suffered transient failures.
8. **Backend integration:** the contract is documented, but integration against the real backend has **not yet been verified**.
9. **Real-world acceptance:** perform independent testing on new documents not used to tune the pipeline.

## Git handoff

The previous agent run did **not** commit or push changes, and reported that much of `ai/` and the dataset were still **untracked**. Review your working tree before staging anything:

```powershell
git branch --show-current
git status --short
```

On your **own feature branch**, stage only the AI-related files intended for the PR, inspect the staged contents, and confirm that `.env` is not staged:

```powershell
git add ai ai-eval docs/ai
git diff --cached --stat
git status
```

After review, use your team's usual commit/PR flow. **Do not push directly to `main` or `development`** unless your team explicitly requires it. Never stage the real `.env` or other secrets.

---

**Status:** AI/OCR extraction, mandatory Hybrid implementation, validation, documented backend contract, synthetic evaluation, and automated testing are complete per the latest local reports. Independent production-style testing and real backend integration remain open.
