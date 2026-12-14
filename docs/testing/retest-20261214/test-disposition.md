# Independent QA case disposition

Final grouped run: 184 passed, 37 failed, 20 skipped, zero setup errors, 241 collected. All failures stay failed in the measured run; the proposed triage below does not reclassify them as passes. Suite-level error excerpts do not always identify which error belongs to which individual case; where mapping is uncertain it is explicitly left open.

## 37 failed cases

| Suite | Test case | Disposition / next check |
|---|---|---|
| AI | test_currency_matches_ground_truth[arabic-scan] | QA-DEF-004 |
| AI | test_date_matches_ground_truth[bilingual-pdf] | QA-DEF-006 |
| Analytics | test_interval_bounds_after_spend_drops_to_zero | QA-DEF-007 |
| Analytics | test_integrated_monthly_api_currency_filter | Missing data/spend_month keys in suite; compare API schema |
| Analytics | test_integrated_monthly_csv_report | Missing data/spend_month keys in suite; compare CSV contract |
| Approval | test_manager_above_limit | Denial reason / rate-limit group; inspect full response |
| Approval | test_dual_approval_boundary_and_distinct_final_admin | Denial reason / rate-limit group; verify boundary independently |
| Approval | test_same_admin_cannot_approve_twice | Denial reason / rate-limit group; verify state |
| Approval | test_separation_of_duties | Denial reason / rate-limit group; verify state |
| Approval | test_foreign_currency_requires_admin | Denial reason / rate-limit group; verify state |
| Approval | test_high_risk_requires_admin | Denial reason / rate-limit group; verify state |
| Approval | test_unresolved_high_anomalies_block_even_admin | QA-DEF-003; confirmed persisted APPROVED |
| Audit | test_successful_login_audited | Missing expected auth.login/SUCCESS; compare MFA event chain |
| Audit | test_audit_endpoint_role_permissions[ADMIN] | HTTP 429 instead of expected login 403; blocked setup/action |
| Audit | test_audit_endpoint_role_permissions[MANAGER] | HTTP 429 instead of expected login 403; blocked setup/action |
| Auth | test_access_token_and_persisted_session | exp-iat not exactly 900 (fractional iat); verify lifetime tolerance and remaining assertions |
| Auth | test_refresh_cookie_attributes | Expected cookie absent in raw login response; verify after MFA |
| Auth | test_mfa_two_step_login_and_challenge_single_use | MFA setup 409; enrolled fixture incompatible; security property not established |
| Auth | test_mfa_recovery_code_is_single_use | MFA setup 409; recovery replay unverified |
| Auth | test_mfa_disable_returns_to_password_login | MFA setup 409; compare mandatory-MFA policy |
| Copilot | test_compare_periods_keeps_both_months[ar] | QA-DEF-008 |
| Copilot | test_negated_approval_must_not_select_approved | QA-DEF-009 |
| Copilot | test_integrated_spend_answer_and_citations[en] | List vs dictionary response; validate content and citations against current schema |
| Copilot | test_integrated_spend_answer_and_citations[ar] | List vs dictionary response; validate content and citations against current schema |
| Intelligence | test_matched_po_price_increase_contract | QA-DEF-010; verify threshold |
| Management | test_company_settings_persist | Decimal string vs numeric expected; verify contract and persistence |
| Management | test_ownership_transfer_requires_password_and_mfa | MFA setup 409; transfer controls not established |
| Notifications | test_list_unread_and_mark_read_are_persistent | Missing count key; verify current schema |
| Notifications | test_mark_all_read_does_not_change_other_users | Missing count key; verify isolation and schema |
| Notifications | test_disabled_n10_preference_suppresses_event | Preference request HTTP 422; compare request schema |
| Notifications | test_n9_mfa_enable_notifies_affected_user | MFA setup 409; notification path unverified |
| Security | test_live_openapi_matrix_coverage | Matrix coverage gap; map routes and role checks |
| Security | test_role_denies_privileged_reads[/company/settings-MANAGER] | QA-DEF-001 |
| Security | test_role_denies_privileged_reads[/company/settings-EMPLOYEE] | QA-DEF-002 |
| Security | test_expired_session_denied_with_valid_jwt[idle_expires_at] | Seed UPDATE affected zero rows; expiry denial unverified |
| Security | test_expired_session_denied_with_valid_jwt[absolute_expires_at] | Seed UPDATE affected zero rows; expiry denial unverified |
| Security | test_totp_replay_across_challenges | MFA setup 409; replay denial unverified |

Approval group contains five missing expected reason-code failures (LIMIT_EXCEEDED, SECOND_APPROVER_MUST_DIFFER, SOD_UPLOADER, ADMIN_REQUIRED_FOREIGN_CURRENCY, ADMIN_REQUIRED_HIGH_RISK) and one login 429 in addition to QA-DEF-003. The individual mapping should be checked in the full local XML/log. Six MFA setup 409s across Auth, Management, Notifications and Security reflect likely fixture incompatibility, not six proven product bugs.

## 20 skipped cases — NOT RUN

| Suite | Case | Condition |
|---|---|---|
| AI | test_api_and_database_persist_v2_extraction[arabic-scan] | Exclusive queue |
| AI | test_api_and_database_persist_v2_extraction[bilingual-pdf] | Exclusive queue |
| Audit | test_tamper_detected_and_rolled_back | Privileged disposable DB tamper opt-in |
| Intelligence | test_integrated_same_file_persisted | Exclusive queue |
| Intelligence | test_integrated_anomaly_resolve_updates_risk | Exclusive queue |
| Intelligence | test_integrated_po_accept_creates_match | Exclusive queue |
| Notifications | test_n1_processing_finished_only_uploader | Exclusive queue |
| Notifications | test_n2_processing_failed_only_uploader | Exclusive queue |
| Notifications | test_n3_review_notifies_only_eligible_approvers | Exclusive queue |
| Notifications | test_n4_second_step_notifies_admin_and_owner | Exclusive queue |
| Notifications | test_n5_final_approval_notifies_uploader_and_reviewer | Exclusive queue |
| Notifications | test_n6_rejection_reason_and_recipients | Exclusive queue |
| Notifications | test_n7_duplicate_notifies_uploader_and_managers | Exclusive queue |
| Notifications | test_n8_high_risk_notifies_admin_and_owner | Exclusive queue |
| Notifications | test_denied_approval_does_not_emit_approval_notification | Exclusive queue |
| Processing | test_upload_persists_job_and_worker_finishes | Exclusive queue |
| Processing | test_reprocess_creates_separate_job | Exclusive queue |
| Processing | test_claim_is_exclusive_across_connections | Exclusive queue |
| Processing | test_worker_startup_recovers_stale_job | Exclusive queue |
| Processing | test_exhausted_stale_job_is_dead_and_manual_entry_works | Exclusive queue |

Before executing these, provision a separate migrated disposable DB, verify restricted backend/worker credentials and tenant scoping, ensure no external workers, verify expected max_attempts contract (old fixture 3, observed new jobs 4). Explicitly approve a separate audit tamper run; never grant the app privileged audit mutation rights. No skip waiver or acceptance is implied.
