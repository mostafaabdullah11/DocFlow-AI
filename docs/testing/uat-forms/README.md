# Participant session packet (QA-02-H)

Use fictional documents and authorized demo-company copies. Keep original consent securely outside git; record only participant code, role and consent flag in the CSV. Participation is voluntary and may stop without penalty. No real personal/financial data. Do not fill a row for an unconsented participant. Recruit seven for all four exclusive roles: Owner, Admin, two Managers, three Employees.

Tasks (about 30 minutes): register/enroll 2FA (Owner); manage a user (Admin); upload EN and AR documents; review with evidence and correct errors; role-appropriate approve/reject, duplicate/anomaly resolution, accept PO suggestion; ask copilot EN and AR; export report (permitted roles). Assign tasks ahead of time by role, record every assigned task as success 1 or failure 0, including time in seconds and any defect. Keep not-assigned tasks out of denominator. Record observed difficulties without personal details.

## Standard SUS statements (1 strongly disagree – 5 strongly agree)

1. I think that I would like to use this system frequently.
2. I found the system unnecessarily complex.
3. I thought the system was easy to use.
4. I think that I would need the support of a technical person to be able to use this system.
5. I found the various functions in this system were well integrated.
6. I thought there was too much inconsistency in this system.
7. I would imagine that most people would learn to use this system very quickly.
8. I found the system very cumbersome to use.
9. I felt very confident using the system.
10. I needed to learn a lot of things before I could get going with this system.

## Explainability study

Assign four distinct comparable documents with seeded errors, rotate document/condition assignment across participants, alternate highlight order ABBA/BAAB (1=on, 0=off). Time each verification; count correct errors found, avoid hints. Ensure seeded error counts are comparable. Store one row per attempt in evidence.csv. Report paired time and error differences; exploratory, no causal generalization beyond study.

Copy the three blank CSVs to a private local directory; score the filled copies with `python tests/qa_tools/score_uat.py PATH`. Report real results in `docs/testing/uat-results.md` and `docs/research/usability-study.md`, after review. No simulated participants.
