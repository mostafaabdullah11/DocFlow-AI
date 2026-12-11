# Explainable, Bilingual Document Intelligence for SME Accounts Payable: Layout-Aware Extraction, Evidence Grounding and Risk Detection in DocFlow AI

Working manuscript — not submission-ready. Author list and affiliations require approval. Use the UGRF template and fit the verified final text to 4–6 pages.

## Abstract
See [abstract](abstract.md).

## 1. Problem and related work
SME accounts-payable teams must reconcile invoices and purchase orders across document layouts and languages. OCR errors, uncertain values, duplicate submissions and mismatched prices create review burden and financial risk. An assistive system should expose evidence rather than silently accept uncertain extraction. Compare the approach with verified literature on OCR, layout-aware document understanding, calibration, interpretable fraud detection and human review. M2 and M6 must add checked bibliographic references and explain the distinction from prior work before submission; no literature claims or citations are invented here.

## 2. Architecture and workflow
The planned system uses a React interface, FastAPI services, a PostgreSQL data store and a Python AI pipeline. Upload and processing lead to evidence-supported review, PO linking and role-constrained approval. The final design includes a durable PostgreSQL queue, restricted database access with row-level security, session revocation and tamper-evident audit logging. These are design descriptions, not deployment claims. Add the integrated architecture diagram and confirm implementation with M1/M3/M4/M5; distinguish shipped features from unfinished features.

## 3. Methods
F-01 ranks extraction candidates with layout-aware logistic regression over a rules baseline and calibrates per-field confidence. F-02 normalizes printed Arabic/bilingual text and uses English/Arabic OCR. F-03 records source text, normalized page boxes and reasons. F-04 maps bilingual questions to supported intents and slots, then uses parameterized allowlisted queries and template answers. F-05 combines explainable anomaly signals into risk levels; F-06 evaluates exact and fuzzy duplicate bases including rescans. F-07 compares simple forecasting methods by rolling-origin backtesting. F-08 ranks PO matches and exposes line differences for human confirmation. Final method parameters, feature availability and model/version identifiers must be reviewed with M2.

## 4. Evaluation protocol
Use fictional documents and histories only, template-disjoint splits, fixed seeds and independently authored held-out questions. Freeze test-set manifests at IM2, avoid tuning on test sets, compare the independently reproduced results with H-18. Measure the metrics in the master plan, including confidence intervals, McNemar comparison, ECE, evidence IoU, per-signal error rates and forecast backtest errors. For RQ3/RQ9 use counterbalanced evidence-on/off tasks, task success and SUS; report recruitment, missing responses and limitations. See [AI verification](../testing/ai-verification.md) and [usability protocol](../research/usability-study.md).

## 5. Results — pending independent validation
| RQ | Metric to report | Required source |
|---|---|---|
| RQ1 | Header accuracy, exact match, row F1, confidence intervals and ablation | H-18 extraction results, D0 regression |
| RQ2 | ECE and high-confidence errors | H-18 calibration results |
| RQ3 | Evidence coverage, IoU, review time and errors | H-18 evidence results, H-19 usability study |
| RQ4 | Precision, recall, F1 and clean FPR | H-18 anomalies |
| RQ5 | Duplicate precision/recall vs baseline | H-18 duplicates |
| RQ6 | Top-1 and top-3 matching | H-18 matching |
| RQ7 | sMAPE/MAE vs last-value baseline | H-18 forecasting |
| RQ8 | Intent, slots, answers, citations, tenant leakage | H-18, independent D8 and security results |
| RQ9 | SUS and task success, task times | H-19 UAT |

Local QA results are partial and not research accuracy estimates. See [test report](../testing/test-report.md); do not present them as final RQ metrics. Include measured ablation, error analysis and negative findings, with one source per number.

## 6. Limitations and ethics
Synthetic templates may not reflect real supplier layouts. Printed Arabic OCR can be affected by scan quality, script and formatting; handwriting and Hijri dates are excluded. A small convenience UAT sample supports exploratory observations, not population-level claims. Use fictional documents and consented volunteers, do not retain personal data beyond approved minimal records, and preserve human approval authority. Optional paid LLM calls are excluded from the required offline evaluation. Do not claim regulatory certification from internal checks.

## 7. Conclusion
The proposed design integrates document extraction, evidence grounding and financial review controls. The final conclusion must state measured improvements or lack of improvement, remaining limitations and actual release status once independent verification and UAT are complete.

## References and acknowledgments
Pending verified literature, supervisor approval and contribution statement. Record final sources and figure provenance before generating the PDF.
