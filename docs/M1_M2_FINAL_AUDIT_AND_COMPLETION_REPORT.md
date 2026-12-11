# DocFlow AI — M1 Database + M2 AI/OCR — Final Audit and Completion Report

Date: 2026-12-11. Scope: DB-02 (M1) and AI-02 (M2) of the UGRF integrated final
task files, plus the AI/OCR ↔ database integration seam.

No Git or GitHub operation was performed while producing this report: no Git
command was run (not even read-only), `.git/` and `.github/` were not opened, and
every change was left as an ordinary local file.

---

## INITIAL AUDIT (recorded before any fix)

### How the audit was done

* All 44 migrations (`001`–`137`), seeds, scripts, DB tests, DB docs, the AI
  contract (`ai/schemas.py`, `ai/extraction_v2.py`), the intelligence outputs
  (`ai/intelligence/*`) and the backend persistence path
  (`backend/app/integrations/real_ai_adapter.py`,
  `backend/app/repositories/postgres_*`) were read and compared against
  DB-02-A…T and AI-02-A…S.
* A **disposable PostgreSQL 18.6 cluster** (scratch folder, port 55432, trust
  auth on 127.0.0.1 only, superuser `docflow_test`) was used for every database
  run. Your own PostgreSQL service and credentials were not touched.
* `dbmate` is not installed and the repository acceptance scripts call `git`.
  They were therefore driven by a git-free wrapper that replaces the dbmate
  binary with an in-process, dbmate-compatible runner (one transaction per
  migration, `schema_migrations` bookkeeping, `down` = roll back the latest) and
  answers the scripts' `git` queries with fixed strings without running Git.

### Baseline measured before any change

| Check | Result |
|---|---|
| `pytest database/tests` on a freshly migrated DB (44 migrations) | **85 passed** |
| DB-02 acceptance review (`db02_acceptance_review.py`, git-free driver) | all PASS: RLS forced on 49 tenant tables, 13 invoker views, app-role isolation, 1,000-row audit chain + tamper detection, 80 concurrent audit inserts, 2 concurrent job claims, demo SQL (400 invoices, 120 POs, 500k PO balance), 10k-document EXPLAIN targets, 44-migration up/down/up. WARN: server is PostgreSQL 18, not 16 |
| `backend` pytest against the migrated v2 DB | **6 failed** / 375 passed |
| QA `tests/integration tests/security` against the migrated v2 DB | **1 failed, 66 errors** / 2 passed |

### Findings

Severity: Critical = breaks the product or financial correctness; High = a
mandatory requirement is missing or wrong; Medium = partially met; Low =
documentation/evidence.

