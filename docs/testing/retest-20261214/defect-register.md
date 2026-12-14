# Defect register — 2026-12-14

**Build:** aa337898fef7b2ee1de21436e8f2ba90db748314. All entries open pending owner triage/fix/retest. Local IDs are not GitHub issue numbers. Severity and owner suggestions are QA proposals. Observed mismatch does not automatically establish a security exploit or root cause.

| ID | Finding | Evidence status | Proposed severity / priority | Suggested owner |
|---|---|---|---|---|
| QA-DEF-001 | Manager can GET company settings | Reproduced requirements mismatch | High / P0 | M3 backend |
| QA-DEF-002 | Employee can GET company settings | Reproduced requirements mismatch | High / P0 | M3 backend |
| QA-DEF-003 | Approval persists with unresolved HIGH anomalies | Confirmed API + DB | High / P0 | M3 workflow, M1 support |
| QA-DEF-004 | Arabic scanned invoice currency missing | Reproduced extraction mismatch | Medium / P1 | M2 AI |
| QA-DEF-005 | Arabic scanned invoice number missing | Observed direct and persisted output | Medium / P1 | M2 AI |
| QA-DEF-006 | Bilingual PDF date missing | Reproduced extraction mismatch | Medium / P1 | M2 AI |
| QA-DEF-007 | Forecast interval inverted/negative | Reproduced calculation mismatch | Medium / P1 | M3/M2 analytics |
| QA-DEF-008 | Arabic Copilot drops comparison period | Reproduced slot mismatch | Medium / P1 | M2/M3 Copilot |
| QA-DEF-009 | Copilot negation selects APPROVED | Reproduced intent/slot mismatch | Medium / P1 | M2/M3 Copilot |
| QA-DEF-010 | A2 price anomaly missing | Reproduced assertion; threshold contract to verify | Medium / P1 candidate | M2 intelligence |

## QA-DEF-003 — Approval policy blocker

**Requirement:** master §6.4 (F-15): no unresolved HIGH anomaly without a resolution note before approval. **Expected:** deny approval and leave status/approval steps unchanged until anomalies are properly resolved. **Actual:** HTTP 200, document APPROVED with two HIGH flags OPEN and no resolved_at. No claim about production exposure.

**Reproduce (disposable DB only):** Run `tests/integration/qa02_approval_v2.py::test_unresolved_high_anomalies_block_even_admin` with the scoped worker and restricted test accounts. Test uploads and reviews a fictional invoice, seeds A1/A3 HIGH anomalies and sets HIGH risk score 80, then attempts approval as Admin. The failed denial assertion occurred before the resolution loop. Read-only verification in the isolated DB found:

| Document ID | Status | Risk | Score | Code | Severity | Flag status | Resolved at |
|---|---|---|---:|---|---|---|---|
| 64a5a98c-bd17-47da-9cfc-10ba7fc5514e | APPROVED | HIGH | 80 | A1 | HIGH | OPEN | NULL |
| 64a5a98c-bd17-47da-9cfc-10ba7fc5514e | APPROVED | HIGH | 80 | A3 | HIGH | OPEN | NULL |

Query joins documents and anomaly_flags on company_id and document_id, filters `a.explanation = 'QA synthetic risk fixture'` and `a.severity = 'HIGH'`. Evidence: `qa02-final-retest/qa02_approval_v2.txt`, failed test above, and operator read-only SQL result. **Fix acceptance:** reproduce denial for open HIGH flags, no approval mutation or success notification, then resolve with note and verify authorized approval under all other prerequisites. Investigate canonical policy and transaction boundary; no changes to test expectations to obtain a pass.

## QA-DEF-001 / 002 — Company settings authorization

**Requirement:** master §6.2 `company:settings` Owner/Admin only; denied server requests return 403 with PERMISSION_DENIED. **Steps:** create fictional company and Manager/Employee; authenticate each; GET `/company/settings`. **Expected:** 403; **actual:** 200 for each role. Evidence: `qa02_security_v2.txt`, parameterized `test_role_denies_privileged_reads[/company/settings-MANAGER]` and `[/company/settings-EMPLOYEE]`. Recheck final signed policy and response field exposure; no proof of write authorization or cross-tenant leakage. Fix acceptance: positive Owner/Admin reads and denied Manager/Employee reads, with audit evidence. Related roles may share root cause; two test cases, not necessarily two code defects.

## Extraction, analytics and intelligence findings

| ID | Reproduction / evidence | Expected → actual | Fix acceptance |
|---|---|---|---|
| 004 | `test_currency_matches_ground_truth[arabic-scan]`; direct sample `d2_02_ar_invoice_t1.jpg` | EGP → None | Correct currency and persistence on frozen sample; broader regression |
| 005 | `retest-real-extraction.txt`, same Arabic sample; SQL persistence check | INV06316 → None | Correct invoice number and persistence; no regression |
| 006 | `test_date_matches_ground_truth[bilingual-pdf]` | 2026-03-08 → None | Correct date on frozen fixture |
| 007 | `test_interval_bounds_after_spend_drops_to_zero` | 0 ≤ lower ≤ upper → lower=0, upper=-10 (2026-08) | Nonnegative ordered interval including zero-spend case |
| 008 | `test_compare_periods_keeps_both_months[ar]` | March + April 2026 → April compare_to missing | Both periods preserved; correct bilingual answer |
| 009 | `test_negated_approval_must_not_select_approved` | Not APPROVED or unsupported → APPROVED | Negation handled or safe unsupported response |
| 010 | `test_matched_po_price_increase_contract` | A2 signal expected → absent | Confirm signed price threshold and fixture; correct detection under that contract |

## Other open work (not silently classified as product defects)

- Five approval denials lacked expected structured reason codes. Validate response envelope vs master §BE-02 workflow reason-code requirement; inspect exact responses and confirm no state mutation. One approval case blocked by HTTP 429; dual approval boundary still needs definitive retest.
- RBAC matrix draft fails coverage of newly exposed routes. Update against current OpenAPI and signed permissions, then implement positive/negative cases; merely adding matrix rows does not prove authorization.
- Rate limiting, MFA setup already enrolled (409), data/CSV/list shape differences, timestamp arithmetic, cookie attributes, audit event naming and session-expiry fixture updates require individual triage. See test-disposition.md. Restricted session UPDATE affected zero rows in expiry tests: denial behavior unverified, do not weaken RLS.
- No GitHub issues created by this package. M6 should file issues with sanitized evidence and link to the project board, assign owners, and track closure.
