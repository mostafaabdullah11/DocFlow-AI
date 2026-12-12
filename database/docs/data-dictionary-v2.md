# Database v2 additions (draft dictionary)

All new tenant tables use UUID primary keys except `audit_logs`/`login_attempts`
BIGINT identities. Timestamp columns are TIMESTAMPTZ unless specified.
All money is NUMERIC(14,2); approximate confidence NUMERIC(4,3); coordinates
NUMERIC(6,5); rates NUMERIC(6,4). The original field-level dictionary in
`docs/database/data-dictionary.md` must be merged by M1/M6 on the actual repo.

| Tables | Purpose | Identity/tenant model |
|---|---|---|
| company_settings | Settings, thresholds, SO-D and 2FA policy | company_id PK/FK |
| user_recovery_codes, user_sessions | Hash-only security and session families | company_id+user_id FK |
| login_attempts | Pre-tenant login rate history, 30-day purge | global BIGINT id |
| audit_logs | Append-only company SHA256 audit | company_id nullable for platform |
| approval_steps | One reviewer action per revision | company_id+document_id FK |
| processing_jobs | DB-backed claimable durable OCR tasks | company_id+document_id FK |
| suppliers | Normalized tenant supplier identities | company_id+normalized_key UNIQUE |
| extraction_evidence, field_corrections | AI rationale / human corrections | company_id+document_id FK |
| anomaly_flags, po_match_suggestions | Risk flags / review candidates | company_id+document FK |
| notifications, user_notification_preferences | Personal notification state | company_id+user_id FK |
| document_comments | Time-stamped review comments | company_id+document FK |
| external_connections, sync_cursors | Consent-based provider state and replay cursors | tenant + provider identity |
| email_threads, email_messages, email_attachments | Idempotent mail-import metadata | composite tenant FKs |
| source_links | One canonical document, many sources | tenant+document+source version |
| projects, counterparties | Internal project, supplier/customer tax reference | tenant scope |
| po_versions, po_version_lines | Immutable PO revision snapshot | tenant, PO, version, line |
| external_invoice_records, external_invoice_status_events | ETA read-only registry/status history | tenant+authority+UUID |
| matching_candidates, matching_decisions | Explainable suggestion + human choice | tenant+invoice+version |
| credit_notes, credit_note_lines | Canonical credit document and amounts | tenant+document |
| invoice_po_line_allocations | Posted many-to-many invoice/credit-to-PO lines | tenant, exact decimal, reviewer |
| reconciliation_events | Immutable, idempotent financial postings | tenant+source+kind+version |
| fulfilment_events, payment_events | Verified execution and real payment | tenant+line/invoice |
| po_status_events | Four independent lifecycle transitions | tenant+PO |
| document_requirements, due_date_rules | Completeness and alert policy | tenant |
| exception_cases, business_notification_events | Review queue and idempotent alerts | tenant+entity |

Views: v_dashboard_counts, v_monthly_spend, v_supplier_summary,
v_item_price_history, v_approval_turnaround, v_extraction_quality,
v_anomaly_summary, v_po_line_balance, v_po_balance, v_invoice_outstanding,
v_order_workspace, v_business_exception_summary, v_canonical_source_timeline.
Every new tenant-scoped view is created with `security_invoker=true`.

## Migration 138: final audit corrections and AI persistence

| Object | Purpose | Key rules |
|---|---|---|
| `extraction_runs` | One row per AI extraction of a document: contract version (1/2), outcome, language, text source, OCR engine, OCR languages and **missing** OCR languages, profile, model versions, review flags and reasons, warnings, field sources, the complete payload (minus `ocr_text`) and its SHA-256, and the count of evidence boxes that could not be drawn | `run_no` increases per document; append-only (the app role has no UPDATE/DELETE; a trigger blocks UPDATE for everyone) |
| `extraction_field_results` | Per field: value, calibrated `confidence`, `raw_confidence`, `method` (PDF_TEXT_*/OCR_*/LLM/MISSING), reasons, evidence count | A missing value has no confidence and no evidence; a value without evidence carries `NO_EVIDENCE` |
| `extraction_evidence.run_id`, `.line_no` | Links each box to its run and line | Boxes are normalised and checked (`0 ≤ x0 < x1 ≤ 1`) |
| `field_corrections.run_id`, `ai_method`, `ai_had_evidence`, `document_revision` | AI value vs human value with the AI context (input of anomaly A8) | Append-only |
| `ai_classifications` | Mail, thread, attachment or document classification: label, predicted label, confidence, probabilities, decision, flags, evidence, model version, human review | `REVIEW_REQUIRED` ⇒ label `UNKNOWN`; AI columns immutable; only the review may be added |
| `matching_candidates.raw_score`, `reasons`, `anchors`, `proposed_line_links`, `candidate_rank`, `ai_recommendation` | Full `MatchingCandidate` contract | Immutable; never creates a decision, allocation or ledger row |
| `invoices.due_date` | Payment due date (OVERDUE) | `due_date ≥ invoice_date` |
| `documents.doc_type = 'UNKNOWN'` | Unclassified documents | Never reaches the ledger |