| ID | Module | Requirement | What was missing or wrong | Severity | Files affected | Planned correction |
|---|---|---|---|---|---|---|
| M1-01 | M1↔M3 integration | DB-02-A, §6.1 | Migration 100 promotes the first ADMIN of every company to `OWNER` (correct per spec), but the backend's `UserRole` only knows ADMIN/EMPLOYEE. Registration and login crash with `'OWNER' is not a valid UserRole`. With the v2 schema applied, 5 backend tests fail and the entire QA integration/security suite errors | Critical | `backend/app/schemas/auth.py`, `core/security.py`, `api/workspace.py`, `services/auth_service.py`, `repositories/postgres_workflow_repository.py` | Minimal compatibility: accept OWNER/MANAGER; OWNER keeps every ADMIN power, MANAGER gets none until BE-02-A. The frontend change goes to M4 as a handoff |
| M1-02 | M1↔M3 integration | DB-02 schema v2 | The backend ORM read mappings do not list the v2 columns, so `test_mappings_match_migrated_columns` fails | Medium | `backend/app/db/models.py` | Map every migrated column |
| M1-03 | M1 | DB-02-D, §6.4 | `company_settings` defaults are `dual_approval_threshold = 100000` and `duplicate_window_days = 90`; the spec says 50,000 and 3 | Medium | `104_company_settings.sql` | New migration: correct defaults and reset rows that were never edited (`updated_by IS NULL`) |
| M1-04 | M1↔M2 | §6.13 | Document type `UNKNOWN` is missing from `ck_documents_type`, but the AI classifier returns `UNKNOWN` when it is not confident | Medium | `128_canonical_po_versions.sql` | Add `UNKNOWN`; keep it out of the ledger |
| M1-05 | M1 | DB-02-H §4, F-21 | `jobs_claim_next` and `jobs_requeue_stuck` only see jobs of the tenant already set in `app.company_id`. A worker cannot know the tenant before it claims a job, so a durable cross-tenant worker is impossible | High | `110_row_level_security.sql` | Claim and requeue across tenants when no context is set; keep the tenant filter when it is set; add a DEAD transition for exhausted QUEUED jobs |
| M1-06 | M1↔M2 | DB-02-F, AI-02-E, §6.7 | AI contract v2 cannot be stored without loss. `extraction_evidence` requires a bbox, so `NO_EVIDENCE`/`MISSING` fields cannot be stored. There is no storage for the field value, method or reasons, nor for run metadata (contract version, OCR engine, OCR/missing languages, model versions, review flags, warnings) and no writer. The backend only keeps `documents.ai_raw`, which re-processing overwrites, so extraction history is lost | High | `121_extraction_v2.sql`, backend repository | Extraction-run and field-result tables, an `ai_store_extraction()` writer, a backend call on every extraction |
| M1-07 | M1↔M3 | DB-02-F, A8 | `field_corrections` is never written: the backend manual-edit path keeps no AI-vs-human history | High | backend `save()` path | `ai_record_correction()` + backend call on manual edits |
| M1-08 | M1↔M2 | DB-02-P, §6.16 | `matching_candidates` lacks raw score, reasons, anchors, proposed line links, rank and the AI recommendation of the `MatchingCandidate` contract, and its rows can be updated or deleted even though they are meant to be immutable | Medium | `132_matching_allocations.sql` | Add the columns + an immutability trigger |
| M1-09 | M1 | DB-02-P, §6.16 | Posted allocations from one invoice line can exceed that line's quantity and amount (no atomic eligibility check), and the same goes for credit lines | High | `132`, `136` | Guard: sum of POSTED allocations ≤ source line quantity and amount, with the source line row-locked |
| M1-10 | M1 | DB-02-Q | **Double counting:** one posted allocation can be written to the ledger twice under two different `source_event_id`s, and both are counted | Critical | `133_reconciliation_ledger.sql` | At most one INVOICE/CREDIT event and one REVERSAL per allocation |
| M1-11 | M1 | DB-02-Q | `REVERSAL` and `CORRECTION` ledger events accept any amount or sign | High | `133`, `136` | A reversal must exactly negate the posted event; a correction must keep the allocation's running total inside its bounds |
| M1-12 | M1 | DB-02-R, §6.17 | Payments can be recorded against unapproved invoices and above the outstanding amount | High | `134_fulfilment_payment_lifecycles.sql` | Payment guard: approved invoice, total paid ≤ gross − credits, serialized by row lock |
| M1-13 | M1 | DB-02-R, §6.17 | The four lifecycle statuses (execution, invoicing, payment, document) are not derived anywhere, and invoices have no due date, so OVERDUE cannot be computed | High | `134`, `135` | `invoices.due_date`; lifecycle views for POs and invoices |
| M1-14 | M1 | DB-02-T | No routine purges or redacts mailbox content and cursors after a disconnect or retention request | Medium | `127_external_provenance.sql` | `connection_purge_content()` that keeps approved financial records |
| M1-15 | M1 | F-05, §6.4 | An anomaly can be RESOLVED or DISMISSED without a resolution note | Medium | `123_anomaly_flags.sql` | Require a note for non-OPEN rows |
| M1-16 | M1↔M2 | F-33, AI-02-N | AI classification results (label, probabilities, confidence, review decision, evidence spans, model version) have no storage; only free text in `email_messages.classification` | Medium | `127` | `ai_classifications` table + a mapping from AI labels to `doc_type` |
| M1-17 | M1 | DB-02-J | The demo generator has no Arabic supplier names; the A1–A8 labels are all `HIGH` and not backed by data patterns; there are no duplicate, seasonality, price-increase, split-invoice, comment or unmatched scenarios; previews are one-line PDFs; there is no `make demo-reset` and no database-level determinism check | Medium | `database/seeds/demo/build_demo.py`, `Makefile` | Rebuild the scenarios, add realistic previews, a reset script, a Makefile target and a determinism test |
| M1-18 | M1 | DB-02 §9.8 | No pytest test covers the analytics views (monthly spend, supplier summary, item price history, approval turnaround, extraction quality, anomaly summary, order workspace, exceptions, timeline), notifications, comments/archive, job DEAD/requeue, anomaly flags, suggestions or connections. RLS on every table is tested only by the acceptance script | Medium | `database/tests/` | New tests with hand-calculated expected numbers |
| M1-19 | M1 | DB-02-K | `database/docs/performance.md` says no measurements were taken | Low | docs | Record the measured app-role EXPLAIN timings |
| M1-20 | M1 | DB-02-L | `docs/database` lacks the RLS, audit, performance and migration-guide documents; the ERD and data dictionary are v1; `database/README.md` and `known-gaps-and-gates.md` still say the SQL was never run | Medium | `docs/database/*`, `database/*.md` | Write or refresh the documents; ERD v2 source + PNG |
| M1-21 | M1↔M2 | DB-02-I | `v_extraction_quality` counts evidence rows, so fields without evidence are invisible and multi-box fields are counted twice | Low | `130_analytics_views.sql` | Rebuild it on the new field-result table |
| M1-22 | M1 | DB-02 §9.3 | Acceptance must run on PostgreSQL 16; only 18 is available locally | — | — | BLOCKED: M5 CI (PostgreSQL 16 service) |
| M2-01 | M2 | AI-02-C, F-02 | Tesseract `ara` was reported BLOCKED. It can be installed safely in an isolated `TESSDATA_PREFIX` folder from the official Debian package (not GitHub), so it is locally solvable | High | — | Install into scratch tessdata; measure real Arabic OCR |
| M2-02 | M2 | AI-02 §10.8 #3 | No test covers the positive path of real Arabic OCR; only the missing-model path is tested | Medium | `ai/tests/` | Add a test that runs whenever `ara` is installed |
| M2-03 | M2 | AI-02-L | `evaluate_final.py` cannot record which OCR models produced a run, and cannot write a run with another OCR language set without overwriting `results/final` | Low | `ai-eval/evaluate_final.py` | `--out` + `ocr_environment.json` |
| M2-04 | M2↔M1 | AI-02-N, §6.13 | Classifier labels (`PURCHASE_ORDER`, …) and DB `doc_type` (`PO`) use different vocabularies, and no mapping is defined | Medium | — | Mapping function in SQL + test |
| M2-05 | M2↔M1 | F-05/F-06/F-36 | There is no tested path from the AI anomaly, duplicate and matching outputs to `anomaly_flags`, `duplicate_flags` and `matching_candidates` | Medium | — | Integration tests that persist real AI outputs |

