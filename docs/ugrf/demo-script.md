# Live demo — rehearsal draft (9 min 30 s)

Master plan §17.2. Proposed click sequence; actual selectors, seed document IDs and account aliases must be confirmed after H-15/H-16/H-20. Do not run mutating rehearsals against real customer data. Use demo company copies and a reviewed reset procedure.

| Time | Presenter | Account / action | Expected result |
|---|---|---|---|
| 0:00–0:30 | M3 | Owner: Login → password → authenticator | Authenticated owner session |
| 0:30–1:30 | M4 | Dashboard → switch dark theme | KPIs, forecast, risk and two validation counters |
| 1:30–2:30 | M2 | Employee: Upload → select Arabic scan and English PDF → submit | Worker status updates; both enter review |
| 2:30–4:00 | M2 | Documents → Arabic invoice → Review → total field | Evidence box on correct page, confidence/reasons visible |
| 4:00–5:00 | M2 | Upload rescan → duplicate comparison; open anomaly details | SAME_CONTENT and high risk from seeded signals |
| 5:00–5:45 | M2 | Review → PO suggestions → inspect lines → confirm | Correct PO linked, differences explained |
| 5:45–7:15 | M3 | Employee sees approval denied; independent Manager then Admin approve eligible reviewed document | SoD, two distinct approval steps and notifications |
| 7:15–8:15 | M2 | Copilot → English supplier spending and Arabic question → citation | Exact seeded answer; link opens filtered records |
| 8:15–8:45 | M3 | Owner → Audit → today's events → Verify | Integrity check passes |
| 8:45–9:30 | M5/M6 | Health monitoring and HTTPS; verified research result slide | Healthy service and traceable research numbers |

## Before each rehearsal
Verify demo-only accounts, data fixtures, correct approval limits and enough distinct users. M5 confirms `predemo-check.sh`, approved `make demo-reset`, HTTPS, health and backup freshness. Check the Owner authenticator redundancy, offline kit and video. M6 records exact timings and any defect. For Q&A isolation demonstration use the second company; never expose real data.

## Fallback ladder
1. If production fails, M5 switches to the tested offline kit with network disabled; M4 resumes at the same prepared step.
2. If the offline stack fails, play the approved recorded demo at the matching timestamp.
3. If video fails, use prepared offline screenshots; explicitly state the demo is recorded or static, not live.

M6 is host/timekeeper; M2 handles AI/research, M3 security, M4 driving/UI, M5 infrastructure, M1 data/privacy. Rehearse every fallback before sign-off. Final exact click labels and IDs are pending the integrated UI.
