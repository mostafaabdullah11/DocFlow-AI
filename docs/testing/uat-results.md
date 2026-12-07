# DocFlow AI — User Acceptance Testing

**Status: NOT RUN (2026-12-04).** QA-01 §Z requires a short observed session
with two or three classmates or authorised project users. That requires real
participants and could not be performed during the automated review. No
results are invented here; this file contains the prepared session script and
an empty results table for the team to fill in.

## Session script

Environment: release candidate running locally or on staging, fictional
documents from `ai-eval/documents/`, one fresh company per participant.
Duration: about 20 minutes per participant. The observer does not help unless
the participant is blocked for more than 2 minutes.

| Task | Instruction to participant | Success criterion |
|---|---|---|
| U1 | Register a company and log in | Reaches the dashboard |
| U2 | Upload `invoice_with_items_01.pdf` as an invoice | Upload confirmed, processing finished |
| U3 | Review the extracted data | Finds the fields, confidence badges and original preview |
| U4 | Change the total to a wrong value, save, notice the problem and correct it | Notices the R1 error and fixes it |
| U5 | Approve the invoice | Marks reviewed and approves |
| U6 | Export approved documents to CSV | File downloaded and opened |
| U7 | (optional) Upload the same file again and resolve the duplicate | Confirms or dismisses with a note |

## Results (to be completed)

| Participant | U1 | U2 | U3 | U4 | U5 | U6 | U7 | Time | Difficulties observed | Defects raised |
|---|---|---|---|---|---|---|---|---|---|---|
| P1 | | | | | | | | | | |
| P2 | | | | | | | | | | |
| P3 | | | | | | | | | | |

## Automated proxy evidence (not a substitute for UAT)

The same task sequence is automated in `tests/e2e/test_invoice_workflow.spec.ts`
and `test_duplicate_workflow.spec.ts`; both passed on 2026-12-04. This proves the
workflow works, not that new users find it easy.
