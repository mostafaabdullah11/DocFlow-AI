# UGRF evidence pack (QA-02-J)

Every public number with its source. M6 checked each row against the file on
2026-12-15. A number not listed here must not appear in the abstract, paper, poster or slides.

## 1. Number → source

| Claim | Value | Source |
|---|---|---|
| EN held-out header accuracy | 97.0 % [93.8, 100] | `ai-eval/results/final/rq1_extraction.json`; `docs/research/ai-evaluation-report.md` §1 |
| AR text PDFs / scans / overall | 98.9 % / 34.6 % / 60.9 % | same, §2.1 |
| ECE; high-confidence errors | 0.035; 0 / 260 | `rq2_calibration.json` |
| Evidence rate; IoU ≥ 0.5 | 100 %; 95.2 % | `rq3_evidence.json` |
| Anomaly F1; clean FPR | 0.933; 1.95 % | `rq4_history.json` |
| Duplicate recall / precision; baseline | 0.990 / 1.0; 0.248 | `rq5_duplicates.json` |
| PO matching top-1 / top-3 | 98.9 % / 100 % | `rq6_matching.json` |
| Forecast worse than baseline | 0 / 30 series | `rq7_forecasting.json` |
| Copilot independent intent accuracy | 0.95 (EN 0.96, AR 0.94) | `docs/testing/ai-verification.md` §4 (D8 SHA-256 `8eafad64…a555f9`) |
| Mail macro-F1; baseline | 0.976; 0.806 | `rq10_mail.json` |
| Cross-language recall@1; rules; no-answer | 98.7 %; 94.7 %; 37/37 | `rq11_semantic_matching.json` |
| Ledger invariant failures | 0 (20 seeded sequences + deterministic suites) | `docs/testing/reconciliation-invariants.md` |
| Connector replay/restart (simulated) | 1,000 messages / 100 threads, 0 duplicates or losses | `docs/testing/provider-contract-report.md` §4 |
| Local API p95 | 36.2–75.1 ms | `docs/testing/performance-report.md` |
| Reproduction | identical across 13 result files | `docs/testing/ai-verification.md` §2 |

## 2. Reports and runs

| Evidence | Location | State |
|---|---|---|
| Test report v2 (all suites) | `docs/testing/test-report.md` | measured 2026-12-15 |
| Traceability v2 | `docs/testing/traceability.md`, `email-to-order-traceability.md` | current |
| Release readiness v2 | `docs/testing/release-readiness.md` | current |
| Final acceptance | `docs/testing/final-acceptance.md` | current |
| Threat model, ASVS | `docs/security/` | current |
| AI verification | `docs/testing/ai-verification.md` | done; hand review pending |
| Performance | `docs/testing/performance-report.md` | local baseline; k6 NOT RUN |
| Monitoring config | `docs/devops/monitoring.md`, `devops/monitoring/` | configured; VM proof pending |
| Backup/restore drill | `docs/devops/backup-recovery.md` | local drill only |
| CI runs | repository Actions page (links added by M5) | pending links |
| UAT / usability | `docs/testing/uat-results.md`, `docs/research/usability-study.md` | NOT RUN |
| Demo rehearsals | `docs/ugrf/demo-script.md` §5 | NOT RUN |
| Deployment | `docs/devops/release.md` | pending VM |

## 3. Wording rules

* Mail and ETA: "tested against a simulated mailbox / simulator"; never "connected to Gmail/ETA".
* Arabic: give the text-PDF and scan numbers separately; never only the best one.
* RQ9/RQ13: "planned" until the sessions have taken place.
* Data: "synthetic documents"; never "real invoices".
