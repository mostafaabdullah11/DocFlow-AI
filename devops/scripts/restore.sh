#!/usr/bin/env bash

# ==========================================
# DOCFLOW AI - POSTGRESQL RESTORE (ISOLATED)
# OPS-01 §V. Restore a pg_dump archive into an isolated database and verify it.
# ==========================================
#
# Usage:
#   RESTORE_DATABASE_URL=postgres://user@host:5432/docflow_restore_test \
#       bash devops/scripts/restore.sh backups/docflow-....dump
#
# Safety rules:
#   * The target database name must end in _test or _restore. Restoring over
#     the live application database is intentionally not supported here;
#     production recovery is a documented manual decision (docs/devops/backup-recovery.md).
#   * The target database must already exist and should be empty.
#
# After restoring, the script prints record counts for the core tables so the
# operator can compare them with the source database.

set -euo pipefail

FILE="${1:?Usage: restore.sh <backup.dump>}"
URL="${RESTORE_DATABASE_URL:?Set RESTORE_DATABASE_URL}"
NAME="$(basename "${URL%%\?*}")"

case "$NAME" in
    *_test|*_restore) ;;
    *)
        echo "Refusing to restore into '$NAME': target name must end in _test or _restore." >&2
        exit 1
        ;;
esac

if [[ ! -s "$FILE" ]]; then
    echo "Backup file not found or empty: $FILE" >&2
    exit 1
fi

if [[ -f "$FILE.sha256" ]] && command -v sha256sum >/dev/null 2>&1; then
    ( cd "$(dirname "$FILE")" && sha256sum --check --status "$(basename "$FILE").sha256" ) || {
        echo "Checksum mismatch for $FILE" >&2
        exit 1
    }
fi

existing="$(psql --dbname "$URL" -tAc "SELECT count(*) FROM pg_tables WHERE schemaname = 'public'")"
if [[ "$existing" != "0" ]]; then
    echo "Target database '$NAME' is not empty ($existing tables). Use a fresh database." >&2
    exit 1
fi

pg_restore --no-owner --no-privileges --exit-on-error --dbname "$URL" "$FILE"

echo "Restore completed into $NAME. Record counts:"
psql --dbname "$URL" -v ON_ERROR_STOP=1 -P pager=off -c "
SELECT 'companies' AS table_name, count(*) FROM companies
UNION ALL SELECT 'users', count(*) FROM users
UNION ALL SELECT 'documents', count(*) FROM documents
UNION ALL SELECT 'documents_with_bytes', count(*) FROM documents WHERE file_data IS NOT NULL
UNION ALL SELECT 'invoices', count(*) FROM invoices
UNION ALL SELECT 'invoice_items', count(*) FROM invoice_items
UNION ALL SELECT 'purchase_orders', count(*) FROM purchase_orders
UNION ALL SELECT 'po_items', count(*) FROM po_items
UNION ALL SELECT 'validation_issues', count(*) FROM validation_issues
UNION ALL SELECT 'duplicate_flags', count(*) FROM duplicate_flags
UNION ALL SELECT 'po_matches', count(*) FROM po_matches
UNION ALL SELECT 'schema_migrations', count(*) FROM schema_migrations;"