---

## A. Requirements originally missing

The following were absent before this work, not merely buggy. Details are in the audit table above.

| ID | Requirement | What was missing |
|---|---|---|
| M1-04 | §6.13 | `UNKNOWN` document type for low-confidence classification |
| M1-06 | DB-02-F, AI-02-E | Lossless storage of AI contract v2: run metadata, per-field value, method, reasons, confidence, evidence-less fields, extraction history |
| M1-07 | DB-02-F, A8 | Any writer of `field_corrections`, i.e. no AI-vs-human edit history |
| M1-08 | DB-02-P | Score, reasons, anchors, rank and recommendation on `matching_candidates`; immutability |
| M1-13 | DB-02-R | `invoices.due_date`; derived execution/invoicing/payment/document statuses; OVERDUE |
| M1-14 | DB-02-T | Purge or redaction of mailbox content after disconnect or retention |
| M1-16 | DB-02-M, AI-02-N | Storage for AI classification results |
| M1-17 | DB-02-J | Arabic suppliers, data-backed A1–A8, duplicate, seasonality and unmatched scenarios, real previews, `make demo-reset`, determinism test |
| M1-18 | DB-02 §9.8 | Tests for analytics views, notifications, comments, DEAD/requeue, anomaly flags, connections and per-table RLS |
| M1-19 | DB-02-K | Measured query timings |
| M1-20 | DB-02-L | v2 ERD image, current README and gaps documents, docs index |
| M2-02 | AI-02 §10.8 #3 | A test of the positive Arabic OCR path |
| M2-03 | AI-02-L | Record of OCR models per evaluation run; non-overwriting output folder |
| M2-04 | AI-02-N | Classifier-label → `doc_type` mapping |
| M2-05 | F-05/F-06/F-36 | Tested persistence of AI anomaly, duplicate and matching outputs |

## B. Implementations that were present but incorrect

