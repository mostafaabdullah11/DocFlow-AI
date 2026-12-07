# DocFlow AI — PostgreSQL Backup and Recovery

DocFlow AI keeps **everything** in PostgreSQL: companies, users, documents,
the original file bytes (`documents.file_data`), extracted invoices/POs and
items, validation issues, duplicate flags, PO matches and review/approval
records. One database backup therefore restores the whole application state.

## 1. Method

Logical backups with `pg_dump --format=custom` via
[`devops/scripts/backup.sh`](../../devops/scripts/backup.sh):

```bash
# Database reachable from the host (direct mode)
export PGPASSWORD=…            # or ~/.pgpass / secret store — never commit it
BACKUP_DATABASE_URL=postgres://docflow_user@127.0.0.1:5432/docflow_db \
  bash devops/scripts/backup.sh /secure/backups

# Docker Compose database (pg_dump runs inside the db container)
BACKUP_MODE=compose bash devops/scripts/backup.sh /secure/backups
```

The script:

* writes `docflow-<db>-<UTC timestamp>.dump` with permissions `600` in a `700` directory;
* verifies the archive with `pg_restore --list` and deletes it if unreadable;
* writes a `.sha256` checksum;
* deletes this script's dumps older than `BACKUP_RETENTION_DAYS` (default 14).

## 2. Schedule and retention

| Item | Policy |
|---|---|
| Frequency | Daily at 02:00 server time, plus a manual backup before every release or migration |
| Retention | 14 daily backups (`BACKUP_RETENTION_DAYS=14`); keep release-time backups until the next release is verified |
| Storage | Outside the database host (encrypted object storage or managed-provider backups); never in the Git repository (`backups/` must not be committed) |
| Credentials | Read-only/backup role; password from the hosting secret store or `~/.pgpass` |

Example cron entry on a Linux host:

```cron
0 2 * * * cd /opt/docflow-ai && BACKUP_MODE=compose bash devops/scripts/backup.sh /var/backups/docflow >> /var/log/docflow-backup.log 2>&1
```

When a managed PostgreSQL provider is selected, enable its automated daily
backups/point-in-time recovery **in addition** to these logical dumps.
**Status: BLOCKED** — no hosting provider has been selected, so the schedule
above has not been installed on any server.

## 3. Restore procedure (isolated database)

[`devops/scripts/restore.sh`](../../devops/scripts/restore.sh) restores into an
**empty** database whose name ends in `_test` or `_restore`, checks the
checksum and prints record counts.

```bash
createdb docflow_restore_test
RESTORE_DATABASE_URL=postgres://docflow_user@127.0.0.1:5432/docflow_restore_test \
  bash devops/scripts/restore.sh /secure/backups/docflow-docflow_db-20261204T020000Z.dump
```

Then compare the printed counts with the source and, if needed, start a backend
against the restored database (`DATABASE_URL=…/docflow_restore_test`) and open a
few documents.

### Production recovery (manual decision)

Restoring over the live database is intentionally **not** automated:

1. Stop the backend (`docker compose stop backend frontend`).
2. Take a fresh backup of the damaged database (it may still be needed).
3. Restore the chosen backup into a new database and verify it as above.
4. Point `DATABASE_URL`/`POSTGRES_DB` to the verified database (or rename
   databases during a maintenance window).
5. Start the backend, check `/ready`, run `devops/scripts/smoke-test.sh`.

## 4. Verification results (2026-12-04)

Executed on Windows 11 with PostgreSQL 18 client tools against a disposable
local PostgreSQL test cluster (not production data):

| Step | Result |
|---|---|
| `backup.sh` of `docflow_e2e_test` | PASS — 65,631-byte archive, 11 tables, `pg_restore --list` verified |
| `restore.sh` into empty `docflow_restore_test` | PASS |
| Record counts source vs restored | PASS — companies 23/23, documents 26/26, documents with file bytes 26/26, invoices 19/19, PO matches 3/3, duplicate flags 3/3; plus users 23, invoice items 45, POs 5, PO items 7, validation issues 9, 17 migrations |
| Original file bytes | PASS — identical aggregate MD5 of all `file_data` values in source and restore |
| Guard: restore into a non-empty database | PASS — refused, exit 1 |
| Guard: restore into `docflow_db` (not `_test`/`_restore`) | PASS — refused, exit 1 |

Compose mode (`BACKUP_MODE=compose`) and a scheduled run on a server were
**not run** because Docker and a hosting environment were unavailable.
