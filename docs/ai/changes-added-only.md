> **Historical (Phase 1, October 2026).** Superseded: `process_document` and line items are implemented, Gemini is opt-in and no module loads `.env` on import. Current documentation: [architecture.md](architecture.md), [extraction-contract.md](extraction-contract.md).

# AI-01 Phase 1 — Add-only merge notes

## Repository integrity

The uploaded **DocFlow AI.zip** is treated as the authoritative repository scaffold. The integration adds new files under the existing `ai/` and `docs/ai/` folders, plus example results. **No original file is overwritten, moved, renamed, or deleted**. The `.git/` directory is also preserved exactly as supplied in the full archive. Do not replace the `.git` directory of an existing working clone with the archived copy; use the additions-only archive to update your active clone.

The existing root `.env.example`, `.gitignore`, `README.md`, `ai/__init__.py`, and `ai/README.md` were intentionally kept unchanged. New instructions are in `ai/PHASE1_GEMINI.md`; supplementary environment variables are in `ai/gemini.env.example` (an example, not an actual secret).

## Phase 1 only

New code: `ai/schemas.py`, `ai/llm_extractor.py`, `ai/rules_extractor.py`, `ai/hybrid_extractor.py`, `ai/requirements.txt`.
New tests: `ai/tests/test_*.py`.
New docs: `docs/ai/fields.md`, `architecture.md`, `extraction-contract.md`, `implementation-plan.md`.
New examples: `examples/`.

The current interface `process_text(text, document_type)` takes **already extracted text**. PDF reading, OCR, line-item extraction, and the final `process_document(file_path, document_type)` are subsequent phases. No live Gemini inference or accuracy evaluation is claimed by unit tests with mocks.

## Setup

From the repo root:

```sh
python -m pip install -r ai/requirements.txt
python -m pytest -q ai/tests
```

For live Gemini calls, configure `GEMINI_API_KEY` securely and `DOCFLOW_LLM_MODEL=gemini-3.5-flash-lite` in the process environment. No local LLM/Ollama is needed. The hosted provider must be approved for document privacy and costs before real business documents are sent.

M3 (Backend) should approve the proposed contract before relying on the header, warning and outcome fields.
