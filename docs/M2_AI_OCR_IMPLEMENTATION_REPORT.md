# M2 (AI/OCR) Implementation Report: AI-02-A … AI-02-S

**Author:** M2 (AI/OCR). **Date:** 2026-12-07 (final execution pass; previous pass 2026-12-06). **Scope:** every M2 task of the UGRF final assignments (`docs/UGRF_FINAL_TASK_ASSIGNMENTS.md`, sections 7.2, 7.3, 10.x) and of the integrated M2 AI/OCR task file (AI-02-A … S).

* **Offline.** Everything runs offline. No paid or external API was called, and Gemini stays off by default: the 3 live-Gemini tests are skipped.
* **No Git.** No Git or GitHub operation of any kind was performed. All changes are ordinary local files in the working tree, and committing them is left to the repository owner.
* **Where the numbers come from.** Every number here comes from commands run on 2026-12-06 and 2026-12-07 on the development machine (Windows 11, Python 3.13 venv, Tesseract 5.5.3 with `eng` + `osd` only). Full results are in [research/ai-evaluation-report.md](research/ai-evaluation-report.md) and `ai-eval/results/final/`.

---

## 0. FINAL M2 HANDOFF

| | |
|---|---|
| **Verified completion** | **32 of 41 acceptance criteria PASS (78%).** The other 9: 4 BLOCKED and 5 NOT VERIFIED, all waiting on other members (section 1). **M2-owned criteria: 32 of 32 PASS (100%).** No criterion is FAIL. |
| **Ready for integration?** | **Yes, as a library.** The extraction contract v2, intelligence functions and models are stable, tested (AI 1171 passed, 0 failed), offline and backward compatible; the regenerated v1/v2 samples are unchanged apart from timing fields. The backend adapter passes 359 backend tests and a live smoke run. **Not ready for final acceptance:** the Arabic-scan gate, the official copilot gate, D3 and the user study need other members (section 6). |
| **Biggest blocker** | Tesseract `ara` is not installed (M5). 69 of 76 remaining extraction errors and 3 criteria depend on it. Fix: one line in `backend/Dockerfile` (`tesseract-ocr-ara`), then re-run `python ai-eval/evaluate_final.py`. No code change is needed. |
| **What changed in this pass (2026-12-07)** | **A.** D4 company histories, 3 × 18 months: 1,149 clean invoices, 168 anomalies. RQ4 F1 0.933, clean FPR 1.95%. **B.** Committed OFL Arabic font plus pre-shaping. The renderer is byte-deterministic and needs no system font; the frozen sets are reproduced 70/70. **C.** Both Mermaid diagrams exported to PNG and checked against the code. **D.** Ranker path 36–42% faster, outputs byte-identical. **E.** Copilot refuses write/action requests in EN and AR, with 0 false refusals on D8. **F.** Three line-item reader fixes; `d2_38` and two bilingual summary leaks are fixed. Details in section 3.0. |
| **Hand-offs** | **M5:** `ara`, CI gate. **M3:** contract v2, copilot query functions. **M1:** columns. **M4:** evidence UI, half of D8. **M6:** half of D8, user study, reproduction, leakage. **All:** D3. Details in section 7. |

---

## 1. Acceptance criteria: requirement-by-requirement

