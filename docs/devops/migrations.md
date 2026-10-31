
# DocFlow AI — Database Migration Guide

## Overview

DocFlow AI uses PostgreSQL 16 and dbmate 2.37.0
for database schema migrations.

The Database Engineer (M1) owns SQL migration files.
The DevOps Engineer (M5) owns migration automation.

## Migration Location

database/migrations/

## Requirements

- Docker Desktop
- Docker Compose
- PostgreSQL 16 container
- Database environment variables

## Start PostgreSQL

```bash
docker compose up -d db
```

## Windows Migration Commands

Use PowerShell:

```powershell
.\devops\scripts\migrate.ps1 -Action status
.\devops\scripts\migrate.ps1 -Action up
```

## Linux Migration Commands

```bash
bash devops/scripts/migrate.sh status
bash devops/scripts/migrate.sh up
```

## Migration Testing

Migration tests must use an isolated disposable database.

Required verification:

1. Apply all migrations.
2. Verify migration status.
3. Roll back the latest migration.
4. Reapply the migration.
5. Execute database tests.

## Safety

- Never commit database passwords.
- Never run destructive tests against production.
- Never automatically roll back production migrations.
- Use approved SQL migrations from M1.
- Preserve persistent database volumes.

## Current Verification

The following operations were successfully tested
against docflow_migration_test:

- 13 forward migrations applied.
- Latest migration rolled back.
- Latest migration reapplied.
- Final status: 13 applied, 0 pending.

## Known Limitations

Migration SQL files are currently on M1's feature branch.

The Windows PowerShell script has been tested using
temporary migration copies.

The Linux automation script and Database CI still
require complete execution testing.

The temporary migration directory must not be committed.
```