| ID | Observed behaviour | Root cause | Fix | Verification |
|---|---|---|---|---|
| M1-01 | Register and login crashed with `'OWNER' is not a valid UserRole` on the v2 schema. 6 backend tests failed and 66 QA tests errored | Migration 100 (correct per spec) promotes the first user to OWNER, but the backend enum knew only ADMIN/EMPLOYEE | OWNER and MANAGER added to `UserRole`. OWNER keeps every ADMIN power in `security.py`, `workspace.py` and `auth_service.py`. QA tests detect the schema (`registrant_role`) | Backend 382/382, QA 69/69 |
| M1-02 | `test_mappings_match_migrated_columns` failed | ORM models predated the v2 columns | All v2 columns mapped (`server_default=FetchedValue()` for DB defaults) | Backend suite |
| M1-03 | Settings defaults 100,000 / 90 days | Wrong constants in migration 104 | Migration 138 sets 50,000 / 3 and resets rows never edited (`updated_by IS NULL`). The old test that asserted 90 was corrected to the spec | `test_security_workflow_v2`, `test_final_integrity_v2` |
| M1-05 | A worker with no tenant context claimed nothing. Exhausted QUEUED jobs stayed forever | RLS filter in `jobs_claim_next`/`jobs_requeue_stuck` applied unconditionally | Cross-tenant claim and requeue when no context is set. Tenant filter kept when it is set. DEAD transition. New `jobs_complete`, and `jobs_fail` with 2^n-minute backoff | Integrity tests + acceptance "two concurrent workers claim one job" |
| M1-09 | Posted allocations from one invoice or credit line could exceed the line amount | No aggregate check at POST time | `docflow_allocation_post_guard` locks the source line and requires Σ POSTED `net_amount` ≤ line total. Quantities are deliberately not compared, because source lines carry no UOM (a 1-lot line can feed 1.5 EA on a PO line). An interim quantity check broke this valid demo case and was removed | `test_final_integrity_v2` over-allocation test; demo D11 still 200,000 |
| M1-10 | One allocation could be posted to the ledger twice under different `source_event_id`s, so it was double counted | Uniqueness was on the event id, not on the allocation | `ux_ledger_one_posting_per_allocation`, `ux_ledger_one_reversal_per_allocation` | Integrity tests (unique violation) |
| M1-11 | REVERSAL/CORRECTION accepted any amount or sign | No relational check against the original posting | `docflow_ledger_adjustment_guard`: a reversal equals −posting exactly; a correction stays within [0, posting]; no correction after a reversal | Integrity tests |
| M1-12 | Payments accepted on unapproved invoices and above the balance | Guard checked only currency and positivity | New `docflow_payment_guard`: APPROVED only; Σ paid ≤ total − credited; invoice row locked | Integrity tests + AI↔DB test "payment exact" |
| M1-15 | Anomalies could be RESOLVED/DISMISSED without a note | Missing constraint | CHECK (added `NOT VALID`, then validated) | Analytics + integrity tests |
| M1-17 | Demo labelled all A1–A8 as HIGH, and the labels did not match the data | Labels were hard-coded and severities were not taken from `ai/intelligence/anomalies.py` | Generator rewritten: each code is produced by a data pattern that satisfies its rule, severities come from the AI `CODES`, and flags are stored through `ai_store_anomalies` | `test_demo_seed` (6 tests) re-checks each rule against the generated rows |
| M1-21 | `v_extraction_quality` ignored evidence-less fields and double-counted multi-box fields | Built on `extraction_evidence` rows | Rebuilt on `extraction_field_results` | `test_analytics_views_v2`, ≤ 4.14 ms |
| M2-01 | Arabic OCR reported as BLOCKED | Assumed that installing `ara` required GitHub | `ara.traineddata` installed into an isolated `TESSDATA_PREFIX` folder from a non-GitHub source; evaluation re-run once | `ai-eval/results/final_with_ara/`: held-out Arabic 79.7%, **gate still FAILS** (section G) |
| M2-03 | `ocr_environment` swallowed every exception | `except Exception` | Narrowed to `(OSError, RuntimeError)`; `--out` + `ocr_environment.json` | AI suite |

## C. Issue register

