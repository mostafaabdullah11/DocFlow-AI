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
