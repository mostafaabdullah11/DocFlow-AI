# Reconciliation ledger invariants (QA-02-Q, F-37, F-39, F-45)

Each invariant the assignment requires, with the test that proves it and the
result measured on 2026-12-15 (disposable PostgreSQL 18.6, migrations 001–141).
"DB" means the test talks to PostgreSQL directly, with every test inside a
rolled-back transaction. "Service" means a backend unit test against the
in-memory ledger.

## 1. Invariants

| # | Invariant | Proof | Result |
|---|---|---|---|
| I-1 | Fixed example: 500,000 EGP PO + 150,000 + 200,000 invoices ⇒ 350,000 invoiced, 150,000 remaining, 70 % | DB `database/tests/test_ledger_properties_qa02.py::test_fixed_assignment_example_with_credit`, `test_finance_ledger_v2.py::test_split_invoice_po_balances_and_duplicate_replay`; Service `backend/tests/test_financial_operations.py`, `test_order_views.py` | Pass |
| I-2 | A 50,000 credit on that example ⇒ 300,000 net invoiced, 200,000 remaining | DB `test_fixed_assignment_example_with_credit` | Pass |
| I-3 | For random sequences of partial invoices and credits, the views equal an independent Decimal model **and** a raw sum over `reconciliation_events` (no view used) after every step | DB `test_random_ledger_sequences_keep_views_equal_to_raw_ledger[1..20]` (20 seeds, 2–6 steps each) | 20/20 pass |
| I-4 | `remaining = ordered − invoiced`; `progress = invoiced / ordered` (4 decimals) | same, checked after every step | Pass |
| I-5 | Each ledger event is posted at most once: replaying the same `source_event_id` is refused (`23505`) and changes nothing | DB I-3 tests + `test_split_invoice_…_duplicate_replay`; Service `backend/tests/test_live_ledger_api.py::test_idempotent_replay_does_not_post_again` | Pass |
| I-6 | An invoice without an allocation is not counted in the PO balance | DB I-3 tests (unmatched 99,999 EGP invoice) | Pass |
| I-7 | Over-invoicing is visible (negative remaining), not silently capped | DB `test_finance_ledger_v2.py::test_ledger_immutable_and_overinvoice_visibility` | Pass |
| I-8 | Posted ledger rows are immutable (UPDATE and DELETE refused) | DB I-3 tests (UPDATE) + `test_ledger_immutable_…` (DELETE, `23514`) | Pass |
| I-9 | Cross-currency allocation is rejected | DB `test_cross_currency_allocation_is_rejected` | Pass |
| I-10 | Invoice outstanding = invoiced − credits − verified payments; payment in another currency refused | DB I-3 tests (`v_invoice_outstanding` after every step), `test_payment_reduces_outstanding_only_with_evidence` | Pass |
| I-11 | Unpaid balance persists until a payment with evidence is confirmed | DB `test_payment_reduces_outstanding_only_with_evidence` | Pass |
| I-12 | Financial actions need a preview, a human verification flag, the unchanged preview digest and an authorised role; employees cannot preview or confirm | Service `test_live_ledger_api.py` (`test_confirmation_requires_human_verification`, `test_stale_financial_preview_cannot_be_confirmed`, `test_changed_amount_invalidates_preview`, `test_employee_cannot_*`) | Pass |
| I-13 | Accepted historical PO revisions stay immutable; only the effective version changes balances | DB `database/tests/test_final_integrity_v2.py`; Service `test_live_ledger_planning.py` | Pass |
| I-14 | Displayed totals equal the database ledger (API reads the views, no client-side arithmetic) | Service `test_order_views.py`; UI `frontend/src/pages/OrderIntelligencePage.test.tsx` renders server values | Pass (by design and tests); end-to-end UI check NOT RUN (E2E-14/QA-02-S) |
| I-15 | Simultaneous reviewer edits: the second confirmation with a stale revision is refused | Approval: `tests/integration/test_approval_v2.py::test_stale_revision_and_stale_progress_are_conflicts`; ledger: `test_stale_financial_preview_cannot_be_confirmed` | Pass |

## 2. Method notes

* **Independent recomputation.** `raw_invoiced()` sums `reconciliation_events.signed_gross`
  for the PO version and does not use `v_po_balance` or `v_po_line_balance`. The test
  model is plain Python `Decimal` arithmetic.
* **Property generation.** `hypothesis` is not a project dependency, so a seeded
  `random.Random(seed)` generates each sequence. A failing seed is shown in the test
  id and reproduces exactly.
* **Not covered yet**: variable units of measure and invoice-to-multiple-PO
  allocations in the generator (only one PO line with UOM `EA`), and replay of
  connector jobs (ETA/e-mail) arriving twice. These are planned generator extensions.

## 3. How to run

```bash
export DOCFLOW_TEST_DATABASE_URL=postgresql://postgres@127.0.0.1:55433/docflow_qa2_test   # *_test only
python -m pytest database/tests/test_ledger_properties_qa02.py database/tests/test_finance_ledger_v2.py -q
```
