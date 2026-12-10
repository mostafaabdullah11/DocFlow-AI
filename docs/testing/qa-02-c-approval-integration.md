# QA-02-C tranche 3 — Approval workflow v2 (F-15)

Status: **authored; runtime NOT RUN / blocked on integration**. Source: master assignment §§6.2–6.4, 9 DB-02-D, 11 BE-02-F, 14.2 QA-02-C. Base `dev` snapshot `07950cb` and QA tranches 1–2. This is not a release sign-off.

## Case mapping

| Requirement | Executable cases in `tests/integration/qa02_approval_v2.py` |
|---|---|
| F-15.1 | `test_default_approval_policy`, `test_manager_within_limit` (2 amounts), `test_manager_above_limit`, `test_dual_approval_boundary_and_distinct_final_admin`, `test_same_admin_cannot_approve_twice` |
| F-15.2 | `test_separation_of_duties`, `test_foreign_currency_requires_admin`, `test_high_risk_requires_admin` |
| F-15.3 | `test_unresolved_high_anomalies_block_even_admin`, `test_review_is_required`, `test_unacknowledged_validation_error_blocks_approval` (partial: required fields, unresolved duplicates, stale PO matches still need v2 regression) |
| F-15.4 | `test_rejection_requires_reason_and_can_recover` (reopen and edit) |
| F-15.5 | `test_edit_invalidates_partial_approval_and_stale_revision` |
| F-15.6 | `test_approval_queue_and_policy_detail`, reason code assertions in limit/SoD/escalation/same-admin cases (partial: full reason code/response matrix pending final OpenAPI) |

Each case uses fresh fictional tenant and users; permissions and workflow are exercised via HTTP with real persisted approval steps verified under tenant-scoped RLS. Risk cases seed synthetic anomaly rows directly using the restricted test DB role after review; these test approval enforcement, not the AI anomaly detector. The ordinary invoice is a real repository PDF processed by the real worker and corrected via API. No LLM, no production database, no mock authorization, no disabled RLS.

## Verification and commands

```bash
python -m pytest tests/integration/qa02_approval_v2.py --collect-only -q
python -m pytest tests/integration/qa02_approval_v2.py -v -rs
```

Author-side check: 16 cases collected, 16 skipped with no test URL. No approval runtime pass is claimed. QA's local evidence supplied in chat: QA-01 authentication 8 passed in 9.08 s; QA-02 management 13 setup errors because the database connects as `qa_user` (`rolsuper=true`, `rolbypassrls=true`); no `docflow_app` or `docflow_owner`. `origin/dev` migration listing ended at 092. These are environment/integration blockers, not 13 feature assertion failures. Preserve the raw evidence outside this document when preparing final release report.

Runtime prerequisites: reviewed v2 DB migrations including 104/106/107/110/123, restricted inheriting `docflow_app` login to a dedicated `*_test` database, real backend with H-09 and approval v2, real durable worker configured with the same DB and file storage, local test MFA policy (privileged enrolment not forced), no paid API. Test client uses HTTPS for secure cookies. The existing v2 fixture deliberately rejects privileged connections. Explicit test invocation is required because the tranche filenames do not match default `test_*.py` discovery; enable v2 collection in CI at handoff and do not count non-collected cases as passing.

## Open contract / defect candidates for owners

- **QA-F15-DEFAULT-01 (M1/M3, candidate, source review only):** master §6.4 says dual threshold 50,000. `feature/db-02-core-schema` snapshot `4c436c400a61f2aa1eef46d3fa859b08b867122f`, migration `104_company_settings.sql`, specifies default 100,000. Verify the effective new-company API default and reconcile via reviewed change control; `test_default_approval_policy` checks 50,000. Other cases set 50,000 explicitly so this candidate does not mask their behavior. No GitHub issue created by this offline patch.
- Backend OpenAPI draft snapshot `ea821e5b35bd01082718cf1dfd510cacdb197229` has legacy approve/review/data routes but no approval detail, queue, reject or reopen routes. Confirm H-09 before runtime; request/response field shapes (`revision` integer versus legacy timestamp, `required_steps`, `next_step_roles`, queue items, error reason-code envelope and success status) remain provisional. Update only to match signed contract, not to hide actual failures.
- The previous management helper assumes temporary password flow and local privileged MFA exemption. Confirm on the integrated backend. Real worker completion and shared storage are prerequisites for the upload fixture (90 s bounded poll for setup, not a performance assertion). Do not classify worker/setup errors as approval policy failures.
- Remaining QA work: v2 required fields, duplicate and stale PO-match regression, N3–N6 recipient tests, full RBAC/error matrix, final CI execution and test evidence. No feature is marked verified by this tranche.