| Issue ID | Module | Original problem | Fix implemented | Files modified | Tests run | Final status |
|---|---|---|---|---|---|---|
| M1-01 | M1↔M3 | OWNER crashed backend | OWNER/MANAGER support | `backend/app/schemas/auth.py`, `core/security.py`, `api/workspace.py`, `services/auth_service.py`, `repositories/postgres_workflow_repository.py`, `tests/integration/test_auth_integration.py` | backend, QA | FIXED (frontend: M4 handoff) |
| M1-02 | M1↔M3 | ORM missing v2 columns | Columns mapped | `backend/app/db/models.py` | backend | FIXED |
| M1-03 | M1 | Wrong settings defaults | Migration 138 | `138_…sql`, `database/tests/test_security_workflow_v2.py` | DB | FIXED |
| M1-04 | M1↔M2 | No `UNKNOWN` type | Constraint + `docflow_doc_type_for_label` | `138_…sql` | DB | FIXED |
| M1-05 | M1 | Worker cannot claim cross-tenant | Claim/requeue/complete/fail/DEAD | `138_…sql` | DB, acceptance | FIXED |
| M1-06 | M1↔M2 | AI v2 not storable | `extraction_runs`, `extraction_field_results`, `ai_store_extraction`, backend `store_ai_result` | `138_…sql`, `postgres_workflow_repository.py`, `backend/tests/test_workflow_release.py`, `backend/tests/test_postgres_workspace.py` | DB, AI↔DB, backend | FIXED |
| M1-07 | M1↔M3 | No correction history | `ai_record_correction`, `v_ai_correction_feed`, backend `record_corrections` | same | DB, AI↔DB, backend | FIXED |
| M1-08 | M1↔M2 | Candidates incomplete/mutable | Columns + immutability + `ai_store_match_candidates` | `138_…sql` | DB, AI↔DB | FIXED |
| M1-09 | M1 | Over-allocation | Amount guard with row lock | `138_…sql` | DB, acceptance | FIXED |
| M1-10 | M1 | Double ledger posting | Unique indexes | `138_…sql` | DB | FIXED |
| M1-11 | M1 | Unbounded reversal/correction | Adjustment guard | `138_…sql` | DB | FIXED |
| M1-12 | M1 | Overpayment / unapproved payment | Payment guard | `138_…sql` | DB, AI↔DB | FIXED |
| M1-13 | M1 | No lifecycles / due date | `due_date`, `v_invoice_payment_status`, `v_po_lifecycle_status` | `138_…sql` | DB | FIXED |
| M1-14 | M1 | No mailbox purge | `connection_purge_content` | `138_…sql` | DB | FIXED |
| M1-15 | M1 | Resolution note optional | CHECK constraint | `138_…sql` | DB | FIXED |
| M1-16 | M1↔M2 | No classification storage | `ai_classifications`, `ai_store_classification` | `138_…sql` | DB, AI↔DB | FIXED |
| M1-17 | M1 | Weak demo | New generator, reset script, Makefile target | `database/seeds/demo/build_demo.py`, `generated_seed_2026.sql`, `database/scripts/demo_reset.py`, `Makefile` | `test_demo_seed`, acceptance, `demo_reset` | FIXED |
| M1-18 | M1 | Untested views and tables | 46 new DB tests | `database/tests/test_final_integrity_v2.py`, `test_ai_db_integration.py`, `test_analytics_views_v2.py`, `test_demo_seed.py` | DB | FIXED |
| M1-19 | M1 | No measured performance | Measured timings | `database/docs/performance.md` | acceptance EXPLAIN | FIXED |
| M1-20 | M1 | Stale or missing docs | Docs refreshed, ERD v2 PNG, index | `database/README.md`, `database/docs/{known-gaps-and-gates,data-dictionary-v2,demo-accounts,migration-guide-v2,erd-source-v2.mmd}`, `docs/database/README.md`, `docs/database/erd-v2.png` | visual check of PNG | FIXED |
| M1-21 | M1↔M2 | Quality view wrong | Rebuilt view | `138_…sql` | DB | FIXED |
| M1-22 | M1 | PostgreSQL 16 acceptance | — | — | — | BLOCKED (M5 CI) |
| M2-01 | M2 | Arabic OCR | `ara` installed locally; evaluated | `docs/ai/arabic.md`, `docs/ai/limitations.md`, `ai-eval/results/final_with_ara/` | evaluation, OCR tests | FIXED locally; **accuracy gate FAIL** |
| M2-02 | M2 | No positive Arabic OCR test | New test | `ai/tests/test_extraction_v2.py` | OCR subset with `ara` | FIXED |
| M2-03 | M2 | Evaluation provenance | `--out`, `ocr_environment.json`, narrowed except | `ai-eval/evaluate_final.py` | AI suite | FIXED |
| M2-04 | M2↔M1 | Label vocabulary mismatch | SQL mapping + test | `138_…sql` | DB, AI↔DB | FIXED |
| M2-05 | M2↔M1 | Intelligence outputs not persisted | `ai_store_anomalies/duplicates/match_candidates` + real-output tests | `138_…sql`, `test_ai_db_integration.py` | AI↔DB | FIXED |

