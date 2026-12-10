# Q&A — draft answers for team approval

Answers describe the plan or current status, not unverified final performance. M2/M1/M3/M4/M5 review their domains and M6 records approval.

### 1. What problem does DocFlow solve?
It assists invoice and PO review, rather than replacing the approver.

### 2. Why target SMEs?
The single-server design and offline methods aim to reduce infrastructure and review complexity; cost savings are not yet measured.

### 3. What is the research contribution?
The planned comparative evaluation combines bilingual extraction, calibrated confidence, evidence grounding and explainable financial checks.

### 4. Why rules plus a ranker?
Rules provide a transparent baseline; a lightweight candidate ranker can be compared by ablation.

### 5. Why not a paid LLM?
The required research evaluation is offline and reproducible; paid live Gemini is explicitly excluded.

### 6. What is the OCR engine?
Tesseract with English and Arabic data, plus PDF text extraction where available.

### 7. How is Arabic handled?
Script-aware normalization, Arabic labels and evidence; printed text only in the MVP.

### 8. Can it read handwriting or Hijri dates?
No; both are outside the agreed scope.

### 9. What is calibration?
It aligns confidence with observed correctness; assess ECE and high-confidence error rate.

### 10. How do evidence boxes work?
Page-relative coordinates link extracted fields to source regions; UI highlighting is verified separately.

### 11. What if evidence is absent?
The contract explicitly identifies missing evidence; reviewers must verify rather than assume certainty.

### 12. How do you prevent leakage between training and testing?
Template-level splits, frozen manifests and independent held-out authorship; confirm against trusted IM2 references.

### 13. Why synthetic data?
It protects privacy and enables labels, but limits external validity.

### 14. How do you address template bias?
Use the independent D3 hand-made set and report results by layout and language.

### 15. How do you measure extraction?
Header accuracy, document exact match and row F1 with appropriate uncertainty and baseline comparisons.

### 16. What is the anomaly score?
Explainable signals contribute to a bounded risk score; flagged invoices still need human review.

### 17. How are duplicates found?
Exact rules, fuzzy supplier/number comparisons, probable duplicates and rescan content similarity.

### 18. How is PO matching evaluated?
Top-1 and top-3 against labelled correct purchase orders; a human confirms the suggestion.

### 19. How are forecasts evaluated?
Rolling-origin backtests compare last-value, moving average and Holt using sMAPE/MAE.

### 20. How is the copilot kept safe?
Supported intents, slots, parameterized allowlisted queries, permissions and citations; no generated SQL.

### 21. Can an employee access financial analytics?
The permission contract restricts financial intents and analytics to eligible roles; integrated tests remain required.

### 22. How do you isolate companies?
Application scoping plus RLS under a non-owner restricted application role.

### 23. How are sessions protected?
The design uses short access tokens, rotating refresh, revocation, CSRF, rate limiting and TOTP.

### 24. Does the hash chain prevent all tampering?
It is tamper-evident, not absolute protection against privileged compromise; verify integrity and privileges.

### 25. What happens if the worker stops?
The durable queue design permits recovery and retries; prove no lost jobs with restart tests.

### 26. What is the cost?
Single-VM and free/open-source design; actual hosting/resource cost needs M5 evidence.

### 27. How do you evaluate usability?
Consent-based UAT, task success, SUS and counterbalanced evidence-on/off verification.

### 28. Are results statistically conclusive?
Small synthetic datasets and exploratory UAT limit generalization; report uncertainty and negative results.

### 29. Is the release ready?
Current evidence supports only a partial local verification; release remains NO-GO until gates pass.

### 30. What if venue internet fails?
Use tested offline kit, then recorded video, then screenshots; identify the fallback honestly.
