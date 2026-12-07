# Copilot: Question Understanding and Answers (AI-02-J, AI-02-R)

**Owner:** M2 (NLU and answer templates). **Execution:** M3 (whitelisted query functions, permissions, tenant scoping). **Leakage tests:** M6. The copilot has **no LLM, no database access and no free-form query generation**. It maps a question to one of a fixed set of intents plus slots. M3 runs the matching whitelisted function, and `answers.render` turns the result into text.

```text
question ──► nlu.parse(question, context) ──► CopilotQuery {language, intent, intent_confidence, slots, suggestions, permission, reason, action}
                                                   │
                       M3: check permission, run whitelisted function(intent, slots, tenant) ──► result dict
                                                   │
                         answers.render(intent, language, result) ──► {text, chart_spec, citations_note, citations}
```

## Intents

* Core (section 6.10): `total_spend, top_suppliers, monthly_trend, forecast, compare_periods, supplier_profile, price_change, anomalies, duplicates, unmatched_invoices, documents_by_status, find_documents, my_tasks`.
* Lifecycle (AI-02-R): `order_status, remaining_to_invoice, overdue_invoices, unlinked_invoices, missing_documents, amendment_history, payment_outstanding`.

Each intent carries the permission M3 must check (`nlu.PERMISSIONS`: `analytics:view` or `documents:view`).

## Model and decision rule

* Text: NFKC-normalized, lower-cased, digits masked (`prepare`).
* **Concept lexicon** (`ai/lexicon/copilot_terms.json`, added in the final pass):
  * It covers 31 procurement-finance concepts (spend, forecast, task, payment, outstanding, invoice, purchase order and so on), each with English, MSA and Egyptian-colloquial surface forms.
  * `nlu.concepts` matches them on normalized, lightly stemmed tokens (Latin plural `s` dropped), including multi-word phrases.
  * `prepare` appends one tag `zc<concept>` per hit, so paraphrases that share no words with the training questions still share features ("projected spending" and "expected outflow" both add `zcforecast` / `zcspend`).
  * The lexicon was written from the intent catalogue, not from test questions. 27 multi-word phrases that occur verbatim in M2's internal test sets were removed before training, and the file's `note` records this.
* Classifier:
  * hashing TF-IDF of character 2–5-grams plus words, with softmax regression over the 20 intents **plus an explicit `UNSUPPORTED` class**;
  * trained on D8 train by `ai-eval/train_intelligence.py`: 1,656 questions, including 56 out of scope;
  * JSON weights in `ai/models/copilot_intents_v1.json`.
  * The final pass added 4 EN + 4 AR paraphrases per intent to the training data (`D8_TRAIN_EXTRA`, ids `d8x-*`, seed 809). Old records are byte-identical.
* Decision (`nlu.decide`), stored in the model file:
  * temperature 0.4;
  * a **domain gate** (`nlu.in_domain`): a question is in scope if it contains a word that occurs in ≥ 3 in-scope training questions and in no out-of-scope one, **or** a lexicon *gate concept* (spend, supplier, forecast, invoice, task, payment, outstanding and others; the `gate_concepts` list in the lexicon). Otherwise it is `UNSUPPORTED`. Before the lexicon, the gate rejected in-scope questions with unseen wording ("projected outflow", "ايه المهام المطلوبة مني"); that was the main `UNSUPPORTED` confusion.
  * `UNSUPPORTED` wins when its probability beats the best intent by more than 0.2.
* **How the rule was chosen:** on **template-grouped 3-fold out-of-fold predictions** of the training split (balanced score 0.923). Each fold holds out whole question templates, so it reflects unseen wording. No test split was used. Rejected questions get up to 3 suggested questions (closest intents first).
* Slots (rules):
  * `period`: today, yesterday, this/last/next month, this/last quarter, this/last year, named months EN/AR with an optional year, two months for comparisons, explicit dates and ranges. "may" counts as a month only in context.
  * `supplier`: fuzzy match ≥ 0.85 against `context["suppliers"]`, including aliases.
  * `amount_min/max`: over / under / between, `10k`, `ألف`.
  * `status`, `currency`, `top_n`, `risk_level`, `document_number`.

## Read-only: write and action requests are refused

The copilot never changes anything. `nlu.action_request(question)` runs **before** intent classification. A request to approve, reject, cancel, void, modify, change, update, delete, pay, settle, transfer, close, link or mark a document returns `intent = UNSUPPORTED`, `reason = "ACTION_REQUEST"`, `action = <verb>`, `permission = None` and 3 suggested read questions. `answers.render` then gives a bilingual refusal: "the copilot is read-only … do it in DocFlow, where your permissions and the approval workflow apply". Other rejections carry `reason = "OUT_OF_SCOPE"` (or `"EMPTY"`) and keep the old message.

The rules look for request **structure**, never a bare verb:

