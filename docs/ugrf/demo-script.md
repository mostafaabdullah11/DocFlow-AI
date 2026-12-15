# UGRF demo script (QA-02-K, assignment §17.2)

Ten to twelve minutes. Storyline, pages, accounts, expected results, timing and fallback.
**Status: script ready; rehearsals NOT RUN** (record them in §5).

## 1. Setup (before the session)

| Item | Value |
|---|---|
| Environment | production demo company if available; otherwise the offline kit (`docs/ugrf/offline-demo.md`, `devops/scripts/predemo-check.ps1`) |
| Data | `make demo-reset DEMO_DATABASE_URL=…/docflow_demo` (`database/README.md` H.6) — refuses non-`_demo`/`_test` databases |
| Accounts | `demo-0-0@example.invalid` (Owner, Nile Valley Trading), `demo-0-2@…` (Manager), `demo-0-3@…` (Employee), `demo-1-0@…` (Owner, Delta Office Supplies). Demo-only password in H.6; never used elsewhere |
| 2FA | Authenticator app pre-enrolled on the demo phone for `demo-0-0` |
| Screens | browser at 125 % zoom, second tab with Grafana (if the VM exists), slides with screenshots as last fallback |
| Labels | every mail/ETA source on screen shows **MOCK**; say "simulated" aloud |

## 2. Storyline

| # | Time | Action (page) | Expected result | Say |
|---|---|---|---|---|
| 1 | 0:00–1:00 | Sign in as `demo-0-0` with TOTP (`/login`) → `/email` → show the demo mailbox connection, readiness **MOCK_VERIFIED**, sync settings | Connection listed as simulated, read-only scope | "We never ask for write access; this is a simulated mailbox." |
| 2 | 1:00–2:30 | `/email` → open the demo thread → classification labels and evidence for the bilingual PO (body + XLSX quote), PDF amendment, invoice in the body | Labels PO / QUOTATION / AMENDMENT / INVOICE with evidence snippets | RQ10: macro-F1 0.976 vs 0.806 |
| 3 | 2:30–4:00 | Open the invoice "Supply and Installation of 5 Steel Gates" → candidate POs incl. Arabic "توريد وتركيب عدد 5 بوابات حديدية" (`/operations/intelligence`) | Several candidates with reasons; **manual review required** (ambiguous) | RQ11: no automatic link when ambiguous |
| 4 | 4:00–5:00 | ETA panel → sync the mock window | Invoices with official status *Valid*; internal approval still *Pending* | "External status never approves or pays anything." |
| 5 | 5:00–6:30 | `/operations/business` → 500,000 EGP PO → allocate 150,000 + 200,000 (preview → confirm) → expand line quantities; show one invoice split across two POs | 350,000 invoiced · 150,000 remaining · 70 % | RQ12: ledger checked by property tests |
| 6 | 6:30–8:00 | Import the 50,000 credit note → change-impact preview → confirm → history | 300,000 net · 200,000 remaining; history immutable; payment **UNPAID** | "Payment changes only with a verified confirmation." |
| 7 | 8:00–9:30 | Four lifecycle statuses, exceptions inbox, missing-document and due-date alerts; Copilot (Arabic): "كم المتبقي على أمر الشراء …؟" | 200,000 EGP with a citation | RQ8: 0.95 on an independent set |
| 8 | 9:30–10:30 | Switch to `demo-1-0` (other company) → search the same PO | Not found | Row-level security |
| 9 | 10:30–11:30 | Source provenance of a ledger line → audit log → integrity check; Grafana dashboard (if VM) | Chain valid; dashboards green | Close with limitations: synthetic data, simulated connectors |

## 3. Fallback ladder

1. Production demo company →
2. offline kit on the laptop (same data, `tls internal`) →
3. recorded video of the same storyline (M4) →
4. screenshots in the slides.

Switch at the first step that takes more than 30 s to respond. Never improvise numbers.

## 4. Reset after the session

`make demo-reset` on the demo database; sign out every account; clear the browser profile.

## 5. Rehearsal log (to be filled)

| # | Date / time | Environment | Duration | Issues | Fixed / workaround |
|---|---|---|---|---|---|
| 1 | | | | | |
| 2 | | | | | |
| 3 (venue time) | | | | | |
