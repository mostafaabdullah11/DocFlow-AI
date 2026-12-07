# DocFlow AI — Database Data Dictionary

> PostgreSQL 16 target; 10 application tables / 97 application columns / 24 foreign keys. `schema_migrations` is a tool-maintained table; `v_dashboard_counts` is an aggregate view.

## Schema overview

## `companies`

Company tenants and default invoice currency.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `name` | `TEXT` | YES | `—` | — | — |
| `default_currency` | `VARCHAR(3)` | YES | `'EGP'` | — | — |

**Constraints:**

- `ck_companies_currency` — CHECK

**Indexes (including additional search indexes):**

- PostgreSQL automatically creates indexes for primary/unique constraints.

**Relationships:**

- Root tenant table; no outgoing foreign keys.

## `users`

Company accounts, roles and hashed-password storage.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id) |
| `email` | `TEXT` | YES | `—` | — | — |
| `full_name` | `TEXT` | YES | `—` | — | — |
| `password_hash` | `TEXT` | YES | `—` | — | — |
| `role` | `TEXT` | YES | `—` | — | — |
| `is_active` | `BOOLEAN` | YES | `TRUE` | — | — |

**Constraints:**

- `fk_users_company` — FOREIGN KEY
- `uq_users_company_id` — UNIQUE
- `ck_users_role` — CHECK
- `ck_users_email_nonblank` — CHECK

**Indexes (including additional search indexes):**

- `CREATE UNIQUE INDEX uq_users_email_ci ON users (lower(btrim(email)));`

**Relationships:**

- `users(company_id)` → `companies(id)` (many-to-one).

## `documents`

Original binary files, OCR/AI results, processing workflow and approvals.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); users(company_id, id); users(company_id, id); users(company_id, id) |
| `uploaded_by` | `UUID` | YES | `—` | — | users(company_id, id) |
| `doc_type` | `TEXT` | YES | `—` | — | — |
| `status` | `TEXT` | YES | `'UPLOADED'` | — | — |
| `extraction_outcome` | `TEXT` | YES | `—` | — | — |
| `original_filename` | `TEXT` | YES | `—` | — | — |
| `mime_type` | `TEXT` | YES | `—` | — | — |
| `size_bytes` | `BIGINT` | YES | `—` | — | — |
| `sha256` | `TEXT` | YES | `—` | — | — |
| `file_data` | `BYTEA` | YES | `—` | — | — |
| `ocr_text` | `TEXT` | NO | `—` | — | — |
| `ai_raw` | `JSONB` | NO | `—` | — | — |
| `error_message` | `TEXT` | NO | `—` | — | — |
| `reviewed_by` | `UUID` | NO | `—` | — | users(company_id, id) |
| `reviewed_at` | `TIMESTAMPTZ` | NO | `—` | — | — |
| `approved_by` | `UUID` | NO | `—` | — | users(company_id, id) |
| `approved_at` | `TIMESTAMPTZ` | NO | `—` | — | — |

**Constraints:**

