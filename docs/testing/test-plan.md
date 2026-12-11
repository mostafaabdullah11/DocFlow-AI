# Software test plan v2 — QA-02-B

Baseline: proposed requirements-v2; master plan §§6.12, 8, 14–15. Historical v1 plan is archived. M6 coordinates independent acceptance; feature owners retain unit tests.

| Level | Owner | Suite / evidence |
|---|---|---|
| Unit | M1–M4 | database, ai, backend and frontend tests |
| Integration/security | M6 | tests/integration, tests/security; real PostgreSQL as docflow_app, offline OCR eng/ara |
| E2E/accessibility | M6 + M4/M5 | Playwright Chromium full, Firefox/WebKit smoke 01/06/09/11/16; axe light/dark |
| Performance/resilience | M6 + M5 | k6 mixed read 20 VUs 10 min, 30 upload burst, soak 5 VUs 60 min; container restart drills |
| Security review | M6 + M3/M5 | STRIDE, ASVS 4.0 L1 subset, staging ZAP baseline and authenticated API, 2-hour manual session |
| Research | M2 + independent M6 | eval-final, frozen SHA-256 test sets, 30 sampled predictions, D8 held-out |
| UAT | M6 | ≥6 non-team participants, consent, SUS, counterbalanced evidence study |

## Environments and data

Use local disposable `_test` database, CI composed stack, HTTPS staging, and dedicated production smoke/demo tenants only. Fictional data only; LLM off. Never use real customer data or production mutation/load outside agreed scope. Keep manifests and seeds reproducible; test split frozen at IM2. See test-environment.md.

## Entry/exit gates

| Gate | Entry | Exit evidence |
|---|---|---|
| IM1 | Contracts and baseline drafts available | Signed baseline, H-06, frozen contracts, HTTPS staging and green GitHub CI |
| IM2 | Schema/auth/AI v2 integrated | Integration/security green for IM2, roles/RLS/MFA/approval/audit/evidence/Arabic working, datasets hashed |
| IM3 | All required feature code integrated | F-01…F-24 staged; first full AI eval; E2E/load/ZAP/a11y results and defects |
| IM4 | RC on production, feature freeze | Full regression, final research, targets met, zero open Critical/High, 3 full E2E runs no retries |
| IM5 | Final fixes and UAT completed | Three full E2E runs no retries, UAT gates, signed release checklist, rehearsals and evidence |

## Measurable gates

All suites pass without unexplained skips; documented paid LLM exclusions only. Backend and AI line coverage ≥85%, intelligence ≥90%, frontend statements ≥75%; zero lint errors (frontend also zero warnings at release). Reads p95 <500 ms at 20 VUs, copilot <1.5 s, searchable PDF p95 ≤5 s and scan ≤20 s; 30 jobs ≤10 min, zero lost; non-4xx errors <1%; soak no errors, memory growth ≤10%. Lighthouse performance ≥80/accessibility ≥90 and initial JS ≤350 KB gzip; zero serious/critical axe; zero open Critical/High defects and security findings. RPO ≤24 h, RTO ≤1 h; uptime ≥99% during UGRF week. UAT success ≥85%, SUS ≥70; research gates per §7.2. CI enforcement is pending M5/M3 integration; this document does not assert gates pass.

## Defects and regression

Critical: isolation breach, secret exposure, data loss or total outage. High: core workflow blocked or major security/control failure. Medium: functional impairment with workaround. Low: minor/cosmetic issue. File GitHub issue with feature ID, severity, owner, commit/environment, reproduction, expected/actual and redacted evidence; retest fix and close with evidence. Full regression after each merge to dev and each milestone; nightly staging; production RC read-mostly smoke. No retry masking. Record all run IDs, counts, coverage and logs in test-report.md; record failed gate recovery owners/dates within 24h. Conduct ≥30 min exploratory charter per feature group plus keyboard/screen-reader checks. Release is NO-GO until acceptance is evidenced.
