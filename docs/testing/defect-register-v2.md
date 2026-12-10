# QA-02 defect and blocker register — issue filing pending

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