- `fk_documents_company` — FOREIGN KEY
- `uq_documents_company_id` — UNIQUE
- `fk_documents_uploader` — FOREIGN KEY
- `fk_documents_reviewer` — FOREIGN KEY
- `fk_documents_approver` — FOREIGN KEY
- `ck_documents_type` — CHECK
- `ck_documents_status` — CHECK
- `ck_documents_approved_has_approver` — CHECK
- `ck_documents_mime` — CHECK
- `ck_documents_size` — CHECK
- `ck_documents_file_bytes_match` — CHECK
- `ck_documents_sha256_format` — CHECK

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_documents_company_status_type ON documents (company_id, status, doc_type);`
- `CREATE INDEX ix_documents_company_hash ON documents (company_id, sha256) WHERE sha256 IS NOT NULL;`
- `CREATE INDEX ix_documents_uploader ON documents (company_id, uploaded_by);`
- `CREATE INDEX ix_documents_reviewer ON documents (company_id, reviewed_by) WHERE reviewed_by IS NOT NULL;`
- `CREATE INDEX ix_documents_approver ON documents (company_id, approved_by) WHERE approved_by IS NOT NULL;`
- `CREATE INDEX ix_documents_company_doc_type ON documents (company_id, doc_type);`

**Relationships:**

- `documents(company_id)` → `companies(id)` (many-to-one).
- `documents(company_id, uploaded_by)` → `users(company_id, id)` (many-to-one).
- `documents(company_id, reviewed_by)` → `users(company_id, id)` (many-to-one).
- `documents(company_id, approved_by)` → `users(company_id, id)` (many-to-one).

## `invoices`

Extracted invoice headers (duplicates deliberately allowed).

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); documents(company_id, id) |
| `document_id` | `UUID` | YES | `—` | — | documents(company_id, id) |
| `invoice_number` | `TEXT` | NO | `—` | — | — |
| `supplier_name` | `TEXT` | NO | `—` | — | — |
| `invoice_date` | `DATE` | NO | `—` | — | — |
| `currency` | `VARCHAR(3)` | NO | `—` | — | — |
| `subtotal` | `NUMERIC(14,2)` | NO | `—` | — | — |
| `tax_amount` | `NUMERIC(14,2)` | NO | `—` | — | — |
| `discount_amount` | `NUMERIC(14,2)` | NO | `—` | — | — |
| `total_amount` | `NUMERIC(14,2)` | NO | `—` | — | — |
| `field_confidence` | `JSONB` | NO | `—` | — | — |
| `normalized_number` | `TEXT` | NO | `—` | — | — |
| `normalized_supplier` | `TEXT` | NO | `—` | — | — |

**Constraints:**

- `fk_invoices_company` — FOREIGN KEY
- `uq_invoices_company_id` — UNIQUE
- `fk_invoices_document` — FOREIGN KEY
- `ck_invoices_currency` — CHECK

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_invoices_company_document ON invoices (company_id, document_id);`
- `CREATE INDEX ix_invoices_normalized_search ON invoices (company_id, normalized_supplier, normalized_number);`
- `CREATE INDEX ix_invoices_company_invoice_no ON invoices (company_id, normalized_number);`
- `CREATE INDEX ix_invoices_company_date ON invoices (company_id, invoice_date DESC);`

**Relationships:**

- `invoices(company_id)` → `companies(id)` (many-to-one).
- `invoices(company_id, document_id)` → `documents(company_id, id)` (many-to-one).

## `invoice_items`

Extracted invoice line items.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); invoices(company_id, id) |
| `invoice_id` | `UUID` | YES | `—` | — | invoices(company_id, id) |
| `line_no` | `INTEGER` | YES | `—` | — | — |
| `description` | `TEXT` | NO | `—` | — | — |
| `quantity` | `NUMERIC(18,3)` | NO | `—` | — | — |
| `unit_price` | `NUMERIC(14,4)` | NO | `—` | — | — |
| `line_total` | `NUMERIC(14,2)` | NO | `—` | — | — |

**Constraints:**

- `fk_invoice_items_company` — FOREIGN KEY
- `fk_invoice_items_invoice` — FOREIGN KEY
- `uq_invoice_items_line` — UNIQUE
- `ck_invoice_items_line_no` — CHECK

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_invoice_items_invoice ON invoice_items (company_id, invoice_id);`

**Relationships:**

- `invoice_items(company_id)` → `companies(id)` (many-to-one).
- `invoice_items(company_id, invoice_id)` → `invoices(company_id, id)` (many-to-one).

## `purchase_orders`

Extracted purchase order headers.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); documents(company_id, id) |
| `document_id` | `UUID` | YES | `—` | — | documents(company_id, id) |
| `po_number` | `TEXT` | NO | `—` | — | — |
| `supplier_name` | `TEXT` | NO | `—` | — | — |
| `order_date` | `DATE` | NO | `—` | — | — |
| `currency` | `VARCHAR(3)` | NO | `—` | — | — |
| `total_amount` | `NUMERIC(14,2)` | NO | `—` | — | — |
| `field_confidence` | `JSONB` | NO | `—` | — | — |
| `normalized_number` | `TEXT` | NO | `—` | — | — |
| `normalized_supplier` | `TEXT` | NO | `—` | — | — |

**Constraints:**

- `fk_purchase_orders_company` — FOREIGN KEY
- `uq_purchase_orders_company_id` — UNIQUE
- `fk_purchase_orders_document` — FOREIGN KEY
- `ck_purchase_orders_currency` — CHECK

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_purchase_orders_company_document ON purchase_orders (company_id, document_id);`
- `CREATE INDEX ix_purchase_orders_normalized_search ON purchase_orders (company_id, normalized_supplier, normalized_number);`
- `CREATE INDEX ix_purchase_orders_company_po_no ON purchase_orders (company_id, normalized_number);`

