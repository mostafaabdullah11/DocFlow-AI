# DB-01 review decisions - 2026-11-29

## Implemented and locally verified

- Migrations 090 and 091 add core creation timestamps and permitted extraction outcomes.
- 16 migrations apply, roll back, and reapply on PostgreSQL 18.6.
- All 43 database integration tests passed on PostgreSQL 18.6.
- Revised seed data loads successfully on an isolated rebuild database.
- Physical inventory: 10 business tables, 110 columns and 24 foreign keys.
- ERD source, editable draw.io and PNG represent the same Mermaid entities/relationships.

## Dashboard definitions - awaiting M3/product sign-off

The existing `v_dashboard_counts` definition remains **unchanged**.

- Processed: status is `PENDING_REVIEW`, `REVIEWED`, `APPROVED`, or `DUPLICATE`.
- Potential duplicate: status `DUPLICATE`, OR an `UNRESOLVED` flag where the document is `duplicate_flags.document_id` (not the matched_document_id side).
- Validation warnings: any `WARNING`, including acknowledged warnings.
- Counts use distinct document rows from `companies` LEFT JOIN `documents`, not individual flags or warnings.

M3/product must approve whether `PENDING_REVIEW` counts as processed, whether acknowledged warnings should count, and whether a matched counterpart should count as a potential duplicate. A future change requires a new migration and regression tests.

## Outstanding acceptance gate

- GitHub Actions PostgreSQL 16 integration/rebuild run must pass on a PR targeting `development`.
- The local repository's 43-test result does not demonstrate a GitHub CI pass.
- `documents.updated_at` has a database default but does not automatically advance on update; M3 is responsible for update behavior unless a future schema migration adds a trigger.
