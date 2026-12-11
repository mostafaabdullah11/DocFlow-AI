# QA-02 defect and blocker register — issue filing pending

## 2026-12-11 integration findings and blocker updates

Proposed owners are for triage, not accepted assignments. Local test failures are not automatically confirmed product defects; verify against the final API/UI contract. Existing issue IDs below are retained; no GitHub issues filed by this update.

| ID | Proposed owner | Status | Observed evidence / next action |
|---|---|---|---|
| QA-ENV-RLS-01 | M1/M3/M6 | Earlier setup superseded locally; gate open | 44 migrations applied; restricted test login verified without superuser/BYPASSRLS. Selected isolation checks passed; full security matrix not green. |
| QA-F15-DEFAULT-01 | M1/M3 | Reobserved / contract review | Default 100000 vs expected 50000; preserve separate configurable-policy and default-policy checks. |
| QA-AUTH-SESSION-01 | M3/M6 | Observed / contract review | Auth subset 2 passed, 10 failed; expected 15-minute token, session ID, refresh/CSRF cookies and persistent MFA/session paths not verified; MFA returned 503. |
| QA-AUTH-PASSWORD-01 | M3 | Observed | Test rejected expected password-policy behavior; weak/common or 11-character password accepted, and expected lockout behavior not observed. Confirm final policy and retest. |
| QA-AUDIT-EVENT-01 | M3/M1 | Observed / triage | Expected audit events missing in integration cases; do not infer hash-chain failure from event failures. |
| QA-APPROVAL-CONTRACT-01 | M3/M6 | Fixture mismatch partly addressed; gate open | Initial settings PATCH returned 405, causing 15 approval setup errors. Temporary GET/PUT fixture adaptation removed setup errors; remaining approval failures unresolved. |
| QA-MANAGEMENT-CONTRACT-01 | M3/M6 | Fixture mismatch partly addressed; gate open | Temporary-password activation, status/profile routes and fixture defaults adjusted in detached worktree only; remaining management failures require triage. |
| QA-WORKER-ENTRY-01 | M3/M6 | Blocked / contract review | 19 worker-opt-in setup errors; test expects entrypoint `backend/app/worker.py` or `backend/app/worker/__main__.py`; snapshot has `backend/app/services/processing_worker.py`. No worker durability verdict. |
| QA-AUDIT-TAMPER-01 | M1/M6 | Blocked | Privileged, rollback-protected test attempted; database connection failed. Tamper detection not verified. |
| QA-E2E-01 | M4/M3/M6 | Observed / triage | Three Chromium workflows and accessibility review blocked at missing `Save verified data` button (30 s timeout); root cause not established. |
| QA-E2E-02 | M3/M6 | Observed / contract review | PO matching helper expected HTTP 200 but got 422 `body.revision` missing; check response/request contract, not PO algorithm correctness. |
| QA-E2E-03 | M4/M6 | Blocked / triage | Eight accessibility tests failed; first attempt six missing axe dependency, admin `main` and review button absent. Final retest had 8 failures; exact scan outcomes not established from supplied summary. |
| QA-BROWSER-01 | M4/M6 | Failed / triage | Firefox invoice workflow failed; detailed error not captured in summary. |
| QA-BROWSER-02 | M6 | Environment blocker | WebKit download timed out / ECONNRESET; no browser execution. |
| QA-PERF-STAGING-01 | M5/M3/M6 | Blocked | Approved HTTPS staging, seed data/accounts/tokens and target VM monitoring not confirmed; k6 absent. |
| QA-UAT-01 | M6/team | Not run | Real participants and final v2 UAT evidence pending; automated tests are not UAT. |
| QA-RESEARCH-01 | M2/M6 | Pending inputs | Trusted IM2 freeze and immutable H-18 reference not supplied/confirmed; D3/D8 and independent evaluation require verification. |

All remaining integration failures (88 in the retest) need case-level triage against sanitized raw results; this is a grouped register, not a claim of 88 unique defects. Assign severity, file issue links and collect retest evidence with owners.

## Historical findings — 2026-12-10

No GitHub issues have been created by this patch. Confirm severities with owners; file each with task/feature labels, candidate SHA, reproduction, expected/actual, sanitized evidence, owner and retest. Board progression follows master §19. Keep failures open until verified on integrated staging.

| ID | Owner / feature | Proposed status | Reproduction and evidence |
|---|---|---|---|
| QA-AI-AR-CURRENCY-01 | M2 / F-02 | Medium, observed | Arabic D2 scan, expected EGP, got null; [AI report](qa-02-c-ai-integration.md) |
| QA-AI-MIXED-DATE-01 | M2 / F-02 | Medium, observed | Bilingual D2 PDF, expected date, got null; [AI report](qa-02-c-ai-integration.md) |
| QA-A2-PO-PRICE-01 | M2/M3 / F-05 | Medium candidate, clarify contract | PO 100 vs invoice 101, no A2 alert; [intelligence](qa-02-c-intelligence-integration.md) |
| QA-F07-INTERVAL-01 | M2 / F-07 | Medium, observed | Six monthly spends ending at zero, inverted interval; [analytics](qa-02-c-analytics-integration.md) |
| QA-COP-AR-PERIOD-01 | M2 / F-04 | Medium, observed | Arabic March/April comparison loses second month; [copilot](qa-02-c-copilot-integration.md) |
| QA-COP-NEGATED-STATUS-01 | M2 / F-04 | Medium candidate | Not approved maps to APPROVED; [copilot](qa-02-c-copilot-integration.md) |
| QA-F15-DEFAULT-01 | M1/M3 / F-15 | Candidate | Migration 104 default 100000 vs 50000 in contract; [approval](qa-02-c-approval-integration.md) |
| QA-ENV-RLS-01 | M1/M3 / F-16 | Integration blocker | dev ended at 092, qa_user superuser and bypass RLS; [approval](qa-02-c-approval-integration.md) |
| QA-GEMINI-401 | M2 / optional live | External blocker, excluded gate X-06 | HTTP 401 ACCESS_TOKEN_TYPE_UNSUPPORTED, no secret in evidence; [AI report](qa-02-c-ai-integration.md) |
| QA-AI-MANIFEST-EOL-01 | M2/M5 / F-30 | Portability finding | Linux 78 JSON mismatches matching CRLF diagnostic; Windows 148/148 match; [AI verification](ai-verification.md) |

After issue creation add its URL, accepted severity, fix SHA, retest date and evidence. Do not claim the six combined failures are these exact six cases without the raw pytest summary.
