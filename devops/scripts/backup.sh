#!/usr/bin/env bash

# ==========================================
# DOCFLOW AI - POSTGRESQL BACKUP
# OPS-01 §V. Logical backup with pg_dump (custom format).
# ==========================================
#
# DocFlow AI stores business records AND original document bytes in
# PostgreSQL, so one database dump contains everything needed to recover.
#
# Usage:
#   BACKUP_DATABASE_URL=postgres://user@host:5432/docflow_db \
#       bash devops/scripts/backup.sh [output-directory]
#
#   # Docker Compose database (runs pg_dump inside the db container):
#   BACKUP_MODE=compose bash devops/scripts/backup.sh backups/
#
# Credentials: put the password in PGPASSWORD / ~/.pgpass or in the URL
# supplied by a secret store. Never commit backups or credentials.
#
# Environment:
#   BACKUP_DATABASE_URL  connection URL (direct mode)
#   BACKUP_MODE          "direct" (default) or "compose"
#   COMPOSE_PROJECT      Compose project name (default docflow-ai)
#   BACKUP_RETENTION_DAYS delete dumps older than this many days (default 14)

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="${1:-$ROOT/backups}"
MODE="${BACKUP_MODE:-direct}"
RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-14}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"

mkdir -p "$OUT_DIR"
chmod 700 "$OUT_DIR" 2>/dev/null || true
umask 077

case "$MODE" in
    direct)
        URL="${BACKUP_DATABASE_URL:?Set BACKUP_DATABASE_URL}"
        NAME="$(basename "${URL%%\?*}")"
        FILE="$OUT_DIR/docflow-${NAME}-${STAMP}.dump"
        pg_dump --format=custom --no-owner --no-privileges \
            --file "$FILE" --dbname "$URL"
        ;;
    compose)
        PROJECT="${COMPOSE_PROJECT:-docflow-ai}"
        FILE="$OUT_DIR/docflow-compose-${STAMP}.dump"
        docker compose -p "$PROJECT" exec -T db sh -ec \
            'pg_dump --format=custom --no-owner --no-privileges -U "$POSTGRES_USER" -d "$POSTGRES_DB"' \
            > "$FILE"
        ;;
    *)
        echo "Invalid BACKUP_MODE: $MODE" >&2
        exit 1
        ;;
esac

# Verify the archive is readable and not empty before reporting success.
if [[ ! -s "$FILE" ]] || ! pg_restore --list "$FILE" >/dev/null 2>&1; then
    echo "Backup verification failed: $FILE is empty or unreadable." >&2
    rm -f "$FILE"
    exit 1
fi

if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$FILE" > "$FILE.sha256"
fi

# Retention: remove dumps older than RETENTION_DAYS (only files this script creates).
find "$OUT_DIR" -maxdepth 1 -type f \( -name 'docflow-*.dump' -o -name 'docflow-*.dump.sha256' \) \
    -mtime +"$RETENTION_DAYS" -delete

echo "Backup created: $FILE ($(wc -c < "$FILE") bytes)"
echo "Tables in archive: $(pg_restore --list "$FILE" | grep -c ' TABLE DATA ')"
