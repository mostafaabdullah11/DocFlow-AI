# DocFlow AI — Hybrid AI/OCR Architecture (PROPOSED, v0.1)

We start with **hybrid AI + Regex/Rules immediately**. Rules are not a separate preliminary delivery and LLM is not the sole extraction engine. The document-to-text stage remains independent from understanding.

```mermaid
flowchart TD
    A[Input PDF / JPG / PNG] --> B[Format detection and limits]
    B --> C{Usable PDF text layer?}
    C -->|Yes / PDF page| D[PyMuPDF text and positions]
    C -->|No / scan / image| E[Render or load image]
    E --> F[Preprocessing, chosen by evaluation]
    F --> G[Tesseract OCR and positions]
    D --> H[Unified text + layout + warnings]
    G --> H
    H --> I[Rules / Regex candidates]
    H --> J[Hosted Cloud API structured candidates (default on)]
    I --> K[Grounding and conflict resolution]
    J --> K
    K --> L[Line-item reconstruction]
    L --> M[Heuristic confidence + warnings]
    M --> N[Pydantic validation]
    N --> O[Structured JSON for Backend]
    J -.->|API error / refusal / timeout| I
```

## Modules and responsibility

- `ai/pdf_reader.py`: page-by-page PyMuPDF extraction and render fallback (Phase 2).
- `ai/ocr_engine.py` and `ai/preprocessing.py`: Tesseract and image preprocessing (Phase 2).
- `ai/text_extraction.py`: unified method selection, supports mixed PDFs (Phase 2).
- `ai/rules_extractor.py`: deterministic labeled-field candidates **implemented for Phase 1 header**.
- `ai/llm_extractor.py`: **hosted Cloud API** structured-output adapter (default on) with a common `HeaderModel` protocol so another provider can be added later. Implemented for Phase 1 header.
- `ai/hybrid_extractor.py`: rule + model arbitration with source-evidence checking **implemented for Phase 1 text**.
- `ai/invoice_extractor.py`, `ai/po_extractor.py`, `ai/line_items_extractor.py`: full field and row extraction (next phases).
- `ai/confidence.py`: final documented heuristic scoring (next phases).
- `ai/schemas.py`: stable shape and types **implemented**.
- `ai/pipeline.py`: final `process_document(file_path, document_type)` entrypoint (next phases).

## Hybrid policy

1. Both rules and **cloud LLM** examine the same recognized text by default; debugging/CI can disable or mock the model.
2. Model proposals require source-literal evidence spans. A grounded candidate must be supported by actual text, not just format validation.
3. If rules and model agree, raise heuristic trust score. If they disagree, retain the rule value as uncertain, emit `FIELD_CONFLICT`, and require review. This conflict policy is provisional.
4. If model is ungrounded, discard its value; if model fails, return rule-derived result plus `LLM_FALLBACK` warning.
5. Evidence checks are conservative and **not proof of factual correctness**, especially for tables, repeated totals, and ambiguous context. Further evaluation required.
6. The AI module does not approve documents or access PostgreSQL.

## Privacy and model configuration

Hosted Cloud API is enabled by default (`DOCFLOW_ENABLE_LLM=1`, `DOCFLOW_LLM_PROVIDER=gemini`). The Gemini Developer API is the initial adapter; it returns Pydantic-validated structured fields with source evidence. Use `GEMINI_API_KEY` through secrets management, not Git. The model ID is configurable by `DOCFLOW_LLM_MODEL`; it is a team-approved deployment choice, not a measured accuracy recommendation. The `HeaderModel` interface allows other cloud providers later. No Ollama or local LLM is required.

**Privacy gate:** Use only synthetic/approved documents until M3/M5 have reviewed provider terms, document retention, cost, and permissions. The Gemini API is a different provider with its own privacy/data-handling terms; there is no OpenAI `store=False` parameter here. Independent policy review is required. OCR content is treated as untrusted data. On API errors, rules provide a controlled fallback.

## Explicit current limitations

This Phase 1 code operates on **text**, not files, and does **not** yet implement OCR, table extraction, complete line items, document scoring, nor a full Backend `process_document` function. Live cloud LLM calls cannot be verified without a configured, approved model, credentials, network access and provider authorization; tests mock the adapter. Deterministic and mocked-model unit tests are runnable now. No extraction accuracy percentage is claimed.
