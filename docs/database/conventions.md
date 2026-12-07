# Database Conventions

- **DB target:** PostgreSQL **16**; SQL features also compatible with later releases where tested.
- **Object naming:** plural snake_case application table names; `id` UUID PK and `company_id` UUID tenant FK.
- **UUID:** `gen_random_uuid()` defaults; no application-side sequential counters.
- **Foreign keys:** `fk_<child>_<parent_role>`; composite `(company_id, foreign_id)` references `(company_id, id)` for every tenant-owned relation.
- **Indexes:** `ix_*` for nonunique and `uq_*` for unique; unique constraints create their own indexes.
- **Timestamps:** `TIMESTAMPTZ` for upload/review/approval/event timestamps, `DATE` for invoice/PO calendar dates; APIs use ISO 8601 with timezone/UTC.
- **Currency:** default `EGP`; three uppercase letter codes where permitted. Financial totals `NUMERIC(14,2)`, unit prices `NUMERIC(14,4)` to retain fractional currency values, quantities `NUMERIC(18,3)`.
- **Nullability:** optional extraction results can be NULL while under processing; required keys and identities NOT NULL.
- **Document statuses:** `UPLOADED`, `PROCESSING`, `PENDING_REVIEW`, `REVIEWED`, `APPROVED`, `DUPLICATE` (no `FAILED` state in assigned contract).
- **Company-level isolation:** composite FKs prevent cross-company reference integrity violations; SELECT authorization is a separate Backend or RLS responsibility. Do not connect API as superuser.
- **Security:** use strong password hashing in Backend (`Argon2id`); no plaintext passwords. Never commit `.env` or production data.
- **Files:** store original BYTEA with SHA-256 digest and MIME metadata, size <= 10 MiB; Backend checks actual format and hash.
- **Duplicate invoices:** permitted; flag them using `duplicate_flags` for review.
- **Migrations:** dbmate `-- migrate:up/down`; use migration for every change post-handoff. Do not replay historical 01_create_schema.sql on a migrated database.
- **View semantics:** processed = four post-processing status values; potential duplicate = doc status DUPLICATE or unresolved outgoing flag. Confirm semantics with Backend Product Owner.