## D. Requirement checklist

PASS = met before this work and re-verified now; FIXED = corrected or completed in this work and verified; FAIL = verified not met; BLOCKED = cannot be verified here.

### M1 (DB-02)

| Req | Title | Status | Evidence |
|---|---|---|---|
| DB-02-A | Four roles and Owner rule | FIXED | DB tests; backend + QA now accept OWNER (frontend → M4) |
| DB-02-B | User security, profile, sessions | PASS | DB tests, QA auth/security |
| DB-02-C | Tamper-evident audit log | PASS | 1,000-row chain + tamper; 80 concurrent writers |
| DB-02-D | Settings and approval workflow | FIXED | defaults 50,000/3; revision bump + `v_current_approval_steps` |
| DB-02-E | Jobs, notifications, document management | FIXED | cross-tenant claim, backoff, DEAD; notification/comment RLS tests |
| DB-02-F | Extraction v2 persistence | FIXED | lossless round trip of real pipeline output |
| DB-02-G | Suppliers and intelligence results | FIXED | anomaly/duplicate storage, resolution note |
| DB-02-H | RLS and database roles | PASS | 52 tables forced RLS, app-role isolation, owner check |
| DB-02-I | Analytics views and dashboard v2 | FIXED | 8 hand-calculated view tests |
| DB-02-J | Demo, performance dataset, backup scope | FIXED | deterministic demo, A1–A8 data-backed, reset 3.0 s (backup of roles → M5) |
| DB-02-K | Query optimization and integrity | FIXED | measured: max 6.17 ms (10k docs, app role) |
| DB-02-L | Documentation | FIXED | docs refreshed, ERD v2 PNG |
| DB-02-M | Mail accounts, cursors, provenance | FIXED | provenance tests PASS; classification storage added |
| DB-02-N | Canonical types, evidence, PO revisions | FIXED | `UNKNOWN` added; PO revision tests PASS |
| DB-02-O | ETA records, statuses, credit notes | PASS | DB tests |
| DB-02-P | Hybrid matching candidates, decisions, allocations | FIXED | candidate fields + immutability, over-allocation guard |
| DB-02-Q | Immutable ledger and financial integrity | FIXED | one posting/reversal per allocation, bounded adjustments |
| DB-02-R | Four lifecycles, payment/fulfilment, alerts | FIXED | lifecycle views, payment guard, due date |
| DB-02-S | Search, KPIs, performance datasets | PASS | 10k perf seed, EXPLAIN targets |
| DB-02-T | Retention, encryption references, migrations, ERD | FIXED | purge routine, 45-migration up/down/up, ERD v2 |
| Release gate | Acceptance on PostgreSQL 16 | BLOCKED | only 18.6 available (M5 CI) |

### M2 (AI-02)

| Req | Title | Status | Evidence |
|---|---|---|---|
| AI-02-A | Datasets, renderer, protocol | PASS | D1/D2 match manifests |
| AI-02-B | Layout-aware ranker | PASS | D0 100%, D1 98.6%, D0 gate PASS |
| AI-02-C | Arabic and English OCR and extraction | **FAIL** (gate) | held-out Arabic 79.7% < 85% with `ara`; text PDFs 100%; Docker images lack `ara` (M5) |
| AI-02-D | Confidence calibration | PASS | `rq2_calibration.json`, AI suite |
| AI-02-E | Evidence and explanations | PASS | AI suite; evidence now stored losslessly |
| AI-02-F | Duplicate detection | PASS | AI suite; DB round trip |
| AI-02-G | Fraud and anomaly detection | PASS | AI suite; A8 from DB correction feed |
| AI-02-H | Matching and supplier intelligence | PASS | AI suite |
| AI-02-I | Forecasting and spending | PASS | AI suite |
| AI-02-J | Copilot | PASS | AI suite; read-only against DB verified |
| AI-02-K | AI performance | PASS | `performance.json` |
| AI-02-L | Evaluation and report | FIXED | OCR provenance, separate output folder |
| AI-02-M | Documentation | FIXED | `arabic.md`, `limitations.md` with measured results |
| AI-02-N | Email/thread classifier | FIXED | label → `doc_type` mapping, storage |
| AI-02-O | Unified extraction (mail, XLSX, Arabic, mixed) | PASS | AI suite |
| AI-02-P | Semantic matching proposals | FIXED | proposals stored, never posted, human confirm posts |
| AI-02-Q | PO events, credit notes | PASS | AI suite |
| AI-02-R | Lifecycle signals, Copilot extension | PASS | AI suite |
| AI-02-S | D9/D10 research, reproducibility | PASS | AI suite, evaluation |

