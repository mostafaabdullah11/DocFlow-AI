# AI Known Limitations (AI-01 and AI-02)

**Owner:** M2 (AI/OCR). Measured behavior is in [evaluation.md](evaluation.md); the processing sequence is in [diagrams/ai-sequence.png](diagrams/ai-sequence.png) (source: [diagrams/ai-sequence.mmd](diagrams/ai-sequence.mmd)).

Each entry says what happens and how the result shows it. The rule throughout: **when something cannot be read reliably, the value stays `null` or is flagged. It is never guessed.**

## Scope

| Supported | Not supported |
|---|---|
| Printed English, Arabic and bilingual invoices and purchase orders (Arabic: text-layer PDFs; Arabic scans only once `ara` is installed) | Handwriting; languages other than English/Arabic; receipts and quotations as extraction targets (credit-note references: `ai/intelligence/po_events.py`) |
| PDF (text layer and/or scanned pages), JPG/JPEG, PNG | TIFF, HEIC, GIF, WebP, DOCX, e-invoice XML; password-protected PDFs |
| Up to 10 MB and 10 PDF pages (configurable) | Larger files are rejected (`FILE_TOO_LARGE`, `TOO_MANY_PAGES`) |
| One document per file, one item table per document | Several invoices in one PDF; several item tables (only the first is read) |

The caller declares `INVOICE` or `PO`. The AI never classifies the document. In Hybrid mode a disagreement from Gemini is only reported (`DOCUMENT_TYPE_MISMATCH`).

## Documents and text recognition

| Situation | Behavior |
|---|---|
| **Searchable PDF** | Text layer read per page; no OCR. Fastest and most accurate (15/15 fully correct in the evaluation). |
| **Scanned PDF** | Each page rendered at 200 dpi, preprocessed and OCR'd. Values from OCR text are capped at confidence 0.80 unless an amount relation confirms them. |
| **Mixed PDF** | Per page: text layer where it has ≥ 20 characters, OCR otherwise. `extraction.document.text_source = MIXED`. A page with a short text layer (a stamp, a page number) is OCR'd. |
| **Multi-page** | All pages are read in order. Repeated headers and table headings on later pages are recognized. A table that continues on the next page *without* a repeated heading is still read. |
| **JPG / PNG** | OCR of the whole image. Content is checked against the extension (`FORMAT_MISMATCH` otherwise). |
| **Low-quality images** (low resolution, blur, noise, heavy JPEG compression) | OCR misreads digits and letters. In the evaluation, 4 values on 2 degraded JPGs were wrong. All were flagged (incomplete row, wrapped description, OCR uncertainty), so no wrong result was an unflagged SUCCESS. Expect more errors on real phone photos than on the synthetic set. |
| **Tilt (skew)** | Tilts of 1.8–6° are levelled before OCR (projection-profile deskew). Smaller tilts are left to Tesseract: re-rotating a noisy scan by ~1° was measured to cost more than it gains. Above 6° the page is treated as rotated and left alone. |
| **Rotation** | **90°/180° rotated pages are not corrected** (no orientation detection). |
| **Uneven lighting / shadows** | Moderately handled by Otsu after a median filter. CLAHE and adaptive thresholding were measured and made results *worse*, so they are not used. Strong shadows and phone-camera perspective distortion are not corrected. |
| **OCR unavailable / timeout** | Image: `FAILED`, `UNREADABLE_DOCUMENT:OCR_UNAVAILABLE` / `OCR_TIMEOUT`. PDF page: that page is skipped, `OCR_PAGE_FAILED:<page>:<code>`, outcome `PARTIAL`. Tesseract gets 30 s per page (`DOCFLOW_OCR_TIMEOUT_SECONDS`). |
| **No text at all** (blank page, a photo) | `FAILED`, `UNREADABLE_DOCUMENT:NO_TEXT_FOUND`. |

## Field extraction