Status: **PASS** (measured and met) · **FAIL** (measured or checked, not met) · **BLOCKED** (cannot be done here: missing environment or other members' input) · **NOT VERIFIED** (not measurable yet).

### 1.1 Research gates (section 7.2)

| # | Criterion | Measured | Status |
|---|---|---|---|
| 1 | RQ1 English held-out header accuracy ≥ 95% | 97.0% [93.8, 100] (rules 65.1%) | **PASS** |
| 2 | RQ1 Arabic held-out ≥ 85% | 60.9% [33.3, 90.3]; Arabic text PDFs 100%; scans fail without `ara` | **BLOCKED** (M5: `ara`) |
| 3 | RQ1 no regression on D0 (header 100%, row F1 ≥ 94.4%) | `d0_gate.py`: header 100%, rows 94.4%, 0 confident errors | **PASS** |
| 4 | RQ2 ECE ≤ 0.05, high-confidence error rate ≤ 1% | ECE 0.035; 0 / 260 values ≥ 0.80 wrong | **PASS** |
| 5 | RQ3 evidence ≥ 98%, IoU ≥ 0.5 for ≥ 90% | evidence 100%; IoU ≥ 0.5 95.2% [93.3, 97.0] | **PASS** |
| 6 | RQ3 user study executed (n ≥ 6) | not run; protocol written | **NOT VERIFIED** (M6) |
| 7 | RQ4 F1 ≥ 0.80, FPR ≤ 5% | D4 company histories, test companies C2 + C3 (820 clean invoices, 112 anomalies): overall F1 **0.933**, recall 1.0, clean FPR **1.95%** [1.2, 3.2]; 0/62 near-miss alarms. Scenario set: P = R = 1.0 | **PASS** |
| 8 | RQ5 recall ≥ 0.90, precision ≥ 0.90, above baseline | recall 0.990, precision 1.0 (baseline recall 0.248) | **PASS** |
| 9 | RQ6 top-1 ≥ 90%, top-3 ≥ 98% | 98.9%, 100% | **PASS** |
| 10 | RQ7 selected method never worse than baseline, per series type | 0 / 30 series and 0 / 6 types worse (first run 5 / 30) | **PASS** |
| 11 | RQ8 intent ≥ 90% (EN, AR ≥ 85%) on the **held-out** set | Independent set not delivered (`official_gate: PENDING`). Evidence: M2's frozen `test_fresh` 93.3% (EN 93.3, AR 93.3; 91.1% before the read-only rule, so the gain is not independent) | **NOT VERIFIED** (M4/M6) |
| 12 | RQ8 answer correctness ≥ 90%, 100% citations, 0 leakage | needs M3's query functions and M6's tests | **NOT VERIFIED** (M3/M6) |
| 13 | RQ10 mail macro-F1 ≥ 0.85 | 0.976 (baseline 0.806) | **PASS** |
| 14 | RQ11 bilingual matching, no unsafe auto-association | cross-language recall@1 98.7%; 65 auto, all correct; 0/37 unsafe | **PASS** |

### 1.2 Testing requirements (section 10.8)

| # | Criterion | Evidence | Status |
|---|---|---|---|
| 15 | All existing tests still pass (contract v1) | `pytest ai/tests`: **1171 passed**, 4 skipped (3 live Gemini, 1 documented blank-PDF case), 0 failed | **PASS** |
| 16 | Unit tests per new module | layout, ranker, calibration, normalization, Arabic, evidence, duplicates, anomalies, matching, forecasting (incl. the new selection rule), copilot (incl. lexicon, gate, grounding), mail, ingestion | **PASS** |
| 17 | Real-OCR tests on Arabic scans (`ara` in the CI image) | `ara` not installed | **BLOCKED** (M5) |
| 18 | Determinism tests | `test_extraction_is_deterministic`, generator and embedder determinism tests | **PASS** |
| 19 | Network guard: 0 outbound connections | "outbound network attempts blocked during unit tests: 0" | **PASS** |
| 20 | D0 regression gate | `ai-eval/d0_gate.py` PASS; `make ai-gate`; CI wiring is M5's | **PASS** |
| 21 | Coverage `ai/` ≥ 85%, `ai/intelligence/` ≥ 90% | 94.5% / 96.5% (excluding tests) | **PASS** |
| 22 | Manual: evidence boxes on 20 random documents | `ai-eval/evidence_overlays.py` (seed 2026). M2 inspected 20/20: header boxes correctly placed in 20/20; 2 known wrong values; row-box faults fixed or caused by `ara`. Verdicts in `results/final/evidence_overlays/index.json`. A second reviewer is recommended | **PASS** (M2 self-check) |
| 23 | Manual: error analysis of ≥ 20 failures | all 76 field errors analysed (evaluation report §3) | **PASS** |

### 1.3 Acceptance criteria and Definition of Done (sections 10.9, 10.10, 7.3)

| # | Criterion | Evidence | Status |
|---|---|---|---|
| 24 | RQ1–RQ8 from one command | `python ai-eval/evaluate_final.py` (also RQ10, RQ11) | **PASS** |
| 25 | Arabic scanned demo invoice extracted with evidence and correct total | `d2_02` via the real adapter: date and PO reference correct with evidence; total **missing** (`OCR_LANGUAGE_MISSING:ara`, review) | **BLOCKED** (M5) |
| 26 | Every extracted field has evidence or an explicit reason | AI side: `extraction.fields.*.evidence` or reason `NO_EVIDENCE`/`MISSING` (tested). UI display is M4's | **PASS** (AI side) |
| 27 | Intelligence functions deterministic, offline, tested | 96.5% coverage, network guard, determinism tests | **PASS** |
| 28 | M6 reproduced the final numbers | protocol in [independent-evaluation-protocol.md §6](research/independent-evaluation-protocol.md) | **NOT VERIFIED** (M6) |
| 29 | Model files versioned, training manifests, no pickle | JSON models with `schema_version` and training metadata | **PASS** |
| 30 | Test-set manifests unchanged (hash check) | `build_datasets.py --check`, `build_intel_datasets.py --check`: all match. `d4.json` byte-identical; the D4 history has its own hash in the D4 manifest | **PASS** |
| 31 | Documentation, reason codes, diagram sources updated | see section 5 | **PASS** |
| 32 | D3 hand-made set (4 documents per member) | not delivered; format and freeze procedure specified, auto-evaluated when present | **BLOCKED** (all members) |
| 33 | D4 size (3 companies × 18 months, ≥ 1,000 clean invoices, ≥ 150 anomalies, all 8 types) | `d4_history.json`: 3 companies, 2025-06 to 2026-11, **1,149 clean invoices**, **168 labelled anomalies** (A1–A8), 93 near misses, A2 boundary cases. Split by company (dev C1, test C2 + C3, no shared supplier); causal contexts. Tested in `test_d4_history.py` | **PASS** |
| 34 | Committed OFL Arabic font for the renderer | `ai-eval/fonts/NotoNaskhArabic-Regular.ttf` (Noto Naskh Arabic 2.012, © Google LLC, OFL 1.1; `OFL.txt` and `README.md` with SHA-256 and source). The default `v2` profile uses no system font. Text layer 178/180, same as Arial; 0 private-use characters; byte-identical renders. `legacy` reproduces the frozen D1/D2 70/70. Tested in `test_render_v2.py` | **PASS** |
| 35 | AI-02-K performance targets on the VM | laptop timings only, varying 3× between runs | **NOT VERIFIED** (M5/M6) |
| 36 | PNG export of the new Mermaid diagrams | `docs/diagrams/ai-pipeline-v2.png`, `copilot-sequence.png`. Rendered offline with a local Mermaid 11.17.2 in headless Edge, inspected, and checked against the code; the copilot diagram now shows the read-only branch | **PASS** |

### 1.4 Final-pass task file (sections A–E)

| # | Requirement | What was done | Status |
|---|---|---|---|
| 37 | A. Arabic OCR: check `ara`, document the exact install, code ready, safe missing-language handling | Re-checked: not installed. Exact Dockerfile line and Windows steps in [arabic.md](ai/arabic.md). `ocr_languages_for` switches automatically. `OCR_LANGUAGE_MISSING:ara` blocks SUCCESS, and script-dependent fields are not guessed. No ≥ 85% claim is made | **PASS** (readiness); gate = #2 |
| 38 | E. Independent evaluation protocol, and the datasets that need M4/M6 | [research/independent-evaluation-protocol.md](research/independent-evaluation-protocol.md). `evaluate_final.py` evaluates `D3/` and `D8_independent/` automatically | **PASS** |

Sections B (copilot), C (forecasting) and D (extraction) are covered by #10, #11, #4 and #15 above and detailed in section 3. FastAPI compatibility and offline operation are covered in section 4.

### 1.5 Final execution pass (FINAL EXECUTION PROMPT, parts A–F)

Parts A, B and C close #33 / #7, #34 and #36 above. Parts D, E and F are new requirements:

| # | Requirement | Evidence | Status |
|---|---|---|---|
| 39 | D. AI-02-K ranker optimisation: accuracy, evidence, confidence, `po_reference` and v1/v2 contracts preserved; performance and regression tests; before/after on the same hardware; no VM claim | 3 output-identical changes (no ranking skipped). p50 0.146 → 0.088 s, p95 0.254 → 0.144 s on 43 D1/D2 PDFs, same machine. 43/43 outputs identical except `latency_ms`. Regex worst case 20.7 s → 5 ms. `test_ranker_performance.py`; `results/final/ranker_performance.json` | **PASS** |
| 40 | E. Copilot refuses write/action requests (approve, cancel, modify, delete, pay), EN and AR; read-only; independent regression examples; no retraining; intents and grounding preserved | `nlu.action_request` → `UNSUPPORTED` + `reason="ACTION_REQUEST"` + bilingual refusal. 45/45 action and 39/39 read examples (written for the test, not from D8). D8: 0 false refusals on any split. No model retrained | **PASS** |
| 41 | F. Remaining locally reproducible extraction bugs fixed, without hallucination or unjustified confidence; review rules kept | Layout reader rank assignment (`d2_38`: 0/5 → 5/5 rows); bilingual glued summary line ends the table (`d2_35`, `d2_39`, `d2_33` no longer absorb totals into the last item); Arabic heading line no longer marks row 1 suspect. Confidence for layout rows is still raised only when quantity × price = total. 5 new regression tests on hand-made inputs. `d2_33`'s visual-order Arabic text remains PARTIAL with review (section 3.0) | **PASS** |

**Totals (41 criteria):** PASS 32 (1, 3, 4, 5, 7–10, 13–16, 18–24, 26, 27, 29–31, 33, 34, 36–41) · BLOCKED 4 (2, 17, 25, 32) · NOT VERIFIED 5 (6, 11, 12, 28, 35) · FAIL 0. Three of the four BLOCKED items share one cause: `ara`. **M2-owned** (everything except the 9 that need M3/M4/M5/M6 or all members): **32/32 PASS**.

---

## 2. Task status (AI-02-A … S)

| Task | Delivered | Status |
|---|---|---|
| **A** Datasets, renderer, protocol | `render.py`, D1/D2 with SHA-256 manifests, D4–D10, D7 dev split, D8 `test_fresh`, protocols. **New 12-07:** D4 company histories (3 × 18 months); committed OFL font with `v2`/`legacy` render profiles | Done; D3 needs the team |
| **B** Layout-aware ranker | `layout.py`, `ranker.py`, `mlcore.py`, `ranker_v1.json` (margin 0.8 on dev). **New:** label-above across columns for pure label rows; label-word and identifier filters; `TEXT_LAYER` reason | Done |
| **C** Arabic and English | normalization, lexicons, RTL, `OCR_LANGUAGE_MISSING` | Code done; Arabic scans **blocked** (`ara`) |
| **D** Calibration | isotonic per family; contradiction caps survive calibration | Done (ECE 0.035, 0 confident errors) |
| **E** Evidence, contract v2 | `FieldDetail`, `to_contract_v2`, closed `REASON_CODES`, v2 samples | Done; v1 keys unchanged (tested) |
| **F** Duplicates | shingles, dHash, basis and evidence | Done |
| **G** Anomalies | A1–A8, risk score; RQ4 on D4 histories F1 0.933, FPR 1.95% | Done |
| **H** Matching and suppliers | suggestions, line alignment, price changes | Done |
| **I** Forecasting | **New:** combination method, dev-tuned selection margin 0.30, per-type reporting | Done; RQ7 met |
| **J** Copilot | Bilingual concept lexicon, lexicon gate, paraphrases, decision rule. **New 12-07:** read-only `action_request` refusal (EN/AR) | Done; official gate pending (M4/M6) |
| **K** Performance | Page-selective OCR, bounded parallel OCR, timings. **New 12-07:** output-identical ranker-path optimisation (p50 −40%), quadratic regex fixed, benchmark plus tests | Done; VM targets not measured (M5/M6) |
| **L** Research evaluation | `evaluate_final.py`, report with CIs, McNemar, ablation, error analysis. **New:** manual evidence check tool, independent-set hooks | Done |
| **M** Documentation | see section 5; Mermaid PNGs exported | Done |
| **N** Mail intelligence | parser, classifier, threads | Done (macro-F1 0.976) |
| **O** Ingestion adapter | e-mail / PDF / image / safe XLSX | Done; persistence is M1/M3 |
| **P** Semantic matching | concept embedder, hybrid matching, safety gate | Done; ONNX path untested |
| **Q** PO events, credit notes | `po_events.py` | Done (unit-tested) |
| **R** Lifecycle intents | `lifecycle.py` + 7 copilot intents | Done; execution needs M3 |
| **S** Tracking evaluation | D9, D10, RQ10, RQ11 | Done |

---

## 3.0 Changes and results of the final execution pass (2026-12-07)

| Part | Change | Result (measured) |
|---|---|---|
| **A** D4 | `build_intel_datasets.d4_history` (seed 44) → `datasets/D4/d4_history.json`. The D4 manifest gains a `history` entry; `d4.json` is byte-identical (`bf514826…`). `evaluate_final.rq4_history` | 1,422 documents, 1,149 clean, 168 anomalies, 93 near misses. **Test:** F1 0.933 (P 0.875, R 1.0), clean FPR 1.95% [1.2, 3.2], near misses 0/62. **Dev:** F1 0.926, FPR 2.4%. Weakest signal: A1, precision 0.53 |
| **B** Font | `ai-eval/fonts/` (font, `OFL.txt`, `README.md`). `render.py`: `render_profile`, `shape_arabic`, `stable_pdf_id`, `without_pdf_id`. `build_datasets.py` and `train_ranker.py` pin `legacy` | Header values 178/180 and row descriptions 78/88, the same as Arial. 0 private-use characters. Byte-identical renders. Frozen D1/D2 documents and ground truth reproduced 70/70. Test-set ground truth not touched |
| **C** Diagrams | `docs/diagrams/ai-pipeline-v2.png`, `copilot-sequence.png` (Mermaid 11.17.2, headless Edge, offline). `copilot-sequence.mmd` gains the read-only branch | Inspected; every pipeline claim checked against the code |
| **D** Ranker speed | `rules_extractor._INLINE_LABEL_SPLIT` anchored; `ranker._money_features` memoised; one `_value_of` per kind per span; `_NEAR` constant | p50 0.146 → 0.088 s, p95 0.254 → 0.144 s, cProfile calls 6.32 M → 3.60 M. 43/43 outputs identical. Full-evaluation timing: rules+ranker+calibration p50 0.022 s, p95 0.034 s |
| **E** Copilot | `nlu.action_request`, `CopilotQuery.reason` / `.action` (additive), `answers.READ_ONLY` | 45/45 actions refused, 39/39 reads kept (independent examples). D8 false refusals: 0. test_fresh 91.1% → 93.3%; test_internal 93.8% → 95.3%; train 99.8%. The test_fresh gain is disclosed as not independent |
| **F** Extraction | `table_items._rank_assignment`; `line_items_extractor._bilingual_summary` and `_arabic_heading` | `d2_38` rows 0/5 → 5/5 (SUCCESS, no review reasons). `d2_35`, `d2_39`: summary text no longer appended to the last item. `d2_35`'s false "unread neighbour" flag removed. RQ1 header numbers unchanged (EN 97.0%, AR 60.9%, D2 text PDFs 98.9%); D2 text-PDF row F1 98.9% |

**Corrections to the previous report.**
* "Template 7 draws Arabic in reversed glyph order" was wrong. The frozen page renders correctly, and the `d2_38` failure was the column collision fixed in F.
* The template-4 due-date generator bug stands.

**Still open within extraction (not M2-blocking).** `d2_33` (bilingual, frozen with Arial) has Arabic item text glued to its unit price in visual order in the PDF text layer. It ends PARTIAL with `INCOMPLETE_LINE_ITEM`: flagged, never silently wrong.

## 3. Measured results (final completion pass, 2026-12-06)

All numbers below are from `ai-eval/results/final/`. In this pass, `evaluate_final.py` ran twice:
* **run 1** after the copilot, forecasting and ranker changes;
* **run 2** after the line-item summary-row fix, which the manual evidence check found.

Run 2 changed no header value and no test split.

| Area | Before this pass | After | Notes |
|---|---|---|---|
| **B. Copilot** intent accuracy, `test_fresh` (90 questions, frozen before the changes) | 65.6% | **91.1%** (EN 91.1, AR 91.1; out of scope 8/10) | Cleanest M2 number; not the gate |
| Copilot, `test_internal` (128, contaminated) | 64.1% | 93.8% | Read during the error analysis |
| Copilot in-scope questions rejected as `UNSUPPORTED` | 22 of 46 errors | 2 of 8 errors (`test_fresh`) | Lexicon gate concepts |
| **C. Forecasting**: series worse than last value (D7 test) | 5 / 30 (noisy, level shift) | **0 / 30**, 0 / 6 types | Margin and combination chosen on the new D7 dev split |
| **D. Extraction**: wrong values among field errors | 6 (`d2_35` date at confidence 1.00) | 5, all ≤ 0.58 confidence and in review | Label-above across columns |
| Field errors (full profile) | 77 | 76 | 69 from `ara` |
| D2 text-PDF header accuracy | 98.3% | 98.9% | |
| Row F1 D1 / held-out EN / held-out mixed | 87.3% / 80.0% / 83.3% | 90.6% / 85.2% / 95.2% | Summary-row fix (run 2) |
| Documents ending `SUCCESS` (D1) | 14 / 30 | 22 / 30 | Fewer false item warnings |
| ECE / confident errors | 0.048 / 0 of 256 | **0.035 / 0 of 260** | |
| Unchanged | | RQ1 EN 97.0%, AR 60.9%; RQ3 95.2%; RQ4–RQ6, RQ10, RQ11 as in section 1 | |

**Remaining known errors (honest list):**
* **Copilot, `test_fresh`:** 2 write requests ("approve every pending invoice now", "اعتمد كل الفواتير فورا") were answered as a status list. **Fixed on 12-07** by the read-only rule (section 3.0).
* **`d2_33`** (bilingual merged-line date) and **`d2_36`** (bilingual supplier): missing, with review, not wrong.
* **Forecasting:** the rule keeps last value on 28/30 series. A fixed 3-month average had a lower test error, but this was seen on test, so it was not acted on.
* **D2 generator defect** (frozen set, reported, not fixed): template 4 prints a due date before the invoice date. (The template-7 "reversed glyphs" claim made here earlier was wrong; see section 3.0.)

**Grounding (section B):** answers contain only numbers from the query result, missing values render as `-`, and an empty result gives "No matching data". Unit test: `test_answers_are_grounded_no_invented_numbers`.

**Contradiction safety (section D):** a value with `ARITHMETIC_MISMATCH`, `OCR_WORD_CONF_LOW`, an open conflict, or OCR on an `OCR_LANGUAGE_MISSING` page never gets a calibrated confidence above its raw score (tested).

---

## 4. Tests actually run (2026-12-07, after the last code change)

| Suite | Command | Result |
|---|---|---|
| AI unit tests | `python -m pytest -q ai/tests --cov=ai` | **1171 passed, 4 skipped, 0 failed.** Skips: 3 live-Gemini (`DOCFLOW_LIVE_TESTS` not set), 1 documented blank-PDF case. 0 outbound network attempts |
| AI coverage | same run | `ai/` 94.5%, `ai/intelligence/` 96.5% (excluding tests). Changed files: `ranker.py` 98%, `table_items.py` 91%, `line_items_extractor.py` 95%, `copilot/nlu.py` 98%, `copilot/answers.py` 100% |
| D0 gate | `python ai-eval/d0_gate.py` | **PASS**: header 100%, row F1 94.4%, 0 confident errors |
| Dataset integrity | `build_datasets.py --check`, `build_intel_datasets.py --check` | all manifests match (D1, D2, D4 + D4 history, D5–D10) |
| Frozen-set reproduction | legacy render profile vs D1/D2 manifests | 70/70 documents and ground truth reproduced (PDFs compared without the random trailer `/ID`) |
| Final evaluation | `python ai-eval/evaluate_final.py` | completed 2026-12-07; RQ1–RQ8, RQ10, RQ11 and RQ4 histories in `ai-eval/results/final/` |
| Samples / contract | `python ai-eval/make_samples.py` | v1 and v2 samples regenerated; identical to the previous ones apart from timing fields |
| Ranker benchmark | scratch harness (43 D1/D2 PDFs, 5× each), summary in `results/final/ranker_performance.json` | before/after, identical outputs |
| Backend unit tests (FastAPI + `real_ai_adapter`) | `cd backend && APP_ENV=testing AUTH_STORAGE=memory DOCFLOW_ENABLE_LLM=0 python -m pytest -q` | **359 passed, 22 skipped** (all 22 need `DOCFLOW_TEST_DATABASE_URL`) |
| Adapter smoke test | `RealAIAdapter().extract_for_storage(...)` on `d2_38` (bilingual invoice), `d2_32` (bilingual PO), `d2_01` (AR invoice) on 12-07 | All mapped to `EditableDocumentData`, all SUCCESS. (12-06: `d2_02` AR photo PARTIAL with `OCR_LANGUAGE_MISSING:ara`, values not guessed) |
| OCR / ingestion smoke | `process_document` on D1 scan PDF, PNG, JPG; `ingest()` on a PDF and an e-mail | Tesseract `eng` OCR ran, totals correct on all three (PARTIAL because of item warnings); ingestion returned `IngestedDocument` for both |
| QA integration / security / database | `pytest -q tests/integration tests/security database/tests` | 2 passed, **110 skipped: NOT RUN** (no migrated PostgreSQL test database here) |
| Lint | `ruff check --select E9,F` on all files changed on 12-07 (17 files) | All checks passed |
| Frontend | not run | no frontend file changed |

**New tests on 12-07** (128): `test_render_v2.py` (14), `test_copilot_readonly.py` (90), `test_ranker_performance.py` (14), `test_d4_history.py` (5), plus 3 line-item and 2 table-reader regression tests. No existing test was changed on 12-07.

**Test edits (12-06).** One existing assertion was updated, because the behaviour was intentionally extended:
* `test_prepare_masks_numbers` now expects the appended concept tags (`"top 0 suppliers in 0 zcsupplier zctop"`) and checks that a question with no concept gets no tags.
* No test was skipped, weakened or deleted, no threshold was lowered, and no ground truth was changed.

**New tests in this pass:**
* forecasting: combination, selection margin, never-worse rule;
* copilot: concepts, lexicon gate, previously-unsupported families, grounded answers;
* ranker: label-above across columns, `TEXT_LAYER` reason, identifier and label-word filters, contradiction cap;
* line items: "Net Amount" / "Less Discount" / bilingual summary rows end the table; real items with "/" or "Net amount" are kept.

---

## 5. Files

### Created (whole M2 assignment)

* **AI:**
  * `ai/extraction_v2.py`, `layout.py`, `ranker.py`, `calibration.py`, `mlcore.py`, `table_items.py`, `ingestion.py`;
  * `ai/lexicon/` (`en.json`, `ar.json`, `concepts.json`, **`copilot_terms.json`**);
  * `ai/models/*.json` (ranker, calibration, copilot, mail, matching calibration);
  * `ai/intelligence/` (normalize, similarity, suppliers, duplicates, anomalies, matching, hybrid_matching, semantic, forecasting, po_events, lifecycle, `mail/*`, `copilot/*`).
* **Tests:** `ai/tests/test_extraction_v2.py`, `test_ingestion.py`, `test_intel_core.py`, `test_intel_signals.py`, `test_intel_mail_copilot.py`, `test_offline_guard.py`.
* **Evaluation:**
  * `ai-eval/render.py`, `build_datasets.py`, `build_intel_datasets.py`, `train_ranker.py`, `train_intelligence.py`, **`tune_forecasting.py`**, `evaluate_final.py`, `d0_gate.py`, **`evidence_overlays.py`**;
  * `ai-eval/datasets/` (D1, D2, D4–D10);
  * `ai-eval/results/final/` (incl. **`rq7_selection_dev.json`** and **`evidence_overlays/`**);
  * `ai-eval/cache/` (7.3 MB of rebuildable caches: **recommend not committing it**, and adding it to `.gitignore`).
* **Docs:**
  * `docs/ai/arabic.md`, `reason-codes.md`, `intelligence.md`, `copilot.md`, `datasets.md` (+ contact sheets), `mail-intelligence.md`, `semantic-matching.md`, `samples/v2/*`;
  * `docs/research/methodology.md`, `ai-evaluation-report.md`, **`independent-evaluation-protocol.md`**;
  * `docs/diagrams/src/ai-pipeline-v2.mmd`, `copilot-sequence.mmd`;
  * this report.

### Created or modified in the final execution pass (2026-12-07)

* **Created:**
  * `ai-eval/fonts/` (`NotoNaskhArabic-Regular.ttf`, `OFL.txt`, `README.md`);
  * `ai-eval/datasets/D4/d4_history.json`;
  * `ai-eval/results/final/rq4_history.json`, `ranker_performance.json`;
  * `docs/diagrams/ai-pipeline-v2.png`, `copilot-sequence.png`;
  * tests: `ai/tests/test_render_v2.py`, `test_copilot_readonly.py`, `test_ranker_performance.py`, `test_d4_history.py`.
* **Modified, AI code:**
  * `ai/ranker.py`, `ai/rules_extractor.py` (AI-01 file: regex anchor only);
  * `ai/table_items.py`, `ai/line_items_extractor.py` (AI-01 file);
  * `ai/intelligence/copilot/nlu.py`, `answers.py`.
* **Modified, evaluation:**
  * `ai-eval/render.py`, `build_datasets.py`, `train_ranker.py` (legacy profile pinned);
  * `build_intel_datasets.py` (D4 history; old sets unchanged), `evaluate_final.py` (`rq4_history`);
  * `datasets/D4/manifest.json` (`history` entry added; `file` and `sha256` unchanged);
  * `results/final/*` (regenerated).
* **Modified, tests:** `ai/tests/test_line_items_extractor.py`, `test_extraction_v2.py` (tests added only).
* **Modified, docs:**
  * `docs/ai/arabic.md`, `datasets.md`, `copilot.md`, `limitations.md`;
  * `docs/research/ai-evaluation-report.md`;
  * `docs/diagrams/README.md`, `src/copilot-sequence.mmd`;
  * samples regenerated (timing fields only);
  * this report.
* **Not changed:** no Backend, Frontend, Database, DevOps, `.git/` or `.github/` file. No dependency was added to any requirements file. Mermaid and Edge were used from a scratch directory outside the repository, only to export the PNGs.

### Modified in the final completion pass (2026-12-06)

* **AI code:**
  * `ai/intelligence/forecasting.py`: combination, `SELECTION_MARGIN`, `USE_COMBINATION`;
  * `ai/intelligence/copilot/nlu.py`: lexicon, `concepts`, `in_domain`, concept tags;
  * `ai/ranker.py`: label-above rule, `_label_only`, label-word/identifier filters, `TEXT_LAYER`;
  * `ai/extraction_v2.py`: calibration contradiction cap;
  * `ai/calibration.py` (docstring);
  * `ai/line_items_extractor.py` (AI-01 file): summary-row detection for "Net Amount", "Less Discount" and bilingual labels;
  * `ai/requirements.txt`: fixed merged `pytesseract`/`openpyxl` line.
* **Models (retrained):** `ai/models/ranker_v1.json`, `calibration_v1.json`, `copilot_intents_v1.json`.
* **Evaluation:**
  * `ai-eval/build_intel_datasets.py`: D7 dev, D8 `test_fresh` and paraphrases; old records byte-identical;
  * `ai-eval/datasets/D7`, `D8` (+ manifests);
  * `ai-eval/evaluate_final.py`: per-type RQ7, `test_fresh`, `official_gate`, optional D3 and `D8_independent`;
  * `ai-eval/train_intelligence.py`;
  * `ai-eval/render.py` (unused line removed);
  * `ai-eval/results/final/*` (regenerated).
* **Tests:**
  * `ai/tests/test_extraction_v2.py`, `test_intel_mail_copilot.py`, `test_intel_signals.py`;
  * `ai/tests/test_line_items_extractor.py` (AI-01 file, tests added only).
* **Docs:**
  * `docs/ai/copilot.md`, `intelligence.md`, `arabic.md`, `limitations.md`, `datasets.md`, `architecture.md`, `extraction-contract.md`, `fields.md`, `reason-codes.md`, `semantic-matching.md`, `hybrid-extraction.md`;
  * `docs/research/*`;
  * `docs/diagrams/*`;
  * samples `docs/ai/samples/*.json` and `samples/v2/*` regenerated from real runs (checked by `test_backend_handoff.py`).

Modified earlier in the assignment: `ai/pipeline.py`, `ai/schemas.py`, `ai/confidence.py`, `ai/text_extraction.py`, `ai/ocr_engine.py`, `ai-eval/make_samples.py`, `Makefile` (`ai-gate`, `eval-final`).

**No Backend, Frontend, Database or DevOps file was changed.** The `ara` Dockerfile line is documented for M5, not applied, because the image could not be built and verified here.

---

## 6. Blockers and unresolved items

1. **`ara` OCR model (M5).** It blocks #2, #17 and #25 and causes 69 of 76 field errors. The exact fix is in [arabic.md](ai/arabic.md). The `tessdata` vs `tessdata_best` comparison is open too.
2. **Independent D8 set (M4/M6).** It blocks the official RQ8 gate (#11). Drop it in `ai-eval/datasets/D8_independent/` and re-run.
3. **Copilot answer, citation and leakage checks (M3/M6, #12).** They need M3's whitelisted query functions, which do not exist yet.
4. **D3 (all members, #32), RQ3 user study (M6, #6), reproduction (M6, #28).** The protocol is ready.
5. **Fails within M2's scope:** none. #33, #34 and #36 were closed on 2026-12-07.
6. **AI-02-K.** The optimisation is done (#39). VM targets still need the VM (#35, M5/M6). Laptop numbers are not VM numbers.
7. **Known model weaknesses** (sections 3 and 3.0):
   * A1 precision 0.53 on the D4 histories;
   * `d2_33` visual-order Arabic text layer;
   * 2 bilingual header misses;
   * the template-4 generator bug;
   * the copilot read-only rule is untested on other people's wording.
8. **Deviations stated in the docs:**
   * standard-library string similarity instead of `rapidfuzz`;
   * numpy instead of scikit-learn;
   * McNemar paired on fields instead of documents.

---

## 7. Integration instructions

**M1 (Database)**
* Store `extraction.fields.<name>` per document: `value`, `confidence`, `raw_confidence`, `method`, `reasons[]`, `evidence[{page, bbox, text}]`, plus `extraction.language`, `missing_ocr_languages`, `model_versions`. Tables or JSONB for PO events, mail threads and matching feedback (`FeedbackLog`).
* `po_reference` is a new header field (nullable).

**M3 (Backend)**
* **Calling the pipeline.** Keep calling `ai.pipeline.process_document(file_path, document_type, mode="RULES_ONLY")`. The v1 keys are unchanged, and `real_ai_adapter.map_ai_output` works as is (359 tests pass).
* **Confidence threshold.** Use `extraction.fields.*.confidence` (calibrated) for the 0.80 review threshold. Contradiction caps are already applied.
* **Review flags.** Treat `OCR_LANGUAGE_MISSING:<code>` as blocking (review reason `INCOMPLETE_TEXT`).
* **Copilot.** Call `nlu.parse(question, {"suppliers": [...], "today": ...})`, check `permission`, run the whitelisted function for `intent` with `slots`, scoped to the tenant and user, then call `answers.render(intent, language, result)`.
  * Never execute anything for `UNSUPPORTED`. `reason` tells why: `ACTION_REQUEST` (write request, refused), `OUT_OF_SCOPE` or `EMPTY`. Pass `{"reason": q.reason, "suggestions": q.suggestions}` to `answers.render` to get the bilingual read-only refusal.
  * Do not add a write path.
  * `CopilotQuery` gained the additive fields `reason` and `action`; existing keys are unchanged.
* **Workers.** Use `ai.ingestion.ingest`, `ai.intelligence.mail.classifier.classify`, `hybrid_matching` and `po_events`. All are pure functions with no database access.

**M4 (Frontend)**
* Draw `evidence[].bbox` (normalized page coordinates) on the page image, and show `reasons[]` with the texts in [reason-codes.md](ai/reason-codes.md).
* Use RTL layout for `language: ar`.
* Show `chart_spec` from copilot answers, and always show `citations_note`.
* Write the 50 English D8 held-out questions **without** reading `ai-eval/datasets/D8/` or the lexicon ([protocol §3](research/independent-evaluation-protocol.md)).

**M5 (DevOps)**
* Add `tesseract-ocr-ara` to the `apt-get install` list in `backend/Dockerfile` (and to the worker, ai-tests and CI images).
* Wire `python ai-eval/d0_gate.py`, the two `--check` commands and `pytest ai/tests` into the AI CI job.
* Run `python ai-eval/evaluate_final.py` once after `ara` is installed, and record `tessdata` vs `tessdata_best`.
* The renderer needs no system font (committed OFL font). `test_render_v2.py`'s legacy-reproduction test skips automatically where Arial is absent (Linux CI).
* Measure the AI-02-K targets on the VM.

**M6 (QA)**
* Write the 50 Arabic D8 held-out questions.
* Freeze D3 and D8_independent with hashes.
* Run the RQ3 user study (n ≥ 6).
* Score the RQ8 slot, answer and citation checks and the leakage tests.
* Repeat the 20-document evidence check.
* Reproduce all numbers with [independent-evaluation-protocol.md §6](research/independent-evaluation-protocol.md).

**All members:** 4 documents each for D3 ([protocol §2](research/independent-evaluation-protocol.md)).

---

## 8. How to verify

```bash
python -m pytest -q ai/tests                       # 1171 passed, 4 skipped, 0 network attempts
python ai-eval/d0_gate.py                          # PASS
python ai-eval/build_datasets.py --check           # D1, D2 unchanged
python ai-eval/build_intel_datasets.py --check     # D4 (+ history) - D10 unchanged
python ai-eval/evaluate_final.py                   # ai-eval/results/final/ (rq4_history.json gate PASS; rq8_copilot.json official_gate PENDING)
python ai-eval/evidence_overlays.py                # 20 overlays for the manual evidence check
cd backend && APP_ENV=testing AUTH_STORAGE=memory DOCFLOW_ENABLE_LLM=0 python -m pytest -q   # 359 passed
```

---

## 9. FINAL M2 HANDOFF (2026-12-07)

| | |
|---|---|
| **M2-owned criteria** | **32 / 32 PASS (100%)** |
| **Overall criteria** | **32 / 41 PASS (78.0%)**: 4 BLOCKED, 5 NOT VERIFIED, 0 FAIL |
| **Tests** | **1,532 passed / 0 failed / 136 skipped.** AI 1171 / 0 / 4; backend 359 / 0 / 22; QA integration, security, database 2 / 0 / 110 (no migrated PostgreSQL test database here, so **NOT RUN**) |
| **Remaining M2-owned failures** | None |
| **External blockers (owner)** | #2 Arabic held-out ≥ 85%, #17 real-OCR Arabic tests, #25 Arabic scan demo: Tesseract `ara` (**M5**). #32 D3 hand-made set (**all members**). #6 RQ3 user study, #28 reproduction (**M6**). #11 official RQ8 gate: independent D8 set (**M4 / M6**). #12 RQ8 answer, citation and leakage checks: whitelisted query functions (**M3**) and tests (**M6**). #35 AI-02-K targets on the VM (**M5 / M6**) |
| **Integration readiness** | **READY.** Contract v1 is unchanged and v2 is additive. `CopilotQuery.reason` / `.action` are additive. The backend adapter passes 359 tests and the smoke runs. Everything runs offline, with no new dependencies |
| **Final acceptance** | **PENDING EXTERNAL VERIFICATION** |