**Relationships:**

- `purchase_orders(company_id)` → `companies(id)` (many-to-one).
- `purchase_orders(company_id, document_id)` → `documents(company_id, id)` (many-to-one).

## `po_items`

Extracted purchase order line items.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); purchase_orders(company_id, id) |
| `purchase_order_id` | `UUID` | YES | `—` | — | purchase_orders(company_id, id) |
| `line_no` | `INTEGER` | YES | `—` | — | — |
| `description` | `TEXT` | NO | `—` | — | — |
| `quantity` | `NUMERIC(18,3)` | NO | `—` | — | — |
| `unit_price` | `NUMERIC(14,4)` | NO | `—` | — | — |
| `line_total` | `NUMERIC(14,2)` | NO | `—` | — | — |

**Constraints:**

- `fk_po_items_company` — FOREIGN KEY
- `fk_po_items_purchase_order` — FOREIGN KEY
- `uq_po_items_line` — UNIQUE
- `ck_po_items_line_no` — CHECK

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_po_items_po ON po_items (company_id, purchase_order_id);`

**Relationships:**

- `po_items(company_id)` → `companies(id)` (many-to-one).
- `po_items(company_id, purchase_order_id)` → `purchase_orders(company_id, id)` (many-to-one).

## `po_matches`

Many-to-many invoice/PO comparison outcomes and differences JSON.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); invoices(company_id, id); purchase_orders(company_id, id); users(company_id, id) |
| `invoice_id` | `UUID` | YES | `—` | — | invoices(company_id, id) |
| `purchase_order_id` | `UUID` | YES | `—` | — | purchase_orders(company_id, id) |
| `result` | `TEXT` | YES | `—` | — | — |
| `differences` | `JSONB` | NO | `—` | — | — |
| `created_by` | `UUID` | NO | `—` | — | users(company_id, id) |
| `created_at` | `TIMESTAMPTZ` | YES | `now()` | — | — |

**Constraints:**

- `fk_po_matches_company` — FOREIGN KEY
- `fk_po_matches_invoice` — FOREIGN KEY
- `fk_po_matches_po` — FOREIGN KEY
- `fk_po_matches_creator` — FOREIGN KEY
- `ck_po_matches_result` — CHECK
- `uq_po_matches_pair` — UNIQUE

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_po_matches_invoice ON po_matches (company_id, invoice_id);`
- `CREATE INDEX ix_po_matches_po ON po_matches (company_id, purchase_order_id);`
- `CREATE INDEX ix_po_matches_creator ON po_matches (company_id, created_by) WHERE created_by IS NOT NULL;`

**Relationships:**

- `po_matches(company_id)` → `companies(id)` (many-to-one).
- `po_matches(company_id, invoice_id)` → `invoices(company_id, id)` (many-to-one).
- `po_matches(company_id, purchase_order_id)` → `purchase_orders(company_id, id)` (many-to-one).
- `po_matches(company_id, created_by)` → `users(company_id, id)` (many-to-one).

## `validation_issues`

