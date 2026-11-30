# Backend handoff samples

Real request/response pairs produced by `python ai-eval/make_samples.py`. Each `response` is exactly `process_document(...).model_dump(mode="json")`. Nothing was edited by hand. `ai/tests/test_backend_handoff.py` checks that every file is a valid `ExtractionResult` and that the text-layer samples still equal the pipeline's output (timings excluded).

| File | Input | Shows |
|---|---|---|
| `invoice_pdf_success.json` | searchable PDF invoice with distractors | `SUCCESS`, Rules only, evidence-based scores |
| `po_pdf_success.json` | searchable PDF purchase order | `SUCCESS`, discount, delivery-date distractor ignored |
| `invoice_scanned_ocr.json` | image-only PDF | OCR path, `text_source: OCR` |
| `invoice_image_partial.json` | degraded JPG | `PARTIAL`, incomplete row, review required |
| `invoice_hybrid_mocked_gemini.json` | searchable PDF, **mocked** Gemini (no API call) | `HYBRID_COMPLETED`, `BOTH_AGREE` |
| `failed_corrupt_image.json` | truncated PNG upload | `FAILED`, `UNREADABLE_DOCUMENT:CORRUPT_FILE`, no exception |

The documents are synthetic evaluation fixtures from `ai-eval/documents`.
