# Database documentation index

The v1 documents in this folder (`data-dictionary.md`, `erd-source.mmd`,
`erd-source.drawio`, `erd.png`) describe migrations `001`–`019`. The current schema
(migrations `001`–`140`) is documented in one guide next to the SQL:
[database/README.md](../../database/README.md).

| Topic | Where |
|---|---|
| ERD v2 (rendered picture) | [erd-v2.png](erd-v2.png); its source is kept verbatim in [database/README.md, section E.9](../../database/README.md#e9-legacy-erd-source-superseded) |
| Current ERDs (high-level, domain map, 18 detailed diagrams) | [database/README.md, sections E.3–E.4](../../database/README.md#e3-high-level-erd) |
| Relationship summary and relational mapping of every table | [database/README.md, sections E.5–E.6](../../database/README.md#e5-relationship-summary) |
| Schema v2 objects by migration (former data dictionary v2, migrations 138–140) | [database/README.md, section E.8](../../database/README.md#e8-schema-v2-objects-by-migration-former-data-dictionary) |
| Row-level security, roles, privileged functions, integrity rules | [database/README.md, section F](../../database/README.md#f-constraints-security-and-rls) |
| Audit hash chain design | [database/README.md, section F.5](../../database/README.md#f5-tamper-evident-audit-log-migrations-105-and-137) |
| Reconciliation ledger | [database/README.md, section F.6](../../database/README.md#f6-matching-and-the-reconciliation-ledger-migrations-132-to-136) |
| Migration guide and rollback | [database/README.md, section G](../../database/README.md#g-migration-guide) |
| Tested setup, acceptance review, measured performance | [database/README.md, section H](../../database/README.md#h-tested-setup-and-testing) |
| Demo accounts and reset | [database/README.md, section H.6](../../database/README.md#h6-demo-data-and-demo-accounts-synthetic-never-production) |
| Verified / open gates | [database/README.md, sections J–K](../../database/README.md#j-phase-1-checklist) |
