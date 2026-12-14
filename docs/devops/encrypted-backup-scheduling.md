# OPS-02 E — Encrypted Backup Scheduling and Retention

`devops/scripts/run-encrypted-backup-scheduled.sh` wraps the existing `backup-encrypted.sh` without modifying it or any running service. It verifies the new encrypted archive's SHA-256 checksum, prevents overlapping jobs with `flock`, and removes complete encrypted archive/checksum pairs older than `BACKUP_RETENTION_DAYS` (default 14). It keeps the newest verified archive regardless of age. It refuses repository-local output and symlinked output directories.

## Production prerequisites — not yet installed

- A suitable production host and scheduler, PostgreSQL client matching the server major version, `age`, `sha256sum`, `flock`, and `bash`.
- Dedicated backup database credentials retrieved securely at runtime (`BACKUP_DATABASE_URL`). An ordinary read-only application role might not have permissions for `pg_dump` on all schemas; verify permissions separately. Never commit credentials or the private decryption key.
- A **public** age recipient in `AGE_RECIPIENT`, and an absolute directory outside the Git repo in `BACKUP_OUTPUT_DIR`. Create it in advance with restrictive ownership and permissions.
- An authenticated **off-site** copy of encrypted archives and their checksums, with separately protected decryption keys.
- An independently scheduled restore drill on a fresh, isolated database. Restoring into the live production DB is forbidden without an approved recovery procedure.

Example Linux cron entry (only after configuring the above via a protected external environment file or secret manager):

```cron
0 2 * * * /usr/local/sbin/docflow-backup-runner >> /var/log/docflow-backup.log 2>&1
```

`/usr/local/sbin/docflow-backup-runner` should load secrets from the host's secret manager before calling `bash /opt/docflow-ai/devops/scripts/run-encrypted-backup-scheduled.sh`. Avoid storing database URLs (containing passwords) directly inside crontab. No production schedule is installed by this package.

## Acceptance gates

1. A successful run **against `docflow-ops-test`**, not production, using a short-lived backup credential.
2. Encrypted file and checksum exist and verify; corrupted archives cause failure.
3. New backups are written before retention runs; newest verified backup survives retention.
4. The encrypted archive can be decrypted using the separately protected **private** age identity and restored into a disposable PostgreSQL database with required DB global roles; table, migration, and document counts match.
5. Off-site copy, alerting on job failure, daily scheduled execution, and recovery objectives are proven on the selected staging/production infrastructure.

Current status: wrapper implemented and shell-syntax checked; **no live scheduler, encrypted run through wrapper, or off-site copy has been tested yet**.
