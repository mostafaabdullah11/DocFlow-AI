# DocFlow AI: Explainable Bilingual Document Intelligence and Email-to-Order Reconciliation for Small Businesses

*Draft for team review, 2026-12-15. Target 4–6 pages. Every number links to its source
in `evidence-pack.md`; do not add a number without a source. Sections marked
**[PENDING]** wait for activities that have not happened.*

**Authors:** M1–M6 (names to be filled by the team) · **Supervisor:** (name)

## 1. Introduction

Small and medium businesses receive purchase orders (POs), invoices, credit notes and
payment confirmations by e-mail, often mixing English and Arabic, PDF and scans. A
reviewer must find each document, type its figures, match the invoice to the right PO and
remember how much of the order is still open. Errors are costly, and fully automatic
systems are hard to trust. DocFlow AI is meant to *assist* the reviewer, not replace
them. It extracts and explains, proposes matches, and records every financial effect only
after a human confirms it.

Contributions:
1. A bilingual (EN/AR) extraction pipeline with a layout-aware candidate ranker and
   calibrated confidence, in which every value carries page-level evidence (RQ1–RQ3).
2. Intelligence services (anomaly, duplicate and PO-matching detection, forecasting, and a
   read-only bilingual copilot), each evaluated against a simple baseline on held-out data (RQ4–RQ8).
3. An email-to-order layer: mail classification, explainable hybrid PO↔invoice matching
   that abstains when the evidence is ambiguous, and an append-only reconciliation ledger whose
   balances are checked by property tests (RQ10–RQ12, RQ14).
4. A multi-tenant architecture with database-enforced isolation, approval policies with
   separation of duties, 2FA and a tamper-evident audit log.

## 2. Related work

*[Owner: M2. Add 6–10 references: layout-aware document understanding; Arabic OCR;
confidence calibration; entity matching across languages; three-way matching in
accounts-payable automation; explainability and trust in decision support.]*

## 3. System architecture

React/TypeScript frontend → FastAPI backend → PostgreSQL (row-level security with FORCE on
every tenant table) and a durable job queue processed by a worker that runs OCR (Tesseract)
and the extraction models offline. No document leaves the server; the optional LLM path is
disabled by default. Mail (Gmail, Microsoft 365, IMAP) and the Egyptian eInvoicing (ETA) API
are reached through read-only connectors. The stack runs as hardened containers behind Caddy
(HTTPS), with Prometheus/Grafana monitoring and encrypted backups.
*[Figure 1: architecture/DFD from `docs/security/threat-model.md` §2.]*

**Security design.** Roles: Owner, Admin, Manager, Employee, with an explicit permission
matrix. Approval policy: limits per role, a second approver for high amounts, the uploader
and the reviewer may not approve, and foreign currency requires an Admin. The audit log is a
hash chain that the database refuses to update or delete. Refresh tokens rotate, and reuse
revokes the whole token family.

## 4. Methods

* **Extraction (F-01/F-02).** Rules produce candidates; a ranker scores them with layout
  features; Platt scaling calibrates confidence. Profiles are ablated in RQ1.
* **Evidence (F-03).** Each value stores page and bounding box; the UI highlights it with a reason text.
* **Anomalies, duplicates, matching, forecasting (F-05–F-08).** Robust statistics against company
  history; near-duplicate hashing; rule plus similarity PO ranking; method selection against a last-value baseline.
* **Copilot (F-04).** Intent classification and slot filling map a question to fixed, tenant-scoped,
  read-only queries; write requests are refused.
* **Mail classification and hybrid matching (F-33/F-36).** Context-aware classifier over thread
  messages and attachments; hybrid score = rules + bilingual concept embedding, with conflict gates
  and a margin rule. The system associates automatically only when no hard conflict exists and the
  margin is clear; otherwise it lists candidates for review.
* **Ledger (F-37/F-45).** Every posting is an immutable event with a unique source id. Balances are
  views over events. Every financial action requires a preview, human confirmation and an unchanged preview digest.

## 5. Evaluation

All datasets are synthetic and split by template or thread. Final numbers come from
`ai-eval/results/final/` and were reproduced from a clean run with identical output
(`docs/testing/ai-verification.md`).

| RQ | Question | Result | Gate |
|---|---|---|---|
| RQ1 | Extraction accuracy | EN held-out 97.0 % [93.8, 100]; AR text PDFs 98.9 %; AR scans 34.6 % | EN met; AR overall 60.9 % **not met** |
| RQ2 | Calibration | ECE 0.035; 0/260 high-confidence errors | met |
| RQ3 | Evidence | 100 % with evidence; IoU ≥ 0.5 for 95.2 % | metrics met; user part **[PENDING]** |
| RQ4 | Anomalies | F1 0.933, clean FPR 1.95 % | met |
| RQ5 | Duplicates | recall 0.990, precision 1.0 (exact-hash baseline recall 0.248) | met |
| RQ6 | PO matching | top-1 98.9 %, top-3 100 % | met |
| RQ7 | Forecasting | never worse than baseline (0/30 series) | met |
| RQ8 | Copilot | independent held-out intent accuracy 0.95 (EN 0.96, AR 0.94) | intent met; answer check open |
| RQ9 | Usability | **[PENDING]** UAT, n ≥ 6 | — |
| RQ10 | Mail classification | macro-F1 0.976 vs 0.806 keyword baseline | met |
| RQ11 | Bilingual matching | cross-language recall@1 98.7 % (rules 94.7 %); auto precision 100 %; 37/37 no-answer groups not associated | met |
| RQ12 | Ledger correctness | 0 invariant failures over 20 seeded random sequences and deterministic suites | met |
| RQ13 | Workload reduction | **[PENDING]** user study | — |
| RQ14 | Connector reliability (simulated) | 1,000 messages / 100 threads: 0 duplicates or losses after a crash, restarts, retries and a full replay | met (simulated only) |

**System testing.** On 2026-12-15 the automated suites passed: database, AI, backend,
integration/security, contract and frontend (`docs/testing/test-report.md`). A local load
baseline gave API p95 of 36–75 ms. Production-scale load tests are **[PENDING]**.

## 6. Limitations

* Synthetic data only. No team-made (D3) documents or real company data.
* Arabic scanned documents are weak without the Tesseract Arabic language pack in the runtime image.
* The bilingual embedder is a built-in concept lexicon, and the D10 items come from the same lexicon,
  so the cross-language gain is optimistic.
* Mail and ETA connectors are verified against simulators only. No live or sandbox provider access was authorised.
* The usability and workload studies have not been run yet. With n ≈ 6 they would be exploratory.

## 7. Ethics and privacy

Fictional data only. Processing stays offline by default, and documents are never sent to an external AI service.
Mail connectors request read-only scopes. The tax connector has no write path. Participants in
the planned study give informed consent, and only initials are recorded. We make no claim of legal compliance.

## 8. Conclusion

*[Write after RQ9/RQ13 results; keep claims within the table above.]*

## References

*[M2 to complete.]*
