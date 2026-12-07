#!/usr/bin/env bash

# ==========================================
# DOCFLOW AI - DATABASE INFRASTRUCTURE TESTS
# ==========================================

set -euo pipefail

# ------------------------------------------
# Configuration
# ------------------------------------------

PROJECT_NAME="${1:-docflow-ops-test}"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

DBMATE_IMAGE="ghcr.io/amacneil/dbmate:2.37.0"

REBUILD_DB="docflow_ops_rebuild_test"
TEST_DB="docflow_ops_test"

cd "$ROOT"

# ------------------------------------------
# Safety checks
# ------------------------------------------

if [[ "$PROJECT_NAME" != *-test ]]; then
    echo "Database tests require an isolated Compose test project." >&2
    exit 1
fi

if ! docker info >/dev/null 2>&1; then
    echo "Docker Engine is not running." >&2
    exit 1
fi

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
    echo "Database configuration is incomplete." >&2
    exit 1
fi

if [[ "$DEFAULT_DB" == "$REBUILD_DB" || "$DEFAULT_DB" == "$TEST_DB" ]]; then
    echo "Refusing to modify the application database." >&2
    exit 1
fi

# ------------------------------------------
# Discover Docker network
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
# Discover existing backend test image
# ------------------------------------------

BACKEND_ID="$(
    docker compose -p "$PROJECT_NAME" ps -q backend
)"

if [[ -z "$BACKEND_ID" ]]; then
    echo "Backend container is not running." >&2
    exit 1
fi

BACKEND_IMAGE="$(
    docker inspect "$BACKEND_ID" --format '{{.Image}}'
)"

# ------------------------------------------
# Generate encoded database URLs
# ------------------------------------------

export DB_USER DB_PASSWORD REBUILD_DB TEST_DB

DOCFLOW_REBUILD_DATABASE_URL="$(python3 -c '
import os
from urllib.parse import quote

user = quote(os.environ["DB_USER"], safe="")
password = quote(os.environ["DB_PASSWORD"], safe="")
database = os.environ["REBUILD_DB"]

print(f"postgres://{user}:{password}@db:5432/{database}?sslmode=disable")
')"

DOCFLOW_TEST_DATABASE_URL="$(python3 -c '
import os
from urllib.parse import quote

user = quote(os.environ["DB_USER"], safe="")
password = quote(os.environ["DB_PASSWORD"], safe="")
database = os.environ["TEST_DB"]

print(f"postgres://{user}:{password}@db:5432/{database}?sslmode=disable")
')"

export DOCFLOW_REBUILD_DATABASE_URL
export DOCFLOW_TEST_DATABASE_URL

unset DB_PASSWORD

# ------------------------------------------
# Prepare temporary dbmate binary
# ------------------------------------------

mkdir -p "$ROOT/devops/tmp"

TEMP_DIR="$(mktemp -d "$ROOT/devops/tmp/dbmate.XXXXXX")"
DBMATE_CONTAINER=""

cleanup() {

    if [[ -n "$DBMATE_CONTAINER" ]]; then
        docker rm "$DBMATE_CONTAINER" >/dev/null 2>&1 || true
    fi

    rm -rf "$TEMP_DIR"

    unset DOCFLOW_REBUILD_DATABASE_URL
    unset DOCFLOW_TEST_DATABASE_URL

}

trap cleanup EXIT

DBMATE_CONTAINER="$(docker create "$DBMATE_IMAGE")"

if command -v cygpath >/dev/null 2>&1; then
    DOCKER_TEMP_DIR="$(cygpath -m "$TEMP_DIR")"
else
    DOCKER_TEMP_DIR="$TEMP_DIR"
fi

docker cp \
    "$DBMATE_CONTAINER:/usr/local/bin/dbmate" \
    "$DOCKER_TEMP_DIR/dbmate"

# ------------------------------------------
# Display test configuration
# ------------------------------------------

echo
echo "=========================================="
echo "DocFlow AI - Database Infrastructure Tests"
echo "=========================================="
echo "Project: $PROJECT_NAME"
echo "Application database: $DEFAULT_DB"
echo "Rebuild database: $REBUILD_DB"
echo "Test database: $TEST_DB"
echo "Database network: $NETWORK"
echo

# ------------------------------------------
# Run database rebuild verification
# ------------------------------------------

docker run --rm \
    --network "$NETWORK" \
    --user 0 \
    --env DOCFLOW_REBUILD_DATABASE_URL \
    --env DOCFLOW_TEST_DATABASE_URL \
    --env DOCFLOW_ENABLE_LLM=0 \
    --env APP_ENV=testing \
    --mount "type=bind,source=$ROOT/database,target=/workspace/database,readonly" \
    --mount "type=bind,source=$DOCKER_TEMP_DIR,target=/tools,readonly" \
    --workdir /workspace \
    "$BACKEND_IMAGE" \
    sh -ec '
        cp /tools/dbmate /usr/local/bin/dbmate
        chmod +x /usr/local/bin/dbmate

        dbmate --version

        python database/scripts/verify_rebuild.py --allow-drop
    '

# ------------------------------------------
# Final result
# ------------------------------------------

echo
echo "=========================================="
echo "DATABASE INFRASTRUCTURE TESTS PASSED"
echo "=========================================="