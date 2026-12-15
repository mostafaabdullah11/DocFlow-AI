# Expanded UAT: email-to-order reconciliation (QA-02-S, F-40, F-44)

**Status: NOT RUN (2026-12-15).** This is the prepared session for the order
reconciliation workflow. It runs inside the main UAT sessions (`uat-results.md`, v2)
with at least one accountant or finance student among the six or more participants.
No participant has taken part yet, and no timing or success figure below is a result.

## 1. Setup

* Demo company **Nile Valley Trading** (`database/README.md` H.6), reset before each
  participant with `make demo-reset` on a `_demo` database. It contains the D9–D12 fixtures:
  a mail thread with a bilingual PO, a spreadsheet quote and a PDF amendment; a 500,000 EGP
  PO with partial invoices and a credit; competing POs; mock ETA records.
* All mail and ETA sources are marked **MOCK** on screen. Participants are told so.
* Viewports: laptop (Chromium and Firefox) and one phone viewport (390 × 844) for task R7.
  At least one participant uses the keyboard only for R3–R5. At least one session runs in dark theme.

## 2. Tasks

| ID | Task | Expected result (from the demo data) | Manual-baseline comparison |
|---|---|---|---|
| R1 | Open the demo mailbox, run a historical sync | Thread with PO (body + XLSX) and bilingual PDF classified; evidence visible | Participant finds the same documents in a plain mail client |
| R2 | Open the ETA panel and sync the mock window | Invoices listed with official status; internal approval state shown separately | — |
| R3 | Open an invoice and review the candidate POs | Several candidates with reasons; ambiguous case requires a manual choice | Participant matches the same invoice by hand from a printed PO list |
| R4 | Allocate 150,000 then 200,000 EGP to the 500,000 PO | 350,000 invoiced, 150,000 remaining, 70 % | Same arithmetic in a spreadsheet |
| R5 | Import the 50,000 credit note; read the change-impact preview; confirm | 300,000 net invoiced, 200,000 remaining; history kept | — |
| R6 | Check the four statuses and the exceptions inbox | Execution, invoicing, payment (UNPAID) and completeness shown separately; missing-document item listed | — |
| R7 | (Phone) Find the PO balance and the overdue alert | Same numbers as on the laptop | — |
| R8 | Ask the copilot "How much remains on PO …?" in Arabic | 200,000 EGP with a citation | — |
| R9 | Log in as the second company and search for the same PO | Not found | — |
| R10 | Owner disconnects the mailbox | Sync no longer possible; history retained per policy | — |

## 3. Measurements

| Measure | How | Result |
|---|---|---|
| Task success without help | Observer sheet, per task | NOT RUN |
| Time per task, DocFlow vs manual baseline (R1, R3, R4) | Stopwatch; same participant does both, order alternated | NOT RUN |
| Reviewer workload (RQ14): candidate decisions needing a manual choice per 10 invoices | Count during R3 | NOT RUN |
| Screenshots (laptop, phone, dark theme) | Saved to `docs/ugrf/evidence/uat/` with participant initials removed | NOT RUN |
| Defects | Logged with severity and steps | NOT RUN |

## 4. Exit

Same exit criteria as the main UAT (task success ≥ 85 %, SUS ≥ 70, no open Critical/High).
Results feed `docs/ugrf/paper.md` §Evaluation only after the sessions have taken place.
