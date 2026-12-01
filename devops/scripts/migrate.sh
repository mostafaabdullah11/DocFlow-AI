#!/usr/bin/env bash

# ==========================================
# DOCFLOW AI - DATABASE MIGRATION SCRIPT
# Linux / Bash
# ==========================================

set -euo pipefail

# ------------------------------------------
# Configuration
# ------------------------------------------

ACTION="${1:-status}"
PROJECT_NAME="${2:-docflow-ai}"
DB_NAME="${3:-}"
ALLOW_ROLLBACK="${4:-}"

DBMATE_IMAGE="ghcr.io/amacneil/dbmate:2.37.0"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

cd "$ROOT"

MIGRATIONS_DIR="$ROOT/database/migrations"

# ------------------------------------------
# Validate action
# ------------------------------------------

case "$ACTION" in
    up|status|rollback)
        ;;
    *)
        echo "Invalid action: $ACTION" >&2
        exit 1
        ;;
esac

# ------------------------------------------
# Check required dependencies
# ------------------------------------------

for dependency in docker python3; do
    if ! command -v "$dependency" >/dev/null 2>&1; then
        echo "Required dependency missing: $dependency" >&2
        exit 1
    fi
done

if ! docker info >/dev/null 2>&1; then
    echo "Docker Engine is not running." >&2
    exit 1
fi

# ------------------------------------------
# Check migration files
# ------------------------------------------

if [[ ! -d "$MIGRATIONS_DIR" ]]; then
    echo "Migration directory not found." >&2
    exit 1
fi

shopt -s nullglob
FILES=("$MIGRATIONS_DIR"/*.sql)
MIGRATION_COUNT="${#FILES[@]}"

if [[ "$MIGRATION_COUNT" -eq 0 ]]; then
    echo "No SQL migration files found." >&2
    exit 1
fi

# ------------------------------------------
# Find PostgreSQL container
# ------------------------------------------

CONTAINER_ID="$(
    docker compose -p "$PROJECT_NAME" ps -q db
)"

if [[ -z "$CONTAINER_ID" ]]; then
    echo "PostgreSQL container is not running." >&2
    exit 1
fi

# ------------------------------------------
# Read database configuration
# ------------------------------------------

DB_USER="$(
    docker compose -p "$PROJECT_NAME" \
        exec -T db printenv POSTGRES_USER | tr -d '\r'
)"

DB_PASSWORD="$(
    docker compose -p "$PROJECT_NAME" \
        exec -T db printenv POSTGRES_PASSWORD | tr -d '\r'
)"

DEFAULT_DB="$(
    docker compose -p "$PROJECT_NAME" \
        exec -T db printenv POSTGRES_DB | tr -d '\r'
)"

if [[ -z "$DB_USER" || -z "$DB_PASSWORD" || -z "$DEFAULT_DB" ]]; then
    echo "PostgreSQL configuration is incomplete." >&2
    exit 1
fi

DB_NAME="${DB_NAME:-$DEFAULT_DB}"

# ------------------------------------------
# Database safety checks
# ------------------------------------------

if [[ ! "$DB_NAME" =~ ^[a-zA-Z0-9_]+$ ]]; then
    echo "Invalid database name." >&2
    exit 1
fi

if [[ "$DB_NAME" != "$DEFAULT_DB" && "$DB_NAME" != *_test ]]; then
    echo "Additional databases must end with _test." >&2
    exit 1
fi

if [[ "$ACTION" == "rollback" ]]; then

    if [[ "$ALLOW_ROLLBACK" != "--allow-rollback" ]]; then
        echo "Rollback requires --allow-rollback." >&2
        exit 1
    fi

    if [[ "$DB_NAME" != *_test || "$DB_NAME" == "$DEFAULT_DB" ]]; then
        echo "Rollback is restricted to separate test databases." >&2
        exit 1
    fi

fi

# ------------------------------------------
# Discover private database network
# ------------------------------------------

NETWORK="$(
    docker inspect "$CONTAINER_ID" \
        --format '{{range $name, $config := .NetworkSettings.Networks}}{{println $name}}{{end}}' |
        grep '_database_network$' || true
)"

if [[ -z "$NETWORK" ]]; then
    echo "Database network not found." >&2
    exit 1
fi

# ------------------------------------------
# Generate encoded connection URL
# ------------------------------------------

export DB_USER DB_PASSWORD DB_NAME

DATABASE_URL="$(python3 -c '
import os
from urllib.parse import quote

user = quote(os.environ["DB_USER"], safe="")
password = quote(os.environ["DB_PASSWORD"], safe="")
database = quote(os.environ["DB_NAME"], safe="")

print(
    f"postgres://{user}:{password}@db:5432/"
    f"{database}?sslmode=disable"
)
')"

export DATABASE_URL

unset DB_PASSWORD

# ------------------------------------------
# Display non-sensitive information
# ------------------------------------------

echo
echo "DocFlow AI - Database Migration"
echo "Project: $PROJECT_NAME"
echo "Database: $DB_NAME"
echo "Action: $ACTION"
echo "Migration files: $MIGRATION_COUNT"
echo

# ------------------------------------------
# Map rollback to dbmate down
# ------------------------------------------

DBMATE_ACTION="$ACTION"

if [[ "$ACTION" == "rollback" ]]; then
    DBMATE_ACTION="down"
fi

# ------------------------------------------
# Execute dbmate
# ------------------------------------------

docker run --rm \
    --network "$NETWORK" \
    --env DATABASE_URL \
    --mount "type=bind,source=$MIGRATIONS_DIR,target=/db/migrations,readonly" \
    "$DBMATE_IMAGE" \
    --wait \
    --migrations-dir /db/migrations \
    --no-dump-schema \
    "$DBMATE_ACTION"

unset DATABASE_URL

echo
echo "Migration command completed successfully."