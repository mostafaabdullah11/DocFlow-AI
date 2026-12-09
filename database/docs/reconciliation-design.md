# Matching and reconciliation — exact amounts and statuses

Migrations 132–136 add model suggestions, human decisions, immutable PO
versions, invoice/credit line allocations, an append-only reconciliation ledger,
confirmed fulfilment and payment events, exceptions and four independent
lifecycle status-event streams.

**No automatic posting:** an AI candidate has no monetary effect. A posted
allocation requires a matching human CONFIRM/MANUAL decision, authorized user,
matching tenant, currency, and currently effective PO version. Ledger insertion
again checks approval, line source type, currency, signed amounts and locks the
PO version row. `source_event_id + action + PO version` is unique per tenant to
prevent double counting on retries. Ledger and posted allocations are not editable;
correct through compensating events, not history deletion.

**Base formulas (per effective PO version):**

- ordered gross = `SUM(quantity*unit_price - discounts + taxes)`
- invoiced gross = `SUM(reconciliation_events.signed_gross)`
- remaining gross = `ordered_gross - invoiced_gross`; negative remains visible
- progress = `CASE WHEN ordered_gross = 0 THEN 0 ELSE invoiced_gross/ordered_gross END`
- verified invoice outstanding = `invoice_total - accepted_credits - verified_payments`

`v_po_line_balance` and `v_po_balance` are `security_invoker=true`. `v_invoice_outstanding`
contains separate invoiced/credited/paid/outstanding counters; it does **not**
assume a payment just because an email claimed payment. `v_order_workspace` provides
summary for an effective PO version.

**UGRF fixed case:** a 500,000 EGP effective PO with two accepted invoices of
150,000 + 200,000 EGP -> 350,000 invoiced, 150,000 remaining, 70.00% progress.
A following 50,000 EGP approved credit -> 300,000 net invoiced, 200,000 remaining;
verified payment changes invoice outstanding but NOT PO invoicing progress.

Revision guard in migration 136 rejects deactivating a version with a nonzero
ledger balance, requiring compensating entries before switching the effective
version. The E2E change-impact preview belongs to M3/M4; no UI is in this bundle.

**Known acceptance gap:** full concurrent financial posting, multi-currency FX
rules, property-based reversal arithmetic, tax and credit dispute workflows, and
complete D9–D12 match-evaluation fixtures require M3/M6 review and PostgreSQL 16
execution. See `known-gaps-and-gates.md`.
