# Hybrid extraction: rules + live Gemini

> **Opt-in.** Since the AI-01 remediation (2026-11-30) the default mode is **Rules only**. Gemini is used only with explicit authorization (`DOCFLOW_ENABLE_LLM=1` or an injected model); see [Modes](#modes). No `ai` module loads `.env` on import.

How DocFlow AI combines regular-expression rules with the Gemini API on the same document text, how the two are merged, and how to run, test and evaluate it. The backend-facing contract is in [extraction-contract.md](extraction-contract.md).

## Why both

| | Rules (regex) | Gemini |
|---|---|---|
| Cost / latency | free, milliseconds | per-token cost, seconds |
| Deterministic | yes | no (temperature 0, still not identical across calls) |
| Offline | yes | no |
| Unusual labels and layouts | misses anything the patterns do not name | often reads them |
| Noisy text | brittle (glued punctuation, stray characters) | usually robust |
| Can invent values | no | yes, which is why every value needs verbatim evidence |

Neither is trusted blindly. The rules are anchored to labels; Gemini is checked against the text. Where they agree the result is stronger; where they differ the difference is made visible.

## Pipeline

```text
PDF / image -> text extraction / OCR (word confidence for OCR pages)
                          |
          +---------------+----------------+
          v                                v
   REGEX + RULES (always, unless        GEMINI (always in HYBRID, one call:
   GEMINI_ONLY)                         header + line items)
          |                                |
          +---------------+----------------+
                          v
                    HYBRID MERGE (ai/hybrid_merge.py)
                          v
        conflict settling: amounts, OCR confidence
                          v
        financial validation (ai/arithmetic.py)
                          v
        field confidence + review flags (ai/confidence.py)
                          v
                    final JSON (ai/pipeline.py)
```

## Modes

| Mode | Rules | Gemini | Notes |
|---|---|---|---|
| `RULES_ONLY` | yes | never contacted | **the default**; deterministic, offline |
| `GEMINI_ONLY` | not run | yes | no rule value fills a Gemini field; still grounded, schema-checked and arithmetic-checked; for fair benchmarking |
| `HYBRID` | yes | yes | both **always** run when Hybrid is enabled, even when the rules found everything |

Selection order: explicit `mode` argument; an injected `llm` implies `HYBRID`; without `DOCFLOW_ENABLE_LLM=1` → `RULES_ONLY`; then `DOCFLOW_EXTRACTION_MODE`; then `HYBRID`.

**Authorization.** A Gemini client is built only when `DOCFLOW_ENABLE_LLM=1` (exactly `1`) or a model is injected through `llm=`. A request for `hybrid` / `gemini_only` without it sends nothing: `LLM_NOT_AUTHORIZED`, `gemini.executed = false`, execution `HYBRID_DEGRADED` (Hybrid) or `NOT_EXECUTED` (Gemini only). The live evaluation CLIs (`python -m ai.batch_evaluation --mode hybrid`, `python ai-eval/evaluate.py --mode hybrid`) read `<project>/.env` (or `--env-file`) only after a live mode was chosen on the command line, and inject the model they build.

## Merge decision rules

Applied per header field and per line-item row. A Gemini value is first checked: its evidence must be a verbatim span of the document text and must support the value, and the evidence must not be labelled as the wrong kind of field (a due date offered as the issue date, a "Bill To" party offered as the supplier, a "Total Quantity" offered as the total amount, a customer reference offered as the invoice number). The value is judged without its own text, so a supplier called "Customer Care Supplies" is not rejected for containing "customer".

| Case | Result |
|---|---|
| **A.** both agree (after normalization) | value kept, `BOTH_AGREE` |
| **B.** rules only | rules value kept, `RULES_ONLY`; Gemini did not confirm it |
| **C.** Gemini only, grounded | used, `GEMINI_ONLY` |
| **D.** both present, differ | never a silent choice: (1) a value whose own label is wrong loses; (2) amounts: the combination that makes `subtotal - discount + tax = total` and the row sum hold wins, if it is unique and clean; (3) rows: the row where `quantity x unit_price = line_total` holds wins; (4) text fields: the value whose OCR words are all read confidently wins, if the other contains a word the engine was unsure of; (5) otherwise the rules value is kept, `FIELD_CONFLICT`, review required |
| **E.** both missing | stays missing, `MISSING` warning |
| **F.** Gemini fails | rules result returned, `HYBRID_DEGRADED`, never reported as completed |

Line items are merged row by row (matched by evidence, description or amounts), ordered by where they appear in the document, never duplicated, and a Gemini-only row is added only if its evidence is verbatim in the text and contains each of its numbers.

Both sources are normalized the same way before comparison (amounts, dates, delimiter noise on descriptions), because both read the same text. Gemini, for example, copies an OCR artefact such as `Power Adapter,` verbatim, and that is not a disagreement.

## Confidence

Scores are **heuristic ranking signals, not calibrated probabilities** and have not been validated against real-world error rates. The table is in the contract. The signals used are: rules/Gemini agreement, label specificity (rules alone: 0.85 specific, 0.70 generic, 0.55 unlabelled), amount relations that confirm a money value, row arithmetic, grounding, resolved or unresolved conflicts, contradicting amounts (cap 0.40), and OCR.

OCR handling:

* Two sources agreeing on OCR text is **not independent** evidence: both read the same characters. Agreement on OCR text is capped at 0.80.
* When Tesseract's per-word confidence is available, a field containing a word below 70/100 is capped at 0.40, gets `OCR_UNCERTAIN:<key>` and sets `review_required`. Words that cannot be located on the page (normalized dates, rewritten amounts) are not judged: nothing is inferred about them.
* Free text (supplier, number, description) has no arithmetic or format check, so the engine's confidence is its only evidence. It is judged **where the value was read** (its words as one run in reading order), so the same word read well elsewhere on the page cannot vouch for a misread. A weakest word of 70–85 caps the value at 0.70 (`OCR_WEAK:<key>`, review). The 85 boundary was measured on the stress set ([evaluation.md](evaluation.md#stress-evaluation-and-confidence)).
* Gemini cannot repair a character the OCR misread, because it receives the same text.

## Configuration

Set in the process environment, or in a local `.env` (never committed) that only the live CLIs and opt-in live tests read explicitly. Nothing below contains a secret except the key itself.

| Variable | Purpose | Default |
|---|---|---|
| `GEMINI_API_KEY` | API key (secret, environment or `.env` only) | required for Gemini |
| `DOCFLOW_LLM_MODEL` | Gemini model id | required for Gemini |
| `DOCFLOW_LLM_PROVIDER` | provider | `gemini` |
| `DOCFLOW_ENABLE_LLM` | `1` authorizes Gemini; anything else keeps it off | unset (off) |
| `DOCFLOW_EXTRACTION_MODE` | `rules_only`, `gemini_only`, `hybrid` (only with the opt-in) | `hybrid` once authorized |
| `DOCFLOW_LLM_THINKING_LEVEL` | `LOW`/`MEDIUM`/`HIGH`; only if the model supports it | unset |
| `DOCFLOW_LLM_MAX_ATTEMPTS` | attempts per document, including retries | `3` |
| `DOCFLOW_LLM_RETRY_BASE_SECONDS` | first backoff delay (doubles, capped at 20 s) | `2` |
| `DOCFLOW_LLM_CALL_BUDGET` | hard stop after this many attempts | unset |
| `DOCFLOW_LLM_USAGE_LOG` | JSONL ledger of every attempt (no text, no key) | unset |
| `DOCFLOW_LLM_CIRCUIT_THRESHOLD` / `_COOLDOWN_SECONDS` | pause requests after N failed documents (0 disables) | `2` / `120` |

### Choosing a model, free and paid use

The model is whatever `DOCFLOW_LLM_MODEL` says; the code never switches it. Measured here (one project key, synthetic documents):

* `gemini-3.5-flash-lite`: 31 successful requests, about 2.9 s on average (1.6 s to 21 s), about 500 input and 490 output tokens per document, no thinking tokens reported.
* `gemini-3.8-flash` (configured in this project's `.env`): the first six generation attempts failed (five availability errors, 504 / timeout / 503, and one rejected setting); a later single request succeeded after 35.7 s with 393 thinking tokens. One observation, so no firm conclusion, but availability was poor, it was slow, and it costs more per token.

Price list at the time of writing (paid tier, USD per 1M tokens, source: <https://ai.google.dev/gemini-api/docs/pricing>): flash-lite 0.30 input / 2.50 output (including thinking); 3.8-flash 0.75 / 3.75 until 2026-12-31, then 1.50 / 7.50. Both list a free tier with lower rate limits; whether usage is free depends on your account's tier, which this code cannot see. The cost printed by the evaluation is an **estimate from token counts and the prices you pass in, not the billed amount**; the code never guesses a price.

## Running things (Windows PowerShell)

```powershell
# unit tests: mocked Gemini, no network, no key needed
python -m pytest -q ai\tests

# opt-in live tests: real API calls (3 attempts); the model can be overridden for one run
$env:DOCFLOW_LIVE_TESTS = "1"
$env:DOCFLOW_LIVE_MODEL_OVERRIDE = "gemini-3.5-flash-lite"
python -m pytest -q ai\tests\test_live_gemini.py
Remove-Item Env:DOCFLOW_LIVE_TESTS

# evaluation over the 15 synthetic documents
python -m ai.batch_evaluation                                   # rules only (offline)
$env:DOCFLOW_LLM_MODEL = "gemini-3.5-flash-lite"                # this shell only
python -m ai.batch_evaluation --mode hybrid `
    --cache ai-eval\reports\gemini_replay_cache.json `
    --usage-log ai-eval\reports\gemini_usage_ledger.jsonl --call-budget 40 `
    --price-input-per-million 0.30 --price-output-per-million 2.50 `
    --report ai-eval\reports\hybrid_15.json
python -m ai.batch_evaluation --mode gemini_only --cache ai-eval\reports\gemini_replay_cache.json
```

The replay cache sends each document to Gemini once and reuses the response, so `hybrid` then `gemini_only` is a paired comparison on identical Gemini output and costs one request per document. Replayed responses are reported as `cached` with zero live attempts. The cache is an evaluation tool only; production never uses it.

## Tests that protect the design

Normal test runs cannot reach the live API: `ai/tests/conftest.py` disables the LLM flag, removes the key and model from the environment, and refuses outbound sockets for every test. Mutation checks confirmed that tests fail if Hybrid skips Gemini when the rules are complete, skips the rules, lets `RULES_ONLY` call Gemini, lets `GEMINI_ONLY` use rule values, or reports a degraded run as completed.

## Known limitations

* The 15 evaluation documents are synthetic and the fixes were developed while looking at them; perfect scores there say nothing about real documents.
* Gemini and the rules read the same OCR text. A character the OCR misread is read identically by both; agreement then hides the error. Only OCR confidence, and then only when the engine itself was unsure, can flag it.
* The OCR-uncertainty review flag is noisy on heavily degraded scans: it flagged most correct results in the stress sample, as well as some wrong ones.
* One Gemini request per document is limited to 24,000 characters of text; longer documents degrade to rules.
* Latency in Hybrid mode is dominated by the Gemini request (seconds). Documents are processed one at a time.
* Cost estimates use list prices at the time of writing and ignore free-tier allowances and discounts.
