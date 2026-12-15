# UGRF abstract (draft for team review)

**Title:** DocFlow AI: Explainable Bilingual Document Intelligence and Email-to-Order
Reconciliation for Small Businesses

**Authors:** M1–M6 (names, in the order agreed by the team) · Supervisor: (name)

**Keywords:** document AI, Arabic OCR, explainability, invoice–PO matching,
reconciliation ledger, multi-tenant security

**Abstract (231 words; limit 250)**

Small companies in Egypt still reconcile purchase orders, invoices and payments by hand,
across e-mail attachments in English and Arabic. We present DocFlow AI, a multi-tenant web
system that extracts invoice and purchase-order data, explains every value with highlighted
source evidence, and keeps an auditable ledger of how much of each order has been invoiced
and paid. Extraction combines rules with a layout-aware candidate ranker and calibrated
confidence. On held-out English layouts it reaches 97.0 % header accuracy, with expected
calibration error 0.035 and no wrong value among 260 high-confidence predictions. Arabic
text PDFs reach 98.9 %, but scanned Arabic remains weak (34.6 %), which we report as a
limitation. A bilingual hybrid matcher links invoices to orders (98.7 % cross-language
recall@1), and it never associates documents automatically when the evidence is ambiguous
(37/37 no-answer cases). Mail classification reaches macro-F1 0.976 against a keyword
baseline of 0.806. A copilot answers English and Arabic questions in read-only mode (0.95
intent accuracy on an independent set). The reconciliation ledger is append-only. Property
tests over random invoice and credit sequences found no difference between the displayed
balances and an independent recomputation. Security relies on PostgreSQL row-level
isolation, role-based approval with separation of duties, two-factor authentication and a
hash-chained audit log. All datasets are synthetic, and the e-mail and tax-authority
connectors are verified only against simulators. A user study is planned and not yet run.

*Every number is traced in `evidence-pack.md`. Recount the words after any edit.*