### AI/OCR ↔ database integration

| # | Requirement | Status | Test |
|---|---|---|---|
| I-1 | AI output saved without loss | FIXED | `test_ai_db_integration`, backend `test_real_ai_run_and_human_corrections_are_persisted` |
| I-2 | Stored results retrievable (fields, evidence, metadata) | FIXED | `v_document_ai_fields` round trip |
| I-3 | Human edits keep AI-vs-human history | FIXED | correction feed → A8 |
| I-4 | Tenant isolation of AI data | FIXED | RLS tests under `docflow_app` |
| I-5 | AI cannot create confirmed financial transactions | FIXED | candidates stored, zero postings until human CONFIRM |
| I-6 | Copilot cannot write | FIXED | `docflow_readonly`, READ ONLY transaction, write refused |
| I-7 | Amounts consistent across AI, ledger, payments | FIXED | allocation/payment sums exact |
| I-8 | Backend adapter output storable | FIXED | `map_ai_output` payload stored |
| I-9 | Classifier labels map to `doc_type` | FIXED | mail classifier test |
| I-10 | Anomalies and duplicates persisted | FIXED | round-trip tests |

## E. Integration interfaces (migration 138)

| Interface | Signature | Caller | Notes |
|---|---|---|---|
| `ai_store_extraction` | `(document_id uuid, payload jsonb, actor uuid = NULL) → uuid` (run id) | backend `store_ai_result` in `finish_processing`; M3 worker | Accepts nested v2, flat and v1 payloads; append-only history; does not overwrite a human-corrected `po_reference` |
| `ai_record_correction` | `(document_id uuid, field_name text, human_value text, actor uuid) → uuid` | backend `record_corrections` in `save()` | NULL when there is no run or the value is unchanged |
| `v_ai_correction_feed` | view | `ai.intelligence.anomalies` (A8 input) | invoker security |
| `v_document_ai_fields` | view | API/frontend detail pages | latest run per document |
| `ai_store_classification` | `(subject_kind text, subject_id uuid, result jsonb) → uuid` | M3 mail import | uses `docflow_doc_type_for_label` |
| `ai_store_anomalies` | `(document_id uuid, result jsonb) → int` | M3 after `anomalies.detect` | — |
| `ai_store_duplicates` | `(document_id uuid, matches jsonb) → int` | M3 after duplicate check | — |
| `ai_store_match_candidates` | `(invoice_id uuid, candidates jsonb, decision jsonb = NULL) → int` | M3 after `hybrid_matching.rank/decide` | never posts allocations |
| `jobs_claim_next` / `jobs_complete` / `jobs_fail` / `jobs_requeue_stuck` | `(worker text)` / `(job uuid)` / `(job uuid, error text) → status` / `(interval) → bigint` | M3 worker | cross-tenant when no `app.company_id` |
| `connection_purge_content` | `(connection uuid, actor uuid, reason text) → jsonb` | M3/M5 retention | keeps approved financial records |
| `v_invoice_payment_status`, `v_po_lifecycle_status` | views | M3/M4 lifecycle screens | OVERDUE from `due_date` |
| Backend role compatibility | `UserRole` ∋ OWNER, MANAGER | M4 frontend | frontend must treat OWNER as admin |

## F. Commands and results (final run, 2026-12-11)

Every command used the disposable PostgreSQL 18.6 cluster on `127.0.0.1:55432`. Production data was not touched.