Functions (SECURITY INVOKER, so RLS applies, unless noted):

| Function | Behaviour |
|---|---|
| `ai_store_extraction(document, payload, actor)` | Stores a nested or flat v2 result, or a v1 result, without loss. Rejects a `document_type` that differs from the document. Fills `documents.language`, and fills `invoices.po_reference` unless a human has corrected it |
| `ai_record_correction(document, field, human_value, actor)` | Records a change against the latest AI run. Returns NULL when there is no AI run, or when the value is unchanged (`1500` = `1500.00`) |
| `ai_store_classification`, `ai_store_anomalies`, `ai_store_duplicates`, `ai_store_match_candidates` | Persist the `ai.intelligence` outputs idempotently |
| `docflow_doc_type_for_label(label)` | Maps classifier labels to `doc_type` (`PURCHASE_ORDER` → `PO`; unknown → `UNKNOWN`) |
| `jobs_claim_next` / `jobs_requeue_stuck` (SECURITY DEFINER) | Work across tenants when no tenant context is set (worker); stay tenant-scoped when it is set |
| `jobs_complete`, `jobs_fail` | Success; retry with backoff `2^attempts` minutes, then `DEAD` |
| `connection_purge_content(connection, actor, reason)` | Redacts mailbox content and cursors after a disconnect. Keeps identities and hashes. Audited |

Guards added or replaced:
- **Allocation guard:** the sum of POSTED allocations never exceeds the source line amount (the line is row-locked).
- **Ledger:** at most one INVOICE/CREDIT posting and one REVERSAL per allocation. A REVERSAL must exactly negate the posting. A CORRECTION keeps the running total within the authorised amount.
- **Payments:** only on APPROVED invoices, and never above gross − credits.
- **Anomaly resolution:** a RESOLVED or DISMISSED anomaly needs a note.
- **Revisions:** any business edit raises `documents.revision` once per transaction.

Views: `v_document_ai_fields`, `v_ai_correction_feed`, `v_current_approval_steps`,
`v_invoice_payment_status` (UNPAID / PARTIALLY_PAID / PAID / OVERDUE),
`v_po_lifecycle_status` (execution, invoicing, payment and document status, independently)
and `v_extraction_quality` (rebuilt on field results).

## Migration 139: backend authentication and workflow contract

Objects the backend requires (`backend/app/db/session.py` lists `139` in `REQUIRED_MIGRATIONS`).

| Object | Purpose | Key rules |
|---|---|---|
| `users.mfa_setup_expires_at` | Deadline of a pending, not yet confirmed TOTP setup | NULL when no setup is pending |
| `users.mfa_last_step` | Last accepted TOTP time step (replay protection) | `BIGINT NOT NULL DEFAULT -1`, `≥ -1` |
| `auth_mfa_challenges` | Login and enrollment MFA challenges: SHA-256 token hash, purpose, encrypted pending secret (enrollment only), role and password timestamp at issue, expiry, attempt counter, consumption time | Tenant RLS; composite FK to `users(company_id, id)`; `purpose IN ('LOGIN','ENROLL')`; only `ENROLL` may hold a secret; hash is 64 hex characters; the app role cannot DELETE |
| `documents.analysis_status` | Automatic analysis gate for approval | `NOT_RUN` (default) / `READY` / `FAILED`; approval requires `READY` |
| `approval_steps.policy_digest` | SHA-256 of the approval policy in force when the step was recorded | NULL (pre-139 steps, treated as stale) or 64 hex characters |
| role `docflow_worker` | NOLOGIN role used by background workers only to discover tenants | No table privileges; worker login roles need `GRANT docflow_worker TO <login>` |

Functions (SECURITY DEFINER, owned by `docflow_owner`, `search_path` pinned):

| Function | Behaviour |
|---|---|
| `auth_ip_attempts_recent(ip, since)` | Number of authentication attempts from an address since a time (pre-tenant; per-IP limit of 20 per minute). EXECUTE: `docflow_app` |
| `docflow_worker_companies()` | Company ids for worker cycles. EXECUTE: `docflow_worker` |

## Migration 140: financial lifecycle links

| Object | Purpose | Key rules |
|---|---|---|
| `invoice_due_dates` | Due date verified by a user against an evidence document | One row per invoice (`UNIQUE (company_id, invoice_id)`, upserted); composite FKs to invoice, evidence document and verifying user; tenant RLS; the app role cannot DELETE |
| `order_document_links` | Explicit link of a supporting document to a purchase order | `UNIQUE (company_id, purchase_order_id, document_id)` (idempotent insert); composite FKs; tenant RLS; insert-only for the app role |
