# Requirements traceability v2

Snapshot: dev `07950cb`; no v2 runtime execution performed. `NOT RUN` is not a pass. QA-01 historical results are in [archive](archive/qa-01/traceability.md); conflicting behavior must be retested against v2. Most test groups below are planned; authored QA-02-C tranche 1 case IDs are linked where available. At release replace groups with executable case IDs and measured evidence; no unresolved rows.

| Requirement | Planned test group | Latest result | Evidence / defects |
|---|---|---|---|
| F-01.1 | QA-02-I; QA-02-C | NOT RUN | Pending case IDs and execution |
| F-01.2 | QA-02-I; QA-02-C | NOT RUN | Pending case IDs and execution |
| F-01.3 | QA-02-I; QA-02-C | NOT RUN | Pending case IDs and execution |
| F-01.4 | QA-02-I; QA-02-C — AI-V2-05/06 | NOT RUN | Direct confidence contract passed; DB/R6 pending |
| F-01.5 | QA-02-I; QA-02-C | NOT RUN | Pending case IDs and execution |
| F-01.6 | QA-02-I; QA-02-C | NOT RUN | Pending case IDs and execution |
| F-02.1 | QA-02-C; E2E-11 — AI-V2-01/06 | NOT RUN | Direct language passed; DB pending |
| F-02.2 | QA-02-C; E2E-11 — AI-V2-01 | NOT RUN | Arabic scan OCR passed; model comparison pending |
| F-02.3 | QA-02-C; E2E-11 — AI-V2-02/03 | NOT RUN | Selected values passed; currency missing on AR scan (QA-AI-AR-CURRENCY-01); variants pending |
| F-02.4 | QA-02-C; E2E-11 — AI-V2-03/04/05 | NOT RUN | Partial: currency/date defects QA-AI-AR-CURRENCY-01, QA-AI-MIXED-DATE-01; RTL variants pending |
| F-02.5 | QA-02-C; E2E-11 — AI-V2-06 | NOT RUN | DB and UI pending |
| F-03.1 | QA-02-C; QA-02-I; E2E-11; QA-02-H — AI-V2-05/06 | NOT RUN | Direct evidence contract passed; DB/API/geometry pending |
| F-03.2 | QA-02-C; QA-02-I; E2E-11; QA-02-H — AI-V2-05 | NOT RUN | Direct evidence consistency passed; broader missing cases pending |
| F-03.3 | QA-02-C; QA-02-I; E2E-11; QA-02-H — AI-V2-01/06 | NOT RUN | Direct contract passed; DB corrections/history pending |
| F-03.4 | QA-02-C; QA-02-I; E2E-11; QA-02-H | NOT RUN | Pending case IDs and execution |
| F-03.5 | QA-02-C; QA-02-I; E2E-11; QA-02-H | NOT RUN | Pending case IDs and execution |
| F-03.6 | QA-02-C; QA-02-I; E2E-11; QA-02-H | NOT RUN | Pending case IDs and execution |
| F-04.1 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 — COP-01/02/03/04/05 | NOT RUN | 26 catalogue cases passed; AR compare slot failed QA-COP-AR-PERIOD-01; negated status finding QA-COP-NEGATED-STATUS-01 |
| F-04.2 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 — COP-API-01 | NOT RUN | Renderer tested offline; whitelisted parameterized backend execution not verified |
| F-04.3 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 — COP-01/05; COP-API-01/02/03 | NOT RUN | Permission metadata passed; tenant/RBAC/limits not run |
| F-04.4 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 — COP-06/07; COP-API-01 | NOT RUN | Renderer passed; integrated calculation and citation correctness pending |
| F-04.5 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 | NOT RUN | Pending case IDs and execution |
| F-04.6 | QA-02-C; QA-02-D; QA-02-I; E2E-16/21 — COP-01/06 | NOT RUN | Smoke checks only; independent D8 and full API evaluation pending |
| F-05.1 | QA-02-C; QA-02-I; E2E-13 — INTEL-ANOM-01/02 | NOT RUN | A1–A8 controls passed; PO-price contract failed QA-A2-PO-PRICE-01; DB history pending |
| F-05.2 | QA-02-C; QA-02-I; E2E-13 — INTEL-RISK-01 | NOT RUN | Five direct risk cases passed; persistence pending |
| F-05.3 | QA-02-C; QA-02-I; E2E-13 — INTEL-API-02 | NOT RUN | Resolution/risk integration not run; permission tests pending |
| F-05.4 | QA-02-C; QA-02-I; E2E-13 | NOT RUN | Pending case IDs and execution |
| F-06.1 | QA-02-C; QA-02-I; E2E-12 — INTEL-DUP-01; INTEL-API-01 | NOT RUN | Direct SHA passed; API/DB not run |
| F-06.2 | QA-02-C; QA-02-I; E2E-12 — INTEL-DUP-01 | NOT RUN | Direct normalization passed; integration pending |
| F-06.3 | QA-02-C; QA-02-I; E2E-12 — INTEL-DUP-01/02 | NOT RUN | Direct dHash/text passed; real rescan integration pending |
| F-06.4 | QA-02-C; QA-02-I; E2E-12 — INTEL-DUP-01/02 | NOT RUN | Direct explicit 3-day policy passed; backend settings wiring pending |
| F-06.5 | QA-02-C; QA-02-I; E2E-12 — INTEL-DUP-01; INTEL-API-01 | NOT RUN | Direct explanations passed; API/permissions pending |
| F-06.6 | QA-02-C; QA-02-I; E2E-12 | NOT RUN | Pending case IDs and execution |
| F-07.1 | QA-02-C; QA-02-I; E2E-17 — AN-02/04/05 | NOT RUN | Direct methods passed; integrated forecast pending |
| F-07.2 | QA-02-C; QA-02-I; E2E-17 — AN-03/04 | NOT RUN | Direct reference backtest passed; RQ7 benchmark pending |
| F-07.3 | QA-02-C; QA-02-I; E2E-17 — AN-01; AN-API-02 | NOT RUN | Three direct cases passed; API not run |
| F-07.4 | QA-02-C; QA-02-I; E2E-17 — AN-04/05/06 | NOT RUN | Direct interval failed QA-F07-INTERVAL-01; API/UI pending |
| F-07.5 | QA-02-C; QA-02-I; E2E-17 — AN-04 | NOT RUN | Direct selected backtest score passed; held-out RQ7 pending |
| F-07.6 | QA-02-C; QA-02-I; E2E-17 — AN-07/08; AN-DB-01; AN-API-01 | NOT RUN | Direct arithmetic passed; currency DB/API not run |
| F-08.1 | QA-02-C; QA-02-I; E2E-14/17 — INTEL-PO-01 | NOT RUN | Direct supplier resolution passed; DB pending |
| F-08.2 | QA-02-C; QA-02-I; E2E-14/17 — INTEL-PO-01; INTEL-API-03 | NOT RUN | Direct ranking/alignment passed; integration not run |
| F-08.3 | QA-02-C; QA-02-I; E2E-14/17 — INTEL-PO-01/02; INTEL-API-03 | NOT RUN | Direct strong/tie checks passed; human acceptance integration not run |
| F-08.4 | QA-02-C; QA-02-I; E2E-14/17 | NOT RUN | Pending case IDs and execution |
| F-08.5 | QA-02-C; QA-02-I; E2E-14/17 | NOT RUN | Pending case IDs and execution |
| F-09.1 | QA-02-D; E2E-08/21 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [Management tranche 2 case IDs](qa-02-c-management-integration.md); [D/E/F draft](qa-02-def-batch.md) |
| F-09.2 | QA-02-D; E2E-08/21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-09.3 | QA-02-D; E2E-08/21 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-09.4 | QA-02-D; E2E-08/21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-10.1 | QA-02-C/D; E2E-08 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-10.2 | QA-02-C/D; E2E-08 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-10.3 | QA-02-C/D; E2E-08 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-10.4 | QA-02-C/D; E2E-08 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-10.5 | QA-02-C/D; E2E-08 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-11.1 | QA-02-C; E2E-06/07/20 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-11.2 | QA-02-C; E2E-06/07/20 | NOT RUN | [Management tranche 2 case IDs](qa-02-c-management-integration.md); partial coverage; runtime NOT RUN |
| F-11.3 | QA-02-C; E2E-06/07/20 | NOT RUN | Pending case IDs and execution |
| F-11.4 | QA-02-C; E2E-06/07/20 | NOT RUN | Pending case IDs and execution |
| F-12.1 | QA-02-C/D; E2E-06 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-12.2 | QA-02-C/D; E2E-06 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-12.3 | QA-02-C/D; E2E-06 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-12.4 | QA-02-C/D; E2E-06 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-12.5 | QA-02-C/D; E2E-06 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-13.1 | QA-02-C/D; E2E-07/22 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-13.2 | QA-02-C/D; E2E-07/22 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-13.3 | QA-02-C/D; E2E-07/22 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-13.4 | QA-02-C/D; E2E-07/22 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [D/E/F draft](qa-02-def-batch.md) |
| F-13.5 | QA-02-C/D; E2E-07/22 | NOT RUN | [Auth tranche 1 case IDs](qa-02-c-auth-integration.md); partial coverage; runtime NOT RUN; [Management tranche 2 case IDs](qa-02-c-management-integration.md); [D/E/F draft](qa-02-def-batch.md) |
| F-13.6 | QA-02-C/D; E2E-07/22 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-13.7 | QA-02-C/D; E2E-07/22 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-14.1 | QA-02-C/D; E2E-18 | NOT RUN | AUD-EVT-01/02/03/04/05/06; partial mandatory action coverage; [audit tranche 10](qa-02-c-audit-integration.md) |
| F-14.2 | QA-02-C/D; E2E-18 | NOT RUN | AUD-DB-01/02/03/04; append-only, concurrency and tamper draft; [audit tranche 10](qa-02-c-audit-integration.md) |
| F-14.3 | QA-02-C/D; E2E-18 | NOT RUN | AUD-SEC-01; credential checks drafted; OCR/file/recovery checks pending; [audit tranche 10](qa-02-c-audit-integration.md) |
| F-14.4 | QA-02-C/D; E2E-18 | NOT RUN | AUD-API-01/02/03/04; endpoint/filter/CSV draft; UI pending; [audit tranche 10](qa-02-c-audit-integration.md) |
| F-15.1 | QA-02-C/D; E2E-09/10/13 | NOT RUN | [Approval tranche 3 case IDs](qa-02-c-approval-integration.md); runtime NOT RUN; pending v2 integration; QA-F15-DEFAULT-01 (candidate) |
| F-15.2 | QA-02-C/D; E2E-09/10/13 | NOT RUN | [Approval tranche 3 case IDs](qa-02-c-approval-integration.md); runtime NOT RUN; pending v2 integration |
| F-15.3 | QA-02-C/D; E2E-09/10/13 | NOT RUN | [Approval tranche 3 case IDs](qa-02-c-approval-integration.md); runtime NOT RUN; pending v2 integration; partial coverage |
| F-15.4 | QA-02-C/D; E2E-09/10/13 | NOT RUN | [Approval tranche 3 case IDs](qa-02-c-approval-integration.md); runtime NOT RUN; pending v2 integration |
| F-15.5 | QA-02-C/D; E2E-09/10/13 | NOT RUN | [Approval tranche 3 case IDs](qa-02-c-approval-integration.md); runtime NOT RUN; pending v2 integration |
| F-15.6 | QA-02-C/D; E2E-09/10/13 | NOT RUN | [Approval tranche 3 case IDs](qa-02-c-approval-integration.md); runtime NOT RUN; pending v2 integration; partial coverage |
| F-16.1 | QA-02-D; E2E-21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-16.2 | QA-02-D; E2E-21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-16.3 | QA-02-D; E2E-21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-16.4 | QA-02-D; E2E-21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-16.5 | QA-02-D; E2E-21 | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-17.1 | QA-02-G; E2E-20 | NOT RUN | Pending case IDs and execution |
| F-17.2 | QA-02-G; E2E-20 | NOT RUN | Pending case IDs and execution |
| F-17.3 | QA-02-G; E2E-20 | NOT RUN | Pending case IDs and execution |
| F-17.4 | QA-02-G; E2E-20 | NOT RUN | Pending case IDs and execution |
| F-17.5 | QA-02-G; E2E-20 | NOT RUN | Pending case IDs and execution |
| F-18.1 | QA-02-C; E2E-17 | NOT RUN | Pending case IDs and execution |
| F-18.2 | QA-02-C; E2E-17 — AN-07/08/09; AN-DB-01 | NOT RUN | Direct spending helpers passed; KPI/counters pending |
| F-18.3 | QA-02-C; E2E-17 — AN-API-03 | NOT RUN | CSV fixture authored, not run; remaining reports/formats pending |
| F-18.4 | QA-02-C; E2E-17 — AN-DB-01; AN-API-01/03 | NOT RUN | Hand-calculated fixture authored, not run |
| F-19.1 | QA-02-C; E2E-10/15 — NOT-01…10; NOT-TXN-01 | NOT RUN | [Notifications tranche 9](qa-02-c-notifications-integration.md); recipient assertions drafted; transaction rollback proof pending |
| F-19.2 | QA-02-C; E2E-10/15 — NOT-PREF-01/02 | NOT RUN | Preferences and mandatory N9 drafted; runtime pending |
| F-19.3 | QA-02-C; E2E-10/15 — NOT-API-01/02/03 | NOT RUN | List/count/read/privacy drafted; browser polling and deep links pending |
| F-19.4 | QA-02-C; E2E-10/15 — NOT-04/08/09 | NOT RUN | Event checks drafted; high-priority toasts require E2E |
| F-20.1 | QA-02-C/D; E2E-19 | NOT RUN | Pending case IDs and execution |
| F-20.2 | QA-02-C/D; E2E-19 | NOT RUN | Pending case IDs and execution |
| F-20.3 | QA-02-C/D; E2E-19 | NOT RUN | Pending case IDs and execution |
| F-20.4 | QA-02-C/D; E2E-19 | NOT RUN | Pending case IDs and execution |
| F-20.5 | QA-02-C/D; E2E-19 | NOT RUN | Pending case IDs and execution |
| F-21.1 | QA-02-C/F — PROC-V2-01/02/03 | NOT RUN | Pending integrated v2 worker/DB; further resilience cases pending |
| F-21.2 | QA-02-C/F — PROC-V2-01/02/04 | NOT RUN | Pending integrated v2 worker/DB; further resilience cases pending |
| F-21.3 | QA-02-C/F — PROC-V2-05 | NOT RUN | Pending integrated v2 worker/DB; further resilience cases pending |
| F-21.4 | QA-02-C/F — PROC-V2-04 (simulated stale lease only) | NOT RUN | Pending integrated v2 worker/DB; further resilience cases pending |
| F-22.1 | QA-02-C/F/I — AN-DB-01 | NOT RUN | Tenant/currency view verification authored, not run |
| F-22.2 | QA-02-C/F/I | NOT RUN | Pending case IDs and execution |
| F-22.3 | QA-02-C/F/I | NOT RUN | Pending case IDs and execution |
| F-22.4 | QA-02-C/F/I | NOT RUN | Pending case IDs and execution |
| F-23.1 | QA-02-B/L; OPS smoke evidence | NOT RUN | Pending case IDs and execution |
| F-23.2 | QA-02-B/L; OPS smoke evidence | NOT RUN | Pending case IDs and execution |
| F-23.3 | QA-02-B/L; OPS smoke evidence | NOT RUN | Pending case IDs and execution |
| F-23.4 | QA-02-B/L; OPS smoke evidence | NOT RUN | Pending case IDs and execution |
| F-23.5 | QA-02-B/L; OPS smoke evidence | NOT RUN | Pending case IDs and execution |
| F-24.1 | QA-02-F; OPS monitoring evidence | NOT RUN | Pending case IDs and execution |
| F-24.2 | QA-02-F; OPS monitoring evidence | NOT RUN | Pending case IDs and execution |
| F-24.3 | QA-02-F; OPS monitoring evidence | NOT RUN | Pending case IDs and execution |
| F-24.4 | QA-02-F; OPS monitoring evidence | NOT RUN | Pending case IDs and execution |
| F-25.1 | QA-02-F/L; OPS restore evidence | NOT RUN | Pending case IDs and execution |
| F-25.2 | QA-02-F/L; OPS restore evidence | NOT RUN | Pending case IDs and execution |
| F-25.3 | QA-02-F/L; OPS restore evidence | NOT RUN | Pending case IDs and execution |
| F-25.4 | QA-02-F/L; OPS restore evidence | NOT RUN | Pending case IDs and execution |
| F-26.1 | QA-02-D/E | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-26.2 | QA-02-D/E | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-26.3 | QA-02-D/E | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-26.4 | QA-02-D/E | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-26.5 | QA-02-D/E | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-27.1 | QA-02-F/G | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-27.2 | QA-02-F/G | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-27.3 | QA-02-F/G | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-27.4 | QA-02-F/G | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-27.5 | QA-02-F/G | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-27.6 | QA-02-F/G | NOT RUN | Pending case IDs and execution; [D/E/F draft](qa-02-def-batch.md) |
| F-28.1 | QA-02-B/C/D/G/L | NOT RUN | Pending case IDs and execution |
| F-28.2 | QA-02-B/C/D/G/L | NOT RUN | Existing E2E + v2 scenario catalogue (G); automation pending |
| F-28.3 | QA-02-B/C/D/G/L | NOT RUN | Cross-browser baseline config + 8 light axe scans (G); NOT RUN |
| F-28.4 | QA-02-B/C/D/G/L | NOT RUN | Pending case IDs and execution |
| F-28.5 | QA-02-B/C/D/G/L | NOT RUN | Pending case IDs and execution |
| F-28.6 | QA-02-B/C/D/G/L | NOT RUN | Three zero-retry full runs pending (G) |
| F-29.1 | QA-02-H | NOT RUN | Consent and role packet (H); NOT RUN |
| F-29.2 | QA-02-H | NOT RUN | ABBA/BAAB forms (H); NOT RUN |
| F-29.3 | QA-02-H | NOT RUN | SUS scoring tool (H); no real results |
| F-29.4 | QA-02-H | NOT RUN | Numerical gates prepared (H); NOT RUN |
| F-30.1 | QA-02-I/J/K/L | NOT RUN | Manifest check (I); 78 raw hash mismatches on Linux, CRLF diagnostic |
| F-30.2 | QA-02-I/J/K/L | NOT RUN | Reproduction and sample tool (I); independent evaluation NOT RUN |
| F-30.3 | QA-02-I/J/K/L | NOT RUN | Pending case IDs and execution |
| F-30.4 | QA-02-I/J/K/L | NOT RUN | Pending case IDs and execution |
| F-30.5 | QA-02-I/J/K/L | NOT RUN | Pending case IDs and execution |