| Command | Result |
|---|---|
| Fresh `docflow_m1_test` (drop/create, 45 migrations up) + `pytest database/tests` | **131 passed** (baseline 85) |
| Re-migrate, then `cd backend && pytest tests` | **382 passed** (baseline 6 failed / 375 passed) |
| `pytest tests/integration tests/security` | **69 passed** (baseline 1 failed, 66 errors, 2 passed) |
| DB-02 acceptance review (`db02_acceptance_review.py`, Git-free driver, `docflow_ai_test`) | **15 PASS, 2 WARN, 0 FAIL**. WARN 1: PostgreSQL 18 not 16. WARN 2: populated downgrade below 128 blocked by design. Includes 45-migration up/down/up, 52 RLS tables, 18 invoker views, demo SQL, 10k EXPLAIN (max 6.17 ms) |
| `python database/scripts/demo_reset.py --url …/docflow_ai_demo` | **PASS in 3.0 s** (limit 120 s): 2 companies, 400 invoices, 120 POs, A1–A8, D11 = 200,000 |
| `pytest ai/tests` (`DOCFLOW_ENABLE_LLM=0`, no API key) | **1171 passed, 5 skipped**: 3 live-Gemini (opt-in), 1 positive-`ara` (no `ara` in default env), 1 documented blank-PDF case. No network calls |
| `TESSDATA_PREFIX=<eng+ara+osd> pytest ai/tests -m ocr` | **16 passed, 1 skipped** (the missing-`ara` mirror test) |
| `python ai-eval/evaluate_final.py --out ai-eval/results/final_with_ara` (with `ara`) | held-out Arabic **79.7%** (gate ≥ 85%: **FAIL**); D2 raster 56.1%; D0 gate PASS |
| `ruff check` on every new or changed Python file of this work | all checks passed (pre-existing findings in `evaluate_final.py` and `test_extraction_v2.py` untouched) |

Not run: Playwright e2e (`tests/e2e`), any PostgreSQL 16 run, Docker image builds, live Gemini, live Gmail and live ETA services.

## G. Remaining issues and owners

| Issue | Why it remains | Owner |
|---|---|---|
| PostgreSQL 16 acceptance (M1-22) | Only PostgreSQL 18.6 is installed locally; the acceptance must run in CI on 16 | M5 |
| Arabic held-out accuracy 79.7% < 85% (AI-02-C) | Measured once without tuning on test data. 34 of 53 errors are OCR `VALUE_NOT_IN_TEXT`: the OCR text lacks the value. Next steps: `tessdata_best` comparison, scan pre-processing; then a new evaluation round under the protocol | M2 |
| `tesseract-ocr-ara` missing in backend/worker/CI images | Dockerfiles are owned by M5 and could not be built here | M5 |
| Frontend checks `role === "ADMIN"` | OWNER accounts do not see admin screens (`src/App.tsx`, `src/context/AuthContext.tsx`, `src/pages/UsersPage.tsx`) | M4 |
| Worker must call `jobs_complete`/`jobs_fail` and the `ai_store_*` functions for anomalies, duplicates, candidates and classifications | Interfaces exist and are tested in SQL; the M3 worker loop does not call them yet. Extraction runs and corrections are already wired | M3 |
| DB role credentials, backups including roles, retention schedule calling `connection_purge_content` | Operations scope | M5 |
| Playwright e2e not run | Outside M1/M2 scope; needs the full stack | M6 |

## H. Summary

| Measure | Value |
|---|---|
| M1 requirements | **20 / 20** PASS or FIXED on PostgreSQL 18.6; release gate PostgreSQL 16 BLOCKED. Including the gate: 20 / 21 (95%) |
| M2 requirements | **18 / 19** PASS or FIXED (95%); AI-02-C FAIL on the Arabic accuracy gate |
| Integration | **10 / 10** FIXED and tested |
| Issues found / fixed | 27 found; 25 fixed; 1 BLOCKED (M1-22); 1 fixed locally but its accuracy gate fails (M2-01) |
| Tests | DB 131 passed; backend 382 passed; QA 69 passed; AI 1171 passed / 5 skipped; OCR+ara 16 passed / 1 skipped; acceptance 15 PASS / 2 WARN; 0 failures |
| M1 readiness | **READY for code review**; release **PENDING** (PostgreSQL 16 CI) |
| M2 readiness | **NOT READY** for release on Arabic scans (gate FAIL); English and Arabic text PDFs meet their gates |
| Overall | **PENDING**: not 100%. Remaining items are listed in G |
