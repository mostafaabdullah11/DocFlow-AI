# DocFlow AI — User Acceptance Testing (v2, QA-02-H)

**Status: NOT RUN (2026-12-15).** UAT needs at least six real participants who are
not on the team. No session has taken place, so this file holds the prepared kit and
empty result tables only. Nothing below is a result. The v1 kit (QA-01 §Z) is kept
unchanged at the end as history.

## 1. Participants and consent

| Role in the session | Minimum | Recruited | Notes |
|---|---|---|---|
| Owner / Admin | 1 | 0 | registers the company, enables 2FA, manages users |
| Manager | 2 | 0 | approves within limit, second approval, rejects with a reason |
| Employee | 3 | 0 | uploads, reviews, corrects |
| Accountant / finance student (expanded UAT, QA-02-S) | ≥ 1 of the above | 0 | order reconciliation tasks in `ugrf-expanded-uat.md` |

Consent text (read aloud and signed on paper; only first name or initials recorded):

> You are helping us test a student project. All companies, invoices and e-mails are
> fictional. We record which tasks you complete, how long they take and what you say
> about them; we do not record your screen, voice or any personal data beyond your
> first name or initials. You may stop at any time without giving a reason.

## 2. Environment

* Production URL with one demo company per participant (`database/README.md` H.6
  demo accounts; reset after each session). Fallback: the offline kit
  (`docs/ugrf/offline-demo.md`).
* Documents: fictional files from `ai-eval/documents/` with seeded errors
  (wrong total, wrong date, wrong supplier tax ID, missing PO reference).
* Observer sheet: one row per task, start/end time, success (Y / with help / N), notes.

## 3. Tasks (about 30 minutes)

| ID | Role | Task | Success criterion |
|---|---|---|---|
| U1 | Owner | Register a company, enrol TOTP, save recovery codes | Reaches the dashboard with 2FA on |
| U2 | Admin | Create a Manager and an Employee; set the Manager's limit | Users appear with the right roles |
| U3 | Employee | Upload one English and one Arabic invoice | Both processed |
| U4 | Employee | Review with evidence highlighting; find and correct two seeded errors | Both errors corrected |
| U5 | Manager | Approve within limit; try a high amount (needs second approval) | Sees the reason and the second step |
| U6 | Manager | Reject a document with a reason | Uploader gets the notification |
| U7 | Employee | Resolve a duplicate and an anomaly with a note | Flag resolved, note saved |
| U8 | Manager | Accept a PO suggestion | Match shown with line alignment |
| U9 | Any | Ask the copilot two questions, one in Arabic | Correct numbers with a citation |
| U10 | Manager | Export a report (CSV or XLSX) | File opens with the expected rows |

## 4. Explainability study (RQ3/RQ9) — within-subject, counterbalanced

Each participant verifies four documents with seeded errors: two with evidence
highlighting **on**, two **off**. The order follows the Latin square below so that
document and condition are not confounded.

| Participant | Doc A | Doc B | Doc C | Doc D |
|---|---|---|---|---|
| P1, P5 | on | on | off | off |
| P2, P6 | off | off | on | on |
| P3 | on | off | on | off |
| P4 | off | on | off | on |

Measured per document: time to verify (s) and seeded errors found (0–2). Reported
descriptively (mean, SD, per condition). With n = 6 this is exploratory; no
significance claim will be made.

## 5. Results (to be completed after the sessions)

| Participant | Role | U1 | U2 | U3 | U4 | U5 | U6 | U7 | U8 | U9 | U10 | Total time | SUS |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| P1 | | | | | | | | | | | | | |
| P2 | | | | | | | | | | | | | |
| P3 | | | | | | | | | | | | | |
| P4 | | | | | | | | | | | | | |
| P5 | | | | | | | | | | | | | |
| P6 | | | | | | | | | | | | | |

| Explainability | Evidence on: time (s) | on: errors found | Evidence off: time (s) | off: errors found |
|---|---|---|---|---|
| Mean (SD) | | | | |

SUS is scored with the standard formula ((odd − 1) + (5 − even)) × 2.5 per participant.

## 6. Exit criteria

| Criterion | Target | Result |
|---|---|---|
| Task success (without help) | ≥ 85 % | NOT RUN |
| SUS mean | ≥ 70 | NOT RUN |
| Open Critical/High defects from UAT | 0 | NOT RUN |

## 7. Automated proxy evidence (not a substitute for UAT)

The workflows behind U1–U10 are covered by the QA integration and security suites
(`tests/integration/`, `tests/security/`, 165 tests passing on 2026-12-15) and by the
five Playwright scenarios in `tests/e2e/`. This shows that the workflows work. It does
not show that new users find them easy.

---

# v1 (QA-01 §Z, 2026-12-04) — history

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
