# QA-02-D/E/F combined draft handoff

Scope: accelerate delivery without treating written cases as passing results.

D: 29 collected; local fixture-free checker self-test passed; 28 runtime cases skipped without configured test DB. These tests extend the existing security suite and C cases. RBAC checker fails on missing/extra operations, but final concrete endpoint × role × scope execution matrix remains outstanding after H-03. RLS unfiltered SQL checks all tenant tables and positive controls two populated companies; dedicated app-filter-bypass build still required. Remaining: full IDOR write matrix incl. flags/suggestions/sessions/comments, MFA lockout and mandatory enrollment, cross-tenant copilot canary, browser XSS, CSV/XLSX formula injection, Arabic filename, oversized v2 requests, log/header evidence. The v2 contract endpoints and response envelopes are provisional; reconcile without weakening expectations.

E: threat model and chapter-level ASVS 4.0.3 mapping drafted; manual review and individual applicable L1 IDs pending. Scheduled and manually triggered ZAP workflow gated by explicit repository opt-in and approved staging environment; passive baseline and authenticated API passive scan only. Active authenticated scan requires M5 authorization, dedicated disposable staging and approved scope; no evidence yet. Verify OpenAPI servers target the approved staging origin before enabling scans. ZAP reports can contain sensitive values; restrict access, redact before sharing, rotate QA credentials. Review token expiry and ensure scan covers authenticated routes. Do not use prod. M5 must configure workflow variables/secrets and validate image/version and alert triage.

F: three k6 scenarios authored, syntax checked with Node (not executed by k6); 30 distinct synthetic fixture paths validated. No staging runs, timings, memory results or restart drills yet. H-14/H-15, M5 coordination and exact API contracts required. Test report remains NOT RUN.

Previous QA-01 cases and C drafts are unchanged. Do not merge as a completed release gate; the next phase must include integrated execution and defect triage.
