# Usability and explainability study (F-29, RQ3, RQ9)

**Status: protocol ready, study NOT RUN (2026-12-15).** No participant data exist.
This document is the protocol. The results section is filled only after the sessions.

## 1. Questions

* **RQ3 (user part).** Does source-evidence highlighting help reviewers find extraction
  errors? Measures: seeded errors found per document (0–2) and time to verify.
* **RQ9.** Do new users find DocFlow AI usable for the core workflow? Measures: task
  success, System Usability Scale (SUS).

## 2. Design

* Within-subject, two conditions (evidence highlighting **on** / **off**), four documents
  per participant, counterbalanced with the Latin square in `docs/testing/uat-results.md` §4.
* Documents: four fictional invoices of similar length and difficulty, each with two seeded
  errors (amount, date, supplier tax ID or PO reference). Seeded values are recorded in a
  sealed answer sheet held by the observer.
* Participants: n ≥ 6 people not on the team. Roles as in the UAT kit. Consent as in the UAT kit.
* Procedure: 2-minute introduction (same script for everyone) → UAT tasks U1–U10 →
  verification of the four documents → SUS questionnaire → two open questions
  ("What helped you most when checking a document?", "What slowed you down?").

## 3. Analysis plan

* Per condition: mean and SD of time to verify and errors found. Paired differences per
  participant with a 95 % bootstrap CI (10,000 resamples). With n = 6 the result is
  **exploratory**; no hypothesis test is reported as confirmatory.
* SUS: per-participant score, mean, SD, and the share of participants ≥ 70.
* Open answers: grouped into themes by two team members independently; disagreements resolved by discussion.

## 4. Threats to validity

* Small sample of classmates; may not represent accountants.
* Participants know the system is a student project (politeness bias); the observer does not help.
* Learning effects across documents are reduced, but not removed, by counterbalancing.
* Synthetic documents are cleaner than real ones.

## 5. Results

NOT RUN. Fill in the tables in `docs/testing/uat-results.md` §5 and summarise here.
No numbers from this study may appear in the paper or poster until then.