| Situation | Behavior |
|---|---|
| **Missing field** | `null` plus `MISSING:header.<field>`. Core fields (number, supplier, date, currency, total) missing → `PARTIAL`, review required. Tax, discount and subtotal are optional and never assumed to be zero. |
| **Label not in the vocabulary** (e.g. "Settlement due") | Rules do not find the value. In Hybrid mode Gemini may (with verbatim evidence, score 0.65). In Rules-only mode the field is missing. |
| **Generic labels** ("Date:", "Total:", "From:") | Accepted, but scored 0.70 (below the Backend's 0.8 warning threshold) unless an amount relation confirms the value. |
| **Conflicting values** (e.g. `Total: 11.40` and `Total: 99.00`) | Never silently resolved. A more specific label wins (`FIELD_CONFLICT_RESOLVED:…:LABEL_SPECIFICITY`, score 0.60). Otherwise the amount relations may decide (`…:ARITHMETIC`). Otherwise `FIELD_CONFLICT`, score 0.40, `PARTIAL`, review. Repeated identical values are not a conflict. |
| **Dates** | Numeric dates are read **day-first** (03/11/2026 = 3 November). A US-style date that is invalid day-first (11/25/2026) falls back to month-first. An ambiguous US date (03/11/2026 meaning March 11) **will be read wrongly and is not flagged**. |
| **Currency** | From a currency label, or else from an uppercase ISO code in the text (22 known codes). Symbols (`$`, `€`, `£`) are not mapped to codes, because `$` is ambiguous. Two different bare codes → `FIELD_CONFLICT`. |
| **Amounts** | Decimal strings, two decimals. US (`1,234.50`), European (`1.234,50`) and space-grouped formats. Note: `1,500` and `1.500` are read as one thousand five hundred. Negative amounts and credit notes are not supported. |
| **Charges without a schema field** (shipping, rounding, deposit) | Not extracted. If they make the total differ from subtotal − discount + tax, the result carries `HEADER_TOTAL_MISMATCH` and is reviewed. |
| **Two columns on one OCR line** | OCR collapses a column gap to one space (`Supplier: Acme Parts Due Date: 03/11/2026`). A *known* header label followed by `:` after a complete `label: value` pair starts a new field, so the supplier stops before `Due Date`. An unknown label in that position (`Attn:`, `Ref. Contact:`) is not recognized and stays part of the value. |
| **Supplier vs. buyer** | Supplier labels (Supplier, Vendor, Seller, From, …) are required. A letterhead company name without a label is not recognized as the supplier. |

## Line items and tables

| Situation | Behavior |
|---|---|
| **Column order** | Taken from the table heading: description-first, quantity-first, price-before-quantity, with or without item-code / line-number columns. One OCR-damaged column name (`oty` for `Qty`) is recovered. A heading that is not recognized at all means **no rows** (`LINE_ITEMS_NOT_FOUND`). |
| **Missing cells** | The row is kept. Values are placed by position (right-most value → right-most column) and format (integer → quantity, `12.50` → money). The missing cells stay `null`. Flags: `LINE_ITEM_INCOMPLETE:<n>`, `MISSING:items.<i>.<field>`. Scores of the inferred cells are 0.60. Outcome `PARTIAL`. |
| **Ambiguous placement** | If two placements fit equally, the right-aligned one is used and the row is flagged `LINE_ITEM_AMBIGUOUS_COLUMNS:<n>` (score 0.50). |
| **Wrapped descriptions** | Text-only lines are joined to the row they belong to. The table's alignment is detected (numbers on the first or on the last line of a cell). Joined rows are flagged `LINE_ITEM_WRAPPED_DESCRIPTION:<n>` (description score 0.70). **A stray text line inside the table (a section title such as "Hardware") is joined to a neighboring row** and must be caught in review. Cells whose numbers sit on a middle line are joined imperfectly. |
| **Unreadable cell** (`io` for `10`, a lone lower-case `a` for a blurred `2`) | The value stays `null` (it is **not** derived from line total ÷ unit price), the junk is removed from the description, `LINE_ITEM_UNREADABLE_CELL:<n>:<field>`, review. |
| **Unreadable line inside the table** (a wrapped cell OCR could not read, e.g. `500m)`) | The line cannot be attached safely, so it is dropped, and the descriptions of the rows above and below are capped at 0.70 with `LINE_ITEM_UNREAD_NEIGHBOUR:<n>` (review): either may be missing its second line. Lines of pure scan noise (`; . _`) flag nothing. |
| **Wrong row arithmetic** | `LINE_ITEM_CALCULATION_MISMATCH:<n>`, scores capped at 0.40, `PARTIAL`. |
| **Rows with quantity ≤ 0 or negative amounts** | Not returned. `LINE_ITEM_SKIPPED:<reason>`, `PARTIAL`. |
| **Item codes** | When the heading has a code / `#` column, the code is dropped from the description (the schema has no code field). Without such a column, a code stays part of the description. |
| **Units of measure** (pcs, kg) in their own column | Not modeled. The unit becomes part of the description. |
| **Description punctuation** | Edge punctuation is removed (`Power Adapter.` → `Power Adapter`), so a trailing `Ltd.` loses its period. |
| **Complex tables** | Merged cells, nested tables, tables in two columns side by side, rotated tables and tables drawn only as images inside a text PDF are not supported. |

## Gemini (Hybrid / Gemini-only)

* **Off by default.** Used only with `DOCFLOW_ENABLE_LLM=1` or an injected model. Without that, nothing is sent (`LLM_NOT_AUTHORIZED`). Provider terms, data retention and cost must be approved (M3/M5) before real business documents are sent.
* **Not re-measured live.** No live Gemini call was authorized for the remediation or its follow-up. Live Hybrid numbers in `ai-eval/README.md` predate both and must not be quoted for the current code. Mocked tests (real Gemini adapter, fake SDK, real pipeline) prove the failure handling and merge rules, not Gemini's accuracy.
* **Untrusted output.** Every Gemini value must be found verbatim in the document text (`LLM_UNGROUNDED` otherwise), must not come from a distractor label (`LLM_WRONG_LABEL`), and never silently overrides the rules (`FIELD_CONFLICT`). Grounding proves the value is *in* the document, not that it is the *right* field.
* **Failure.** Timeouts, 429/5xx, invalid JSON, budget exhaustion and the circuit breaker all degrade to the rules result (`HYBRID_DEGRADED`, `GEMINI_UNAVAILABLE` review reason). Worst case is several minutes per document (3 attempts × 90 s). Call it off the request thread.
* Text is truncated at 24,000 characters for Gemini; longer documents fall back to rules.
* Gemini receives recognized text, not the image. It cannot repair an OCR misread that the text does not contain.

## Confidence

* Scores are **heuristic ranking signals, not calibrated probabilities**. They were checked on the 21 synthetic documents and on 105 degraded copies of them (the stress set, [evaluation.md](evaluation.md#stress-evaluation-and-confidence)). Both are synthetic and in-distribution.
* **Free text read confidently but wrongly is the remaining blind spot.** A supplier name or description that OCR misreads *with high engine confidence* (`Vaive` for `Valve`, `pes` for `pcs`) has no arithmetic or format check and can still score 0.80. Free text with engine confidence 70–85 is capped at 0.70 (`OCR_WEAK`), below 70 at 0.40 (`OCR_UNCERTAIN`); above 85 nothing distinguishes a misread from a correct read. Upper/lower-case errors (`cordless` for `Cordless`) are counted as wrong by the evaluation and are not detected.
* The AI raises `review_required` for scores below 0.50. The Backend's draft validation warns below 0.80. The two thresholds have different purposes; see [extraction-contract.md](extraction-contract.md#confidence).

## Evaluation

* All 21 documents are **synthetic** and were seen during development. No real, held-out invoices exist in the repository. Accuracy on real documents is **unknown**.
* OCR results vary slightly between Tesseract versions (the project's Docker image uses 5.5.0; measurements here used 5.5.3).

## AI-02 (contract v2, intelligence) limitations

Measured numbers: [../research/ai-evaluation-report.md](../research/ai-evaluation-report.md).

| Area | Limitation |
|---|---|
| **Arabic scans** | Arabic OCR needs the system `ara` model, which the images do not have yet (`tesseract-ocr-ara`, owned by M5). Without it, Arabic scans are read with `eng`, get `OCR_LANGUAGE_MISSING:ara` (blocks SUCCESS, review `INCOMPLETE_TEXT`), and the ranker does not fill the supplier name from them. Held-out Arabic accuracy: 60.9% without `ara`, and 79.7% with `ara` before the AI-02-C fix (protocol §5 re-run, `ai-eval/results/final_with_ara/`); the ≥ 85% gate was not met. **After the AI-02-C fix (2026-12-12)** the pipeline reads Arabic pages with a pinned standard `ara`, the numeral model `arnum` and measured corrections ([arabic.md](arabic.md)). Header accuracy on Arabic and bilingual scans: train 79.6%, dev 70.2% (Arabic-only dev scans 72.8%), measured on train/dev and a development pool only. The held-out result of the fixed pipeline is **pending independent verification**. Remaining weak points: small currency markers (`ج.م`, `د.إ`) are often unreadable; `0`/`O` in document numbers (`INVO7225`) gets low confidence, so the value is left for review; short Arabic-Indic day numbers in written dates are misread; and the numeral model sometimes reads table rules or Latin prefixes as digits. |
| **Synthetic data only** | D1, D2, D4–D10 are generated by M2's code. D3 (hand-made team documents) does not exist yet. Real-world accuracy is unknown. |
| **Ranker** | Logistic model over hand-built features, trained on 5 templates. It can pick a wrong candidate of the right type (a year `2026` as a number, `2026-01-20` instead of `2026-12-20` on a bilingual PDF). It never overrides a verified or conflicting rules value. |
| **Calibration** | Isotonic curves fitted on 2 dev templates (96 documents). Text-family calibration is coarse (ECE 0.108 on 38 values). |
| **Rows on raster documents** | The layout table reader improves text PDFs (rows F1 18% → 97%) but not rasters (21.9% either way). |
| **Copilot** | Intent accuracy on M2's frozen `test_fresh` set is 93.3% with the read-only rule (91.1% before it; the gain is not independent evidence, see [copilot.md](copilot.md)). The official gate set (independent, M4/M6) does not exist, so RQ8 is **not verified**. Write requests (approve, cancel, modify, delete, pay …, EN and AR) are refused by a structural rule (`action_request`). Its coverage of real phrasing is untested beyond the 45 + 39 hand-written test cases. Answer and citation correctness depend on M3's query functions. |
| **Anomalies (RQ4)** | Measured on synthetic company histories generated by M2: overall F1 0.933, clean-invoice FPR 1.95% (test companies). A1 (amount outlier) has precision 0.53: legitimate large orders and short early histories raise alarms. Recall 1.0 partly reflects that the generator and the detector were written by the same team. |
| **Synthetic renderer** | Text-layer quality on the D2 text PDFs is the same under the committed OFL font (`v2`) and Arial (`legacy`): 178/180 header values, 78/88 row descriptions. `d2_33` (bilingual, frozen with Arial) has Arabic item descriptions glued to their unit price in visual order in the text layer. It ends PARTIAL with `INCOMPLETE_LINE_ITEM`: flagged, not silently wrong. |
| **Forecasting** | The selection rule (margin 0.30, tuned on D7 dev) is never worse than last value on the 30 test series, but it keeps last value on 28 of them. A fixed 3-month average had a lower mean error on test (5.44 vs 6.86); this was not acted on because it was observed on test. |
| **Semantic matching** | Concept-lexicon embedder (41 concepts). Items outside the lexicon match only through amounts and anchors. No multilingual neural model is installed; the ONNX path is untested. |
| **Mail** | Trained on 212 synthetic messages. Attachments are listed, not opened. Embedded instructions are flagged, never followed. |

## Not in AI scope (owned elsewhere)

Upload limits enforcement at the API, authentication, storage, duplicate detection, three-way matching, approval and the database schema belong to Backend (M3) and Database (M1). The AI module never accesses PostgreSQL.