Per-document validation findings and acknowledgement metadata.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); documents(company_id, id); users(company_id, id) |
| `document_id` | `UUID` | YES | `—` | — | documents(company_id, id) |
| `rule_code` | `TEXT` | YES | `—` | — | — |
| `severity` | `TEXT` | YES | `—` | — | — |
| `field_key` | `TEXT` | NO | `—` | — | — |
| `line_no` | `INTEGER` | NO | `—` | — | — |
| `message` | `TEXT` | YES | `—` | — | — |
| `is_acknowledged` | `BOOLEAN` | YES | `FALSE` | — | — |
| `acknowledged_by` | `UUID` | NO | `—` | — | users(company_id, id) |
| `acknowledged_at` | `TIMESTAMPTZ` | NO | `—` | — | — |
| `note` | `TEXT` | NO | `—` | — | — |

**Constraints:**

- `fk_validation_issues_company` — FOREIGN KEY
- `fk_validation_issues_document` — FOREIGN KEY
- `fk_validation_issues_acknowledger` — FOREIGN KEY
- `ck_validation_issues_severity` — CHECK
- `ck_validation_issues_line_no` — CHECK
- `ck_validation_issues_acknowledged_has_user_time` — CHECK

**Indexes (including additional search indexes):**

- `CREATE INDEX ix_validation_issues_document ON validation_issues (company_id, document_id);`
- `CREATE INDEX ix_validation_issues_open ON validation_issues (company_id, document_id) WHERE is_acknowledged = FALSE;`
- `CREATE INDEX ix_validation_issues_ack_by ON validation_issues (company_id, acknowledged_by) WHERE acknowledged_by IS NOT NULL;`

**Relationships:**

- `validation_issues(company_id)` → `companies(id)` (many-to-one).
- `validation_issues(company_id, document_id)` → `documents(company_id, id)` (many-to-one).
- `validation_issues(company_id, acknowledged_by)` → `users(company_id, id)` (many-to-one).

## `duplicate_flags`

Pairs of potentially duplicate documents and resolution audit.

| Column | PostgreSQL type | Required? | Default | Primary key? | Foreign key reference |
|---|---|---|---|---|---|
| `id` | `UUID` | YES | `gen_random_uuid()` | YES | — |
| `company_id` | `UUID` | YES | `—` | — | companies(id); documents(company_id, id); documents(company_id, id); users(company_id, id) |
| `document_id` | `UUID` | YES | `—` | — | documents(company_id, id) |
| `matched_document_id` | `UUID` | YES | `—` | — | documents(company_id, id) |
| `basis` | `TEXT` | YES | `—` | — | — |
| `resolution` | `TEXT` | YES | `'UNRESOLVED'` | — | — |
| `resolved_by` | `UUID` | NO | `—` | — | users(company_id, id) |
| `resolved_at` | `TIMESTAMPTZ` | NO | `—` | — | — |

**Constraints:**

- `fk_duplicate_flags_company` — FOREIGN KEY
- `fk_duplicate_flags_document` — FOREIGN KEY
- `fk_duplicate_flags_matched_document` — FOREIGN KEY
- `fk_duplicate_flags_resolver` — FOREIGN KEY
- `ck_duplicate_flags_basis` — CHECK
- `ck_duplicate_flags_resolution` — CHECK
- `ck_duplicate_flags_not_self` — CHECK
- `ck_duplicate_flags_resolution_has_user_time` — CHECK

**Indexes (including additional search indexes):**

- `CREATE UNIQUE INDEX uq_duplicate_flags_undirected_pair ON duplicate_flags ( company_id, LEAST(document_id, matched_document_id), GREATEST(document_id, matched_document_id) );`
- `CREATE INDEX ix_duplicate_flags_document ON duplicate_flags (company_id, document_id);`
- `CREATE INDEX ix_duplicate_flags_matched ON duplicate_flags (company_id, matched_document_id);`
- `CREATE INDEX ix_duplicate_flags_resolved_by ON duplicate_flags (company_id, resolved_by) WHERE resolved_by IS NOT NULL;`

**Relationships:**

