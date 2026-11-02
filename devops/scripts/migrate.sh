
#!/usr/bin/env bash
set -euo pipefail

ACTION="${1:-status}"
MIGRATIONS_DIR="${MIGRATIONS_DIR:-database/migrations}"
DB_NAME="docflow_migration_test"
DBMATE_IMAGE="ghcr.io/amacneil/dbmate:2.37.0"

if [[ "$ACTION" != "up" && "$ACTION" != "status" && "$ACTION" != "rollback" ]]; then
  echo "Invalid action: $ACTION" >&2
  exit 1
fi

if [[ ! -d "$MIGRATIONS_DIR" ]] ||
   ! find "$MIGRATIONS_DIR" -maxdepth 1 -name '*.sql' | grep -q .; then
  echo "No SQL migration files found." >&2
  exit 1
fi

CONTAINER_ID="$(docker compose ps -q db)"

if [[ -z "$CONTAINER_ID" ]]; then
  echo "PostgreSQL container is not running." >&2
  exit 1
fi

NETWORK="$(docker inspect "$CONTAINER_ID" \
  --format '{{range $name, $_ := .NetworkSettings.Networks}}{{$name}}{{end}}')"

DB_USER="$(docker compose exec -T db printenv POSTGRES_USER | tr -d '\r\n')"
DB_PASSWORD="$(docker compose exec -T db printenv POSTGRES_PASSWORD | tr -d '\r\n')"

export DB_USER DB_PASSWORD DB_NAME

DATABASE_URL="$(python3 -c '
import os
from urllib.parse import quote

user = quote(os.environ["DB_USER"], safe="")
password = quote(os.environ["DB_PASSWORD"], safe="")
database = os.environ["DB_NAME"]

print(f"postgres://{user}:{password}@db:5432/{database}?sslmode=disable")
')"

export DATABASE_URL

docker run --rm \
  --network "$NETWORK" \
  --env DATABASE_URL \
  --volume "$(pwd)/$MIGRATIONS_DIR:/db/migrations:ro" \
  "$DBMATE_IMAGE" \
  --migrations-dir /db/migrations \
  --no-dump-schema \
  "$ACTION"