## Legacy checklist coverage

| Legacy ID | Prior mapping / source | v2 disposition | Latest v2 result |
|---|---|---|---|
| REQ-AUTH-1 | TC-AUTH-01..03, TC-E2E-01 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-AUTH-2 | TC-AUTH-04, 05, 08, TC-SEC-01..04 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-AUTH-3 | TC-AUTH-06, 07, TC-SEC-05 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-ISO-1 | TC-ISO-01..03, TC-DUP-04, TC-MATCH-04, TC-EXP-04, TC-E2E-05 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-UP-1 | TC-UP-01..04 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-UP-2 | TC-SEC-06..09 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-AI-1 | TC-UP-01, 03, TC-DOC-02, AI unit suite | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-AI-2 | TC-PROC-02, TC-APP-07, TC-E2E-04 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-PROC-1 | TC-PROC-01 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-VAL-1 | TC-VAL-01..07, TC-DASH-02 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-VAL-2 | TC-VAL-08, TC-APP-05 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-DUP-1 | TC-DUP-01..03, TC-E2E-02 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-DUP-2 | TC-DUP-05, 06, TC-E2E-02 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-MATCH-1 | TC-MATCH-01..03, TC-E2E-03 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-REV-1 | TC-APP-01..06 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-REV-2 | TC-APP-08 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-DOC-1 | TC-DOC-01 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-EXP-1 | TC-EXP-01..05, TC-E2E-01 | Retest against v2; reconcile at sign-off | NOT RUN |
| REQ-DASH-1 | TC-DASH-01, 02, TC-ISO-03 | Retest against v2; reconcile at sign-off | NOT RUN |
| NFR-SEC-1 | TC-SEC-01..04, backend security tests | Retest against v2; reconcile at sign-off | NOT RUN |
| NFR-SEC-2 | TC-SEC-10..13 | Retest against v2; reconcile at sign-off | NOT RUN |
| NFR-PRIV-1 | AI suite "outbound network attempts blocked: 0", `DOCFLOW_ENABLE_LLM=0` | Retest against v2; reconcile at sign-off | NOT RUN |
| NFR-OPS-1 | `devops/scripts/smoke-test.sh`, `docs/devops/backup-recovery.md` | Retest against v2; reconcile at sign-off | NOT RUN |
| NFR-USE-1 | UAT — **NOT RUN** (`uat-results.md`) | Retest against v2; reconcile at sign-off | NOT RUN |
| NFR-PERF-1 | **Not specified** in the available documents (CL-03) | Retest against v2; reconcile at sign-off | NOT RUN |