* **English:**
  * an imperative at the start, optionally after "please / can you / could you / I want you to / I'd like you to / let's", followed by an object ("the …", "invoice INV-9", "PO-12", "everything");
  * record verbs (create / issue / submit / send …) only with a record noun;
  * "mark … as paid / approved / …";
  * "change / update / edit / modify" are not actions when they address the view ("change the period to Q1", "update the chart").
* **Arabic (MSA and Egyptian), after folding hamza, alef maqsura, taa marbuta and diacritics:**
  * an imperative at the start, optionally after من فضلك / لو سمحت / الرجاء, followed by an object (اعتمد الفاتورة، احذفها، ادفع للمورد);
  * a present-tense verb or verbal noun only inside a request frame (ممكن تلغي، عايزك تحذف، أريد حذف، قم بإلغاء، يرجى اعتماد);
  * غيّر and حوّل only with an explicit object, because غير / حول also mean "non-" / "about".

Read questions with the same words still reach their intents: "which invoices were approved?", "how much did we pay X?", "what do I need to approve?", الفواتير غير المدفوعة، تغيرات الأسعار، سجل التعديلات.

* **Tests** (`ai/tests/test_copilot_readonly.py`): 45 action requests (24 EN, 21 AR) refused and 39 read questions using the same verbs (22 EN, 17 AR) not refused. All were written for the test, independently of D8. Intents and grounding are unchanged.
* **Measured** (rule on vs off):

  | Set | Refused as actions | Of those, labelled UNSUPPORTED | Accuracy, rule off | Accuracy, rule on |
  |---|---|---|---|---|
  | D8 train | 1 | 1 | 99.76% | 99.82% |
  | test_internal | 2 | 2 | 93.75% | 95.31% |
  | test_fresh | 2 | 2 | 91.1% | 93.3% |

  There were no false refusals on any split.
* **Disclosure.** The rule was written because the specification (FINAL EXECUTION PROMPT, part E) requires it. M2 already knew that test_fresh contained 2 such errors (see below). The test_fresh gain from 91.1% to 93.3% is therefore **not** independent evidence; only the independent D8 set can confirm it. No model was retrained and no D8 question was used to write the rules.

## Answers

`answers.render` has bilingual templates for every intent. Numbers use Western digits in both languages. The currency and a "how this was calculated" note (period, currency, method) are always included. Trend, forecast, top-supplier and comparison results return a `chart_spec` (`line` or `bar`). An empty result gives a "no matching data" text instead of a zero-filled answer. `citations` are passed through from M3's result.

## Measured quality and the open gate

Source: `ai-eval/results/final/rq8_copilot.json`, produced by `python ai-eval/evaluate_final.py`.

| Set | Questions | Author | Before final pass | After final pass |
|---|---|---|---|---|
| train | 1,656 | M2 | 99.4% (on the old 1,016 questions) | 99.8% |
| test_internal | 128 | M2; inspected during error analysis, **contaminated** | 64.1% | 93.8% |
| test_fresh | 90 (10 out of scope) | M2; written and frozen (hash `01b64bf5ad58c9c3`) **before** the model changes | 65.6% | 91.1% |
| **independent D8 held-out** | 50 EN + 50 AR | M4 / M6 | — | **not delivered: official gate PENDING** |

* Out-of-scope rejection before the read-only rule: test_fresh 8/10, test_internal 5/8. The 2 misses on test_fresh were write requests ("approve every pending invoice now", "اعتمد كل الفواتير فورا") answered as a `documents_by_status` list. Nothing was approved, because the copilot has no write path. They are now refused by `action_request`: test_fresh 10/10, test_internal 7/8, which brings test_fresh to **93.3%**. That gain is disclosed above as not independent.
* `test_fresh` is the cleanest number M2 can produce: none of its questions were read while the lexicon and training paraphrases were written. It has the same author as the training data, though, so it is **not** the RQ8 gate.
* The official gate is ≥ 90% overall and ≥ 85% for EN and AR each, on the independent set. `evaluate_final.py` reads that set from `ai-eval/datasets/D8_independent/d8_independent.json` when it exists and reports `official_gate` as `PASS` or `FAIL`. Until then the gate is `PENDING`.
* The protocol, including the slot, answer, citation and leakage checks, is in [independent-evaluation-protocol.md](../research/independent-evaluation-protocol.md).

**Grounding:**
* Answers never contain a number that is not in M3's result.
* Missing template values render as `-`, and an empty result gives the "no matching data" text.
* Unit test: `test_answers_are_grounded_no_invented_numbers`.
* The copilot has no LLM and cannot invent figures, but whether M3's whitelisted functions compute the *right* figure is outside the AI layer. That check is in the protocol (answer correctness, M6).

**History:**
* The first evaluation run (a fixed 0.6 threshold) reached only 13% on test_internal. Almost every question was rejected as low-confidence.
* The out-of-fold decision rule raised this to 64.1%.
* The lexicon, the gate concepts and the training paraphrases raised it to the numbers above.

Every step is reported in the [evaluation report](../research/ai-evaluation-report.md).
