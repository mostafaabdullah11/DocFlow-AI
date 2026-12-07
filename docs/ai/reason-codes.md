# Contract v2 Reason Codes (closed list)

**Owner:** M2. **Consumers:** M3 (stores them), M4 (shows them next to each field). Source of truth: `REASON_CODES` in `ai/schemas.py`. The test `ai/tests/test_extraction_v2.py::test_every_reason_is_in_the_closed_list` fails if the pipeline emits a code that is not in this list.

Every field in `extraction.fields` (and every row in `extraction.line_evidence`) carries `reasons: [code, ...]`. Codes are stable identifiers: the UI translates them; it should not parse them. A field without a value has exactly `["MISSING"]`. A value that could not be located on the page has `NO_EVIDENCE` and `evidence: []`. Evidence is never invented.

## How the value was selected

| Code | Meaning |
|---|---|
| `RULE_SELECTED` | The rule extractor's value was kept (the ranker was off, had no candidate, or agreed). |
| `RANKER_SELECTED` | The layout ranker filled a value the rules did not find (probability ≥ 0.50; v1 score capped at 0.75). |
| `RULE_RANKER_AGREE` | Rules and ranker chose the same printed value. |
| `RANKER_DISAGREES` | The ranker preferred another value, but not by the tuned margin, or the rule value is arithmetic-verified, so the rule value was kept. Review it. |
| `RANKER_OVERRIDE` | The ranker replaced an unverified rule value. This happens only when p(top) − p(rule) ≥ margin (tuned on dev), the value is single-source, and there is no open conflict. A `RANKER_OVERRIDE:<field>` warning is also added. |
| `LLM_SUGGESTED` | The value came from Gemini (Hybrid / Gemini-only modes only). |
| `SOURCES_AGREE` | Rules and Gemini agreed. |
| `FIELD_CONFLICT` | Rules and Gemini disagreed and the conflict is open. |
| `CONFLICT_RESOLVED` | A conflict was resolved by arithmetic or evidence. |
| `CALIBRATED` | `confidence` is the isotonic-calibrated value of `raw_confidence` (profile `rules+ranker+calibration`). When the value also has `ARITHMETIC_MISMATCH`, `OCR_WORD_CONF_LOW`, an open conflict, or comes from OCR on a page with a missing language model, the calibrated value is capped at `raw_confidence`. |

## Label evidence

| Code | Meaning |
|---|---|
| `LABEL_MATCH_NUMBER`, `_DATE`, `_SUPPLIER`, `_CURRENCY`, `_SUBTOTAL`, `_TAX`, `_DISCOUNT`, `_TOTAL`, `_PO_REFERENCE` | A label for this field (English or Arabic lexicon) is on the same line before the value. |
| `LABEL_MATCH_AR` | The matching label is Arabic. |
| `LABEL_ABOVE` | The label is directly above the value (column / stacked layouts). |
| `COMPETING_LABEL` | The nearest label belongs to another field or is a distractor (Due Date, Customer, Tax ID). This weighs against the candidate. |
| `NO_LABEL` | No label near the value. The choice rests on position and pattern only. |

## Layout and value pattern

| Code | Meaning |
|---|---|
| `POSITION_PRIOR` | Typical position on the page (e.g. the number near the top, the total lowest and rightmost). |
| `FONT_SIZE` | Larger than the page's median font (text PDFs). |
| `RTL_LAYOUT` | The value is on a right-to-left (Arabic) line; direction features were used. |
| `PATTERN_MATCH` | The value has the expected shape (identifier with digits, ISO currency code, PO prefix, ...). |
| `LEGAL_SUFFIX` | The supplier candidate ends with a legal form (LLC, Co., ش.م.م, ...). |
| `AMOUNT_RANK` | The amount's rank among the page's amounts fits the field (the total is the largest). |
| `TAX_RATE_MATCH` | The tax amount is a known rate (14%, 15%, 5%, 10%) of a subtotal candidate. |
| `DATE_ORDER` | Ordering among the dates on the page fits the field (the invoice date is the first). |
| `CURRENCY_NEAR_AMOUNT` | The currency marker sits next to an amount. |
| `MULTIPLE_CANDIDATES` | Several printed values competed. The runner-up probability is close. |
| `VALUE_NORMALIZED_DIGITS` | The printed text uses Arabic-Indic digits. The value was converted to ASCII digits. |

## Arithmetic

| Code | Meaning |
|---|---|
| `ARITHMETIC_CONSISTENT` | subtotal + tax − discount = total (± 0.01), or the rows sum to the subtotal. |
| `ARITHMETIC_MISMATCH` | The amounts on the document do not add up. Review all amounts. |
| `ROW_ARITHMETIC_OK` | Row: quantity × unit price = line total. |
| `ROW_ARITHMETIC_MISMATCH` | Row: the product does not match the line total. |
| `TABLE_COLUMNS` | Row read by the column-header table reader (Arabic / bilingual tables). |

## Reading source

| Code | Meaning |
|---|---|
| `TEXT_LAYER` | Read from the PDF text layer (no OCR). |
| `OCR_WORD_CONF_HIGH` | OCR read the value with high word confidence. |
| `OCR_WORD_CONF_LOW` | OCR word confidence was low (`OCR_UNCERTAIN` / `OCR_WEAK`). Check the value. |

## Absence

| Code | Meaning |
|---|---|
| `NO_EVIDENCE` | A value exists but its position could not be found on the page (e.g. it came from Gemini). The value has `evidence: []`. |
| `MISSING` | No value. It is the only reason in the list. |

## Ranker explanations

For ranker values, reasons are derived from the features that were active for the chosen candidate (`ai/ranker.py`, `FEATURE_REASONS`, `reasons_from`). Features with value 0 never produce a reason, so a code is never shown for something that was absent.