- `duplicate_flags(company_id)` → `companies(id)` (many-to-one).
- `duplicate_flags(company_id, document_id)` → `documents(company_id, id)` (many-to-one).
- `duplicate_flags(company_id, matched_document_id)` → `documents(company_id, id)` (many-to-one).
- `duplicate_flags(company_id, resolved_by)` → `users(company_id, id)` (many-to-one).

## View: `v_dashboard_counts`

Read-only aggregate per company, with zero counts for companies without documents. View fields:

| Field | Meaning |
|---|---|
| `company_id` | Company UUID |
| `total_uploaded_documents` | All uploaded document records |
| `total_processed_documents` | Documents in PENDING_REVIEW, REVIEWED, APPROVED, DUPLICATE status |
| `awaiting_review_documents` | Documents in PENDING_REVIEW status |
| `approved_documents` | Documents in APPROVED status |
| `potential_duplicate_documents` | Documents in DUPLICATE status or with an UNRESOLVED duplicate_flag as document_id |
| `documents_with_validation_warnings` | Distinct documents having one or more WARNING issues |

## Important business behavior

- `password_hash` stores a backend-generated password hash. No SQL password hashing is performed. Backend should use Argon2id with its salt/parameters encoded. Demo user accounts are disabled and contain non-authentic placeholders.
- `sha256` is a required 64-character hexadecimal digest *format*. The database does not recompute the digest from `file_data`. The Backend must compute/verify it.
- `file_data BYTEA` is retained in PostgreSQL; the 10 MiB limit is 10,485,760 bytes.
- Duplicated invoice supplier/number combinations are explicitly permitted.
- Financial total mismatches are intentionally allowed; the Backend stores validation issues instead of rejecting invoices.
- Composite foreign keys prevent cross-company *references*. They do not prevent cross-company SELECT reads; backend scoping or PostgreSQL RLS is still needed.
- `companies.default_currency` defaults to EGP while permitting other three-letter uppercase codes; product owner confirmation required if EGP must be immutable.
- Field confidence and match differences are JSONB.
- `extraction_outcome` is nullable TEXT. Migration 091 constrains non-NULL values to `SUCCESS`, `PARTIAL`, or `FAILED`.

## Schema amendments through migration 091

Verified on PostgreSQL 18.6, 2026-11-29.

Current physical schema:
- Business tables: 10
- Columns: 110
- Foreign keys: 24
- SQL migrations: 16

### Timestamp fields

| Table | Column | Type | Nullable | Default |
|---|---|---|---|---|
| companies | created_at | TIMESTAMPTZ | No | now() |
| users | created_at | TIMESTAMPTZ | No | now() |
| documents | created_at | TIMESTAMPTZ | No | now() |
| documents | updated_at | TIMESTAMPTZ | No | now() |
| invoices | created_at | TIMESTAMPTZ | No | now() |
| purchase_orders | created_at | TIMESTAMPTZ | No | now() |

Document timestamps were introduced by migration 080.
The other creation timestamps were introduced by migration 090.

For existing rows, adding these fields supplies the migration-time
default; it does not reconstruct historical creation times.

The updated_at default does not automatically update on subsequent
writes. The application must update this field explicitly or use
an approved database trigger.

### Extraction outcome

Migration 091 adds the CHECK constraint:

`ck_documents_extraction_outcome`

Allowed values:
- SUCCESS
- PARTIAL
- FAILED
- NULL, before an extraction outcome is available

### Seed data contract

The unresolved duplicate demonstration document has status
PENDING_REVIEW with a duplicate flag resolution of UNRESOLVED.

Seed confidence JSON uses the key `header.total_amount`,
matching the AI extraction field path.

### Dashboard contract awaiting product confirmation

The existing dashboard view counts a processed document when
status is PENDING_REVIEW, REVIEWED, APPROVED, or DUPLICATE.

Potential duplicates are counted using DUPLICATE status or an
UNRESOLVED duplicate flag attached as document_id.

The warning metric counts documents with any WARNING severity,
including acknowledged warnings.

These definitions remain unchanged pending M3/product approval.