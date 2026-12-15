#!/usr/bin/env bash
# OPS-02-B: manual INITIAL deployment; OPS-02-C will add CD and rollback.
# Usage: bash devops/scripts/deploy-cloud.sh staging|production
set -euo pipefail
ENVIRONMENT="${1:-}"
case "$ENVIRONMENT" in staging|production) ;; *) echo 'Usage: deploy-cloud.sh staging|production' >&2; exit 2;; esac
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
SECRETS="/opt/docflow/$ENVIRONMENT/.env"
[[ -f "$SECRETS" ]] || { echo "Missing secret configuration: $SECRETS" >&2; exit 1; }
[[ -r "$SECRETS" ]] || { echo "Secret configuration is not readable: $SECRETS" >&2; exit 1; }
# Mode 600 is required, not merely recommended.
[[ "$(stat -c %a "$SECRETS")" == '600' ]] || { echo 'Secrets file must have mode 600' >&2; exit 1; }
# Avoid silently running test :dev images on a cloud server.
for name in DOCFLOW_BACKEND_IMAGE DOCFLOW_FRONTEND_IMAGE DOCFLOW_DOMAIN DOCFLOW_EDGE_ALIAS; do
  if ! grep -Eq "^${name}=[^[:space:]]+" "$SECRETS"; then
    echo "Missing nonempty variable $name in $SECRETS" >&2; exit 1
  fi
done
# Explicitly require immutable GHCR image references, not local :dev defaults.
for image_var in DOCFLOW_BACKEND_IMAGE DOCFLOW_FRONTEND_IMAGE; do
  image_ref="$(sed -n "s/^${image_var}=//p" "$SECRETS" | tail -n 1)"
  if [[ ! "$image_ref" =~ ^ghcr\.io/[a-z0-9_.-]+/[a-z0-9_.-]+:[0-9a-f]{40}$ ]]; then
    echo "$image_var must be an immutable GHCR image tagged with the full commit SHA" >&2
    exit 1
  fi
done
expected_alias=docflow-prod-frontend
[[ "$ENVIRONMENT" == staging ]] && expected_alias=docflow-staging-frontend
if ! grep -Fxq "DOCFLOW_EDGE_ALIAS=$expected_alias" "$SECRETS"; then
  echo "DOCFLOW_EDGE_ALIAS must equal $expected_alias" >&2
  exit 1
fi
if [[ "$ENVIRONMENT" == production && "${CONFIRM_PRODUCTION_INITIAL_DEPLOY:-}" != YES ]]; then
  echo 'Production initial deployment requires CONFIRM_PRODUCTION_INITIAL_DEPLOY=YES.' >&2
  exit 1
fi
docker network inspect docflow-edge >/dev/null
if [[ "$ENVIRONMENT" == production ]] && docker volume inspect docflow-production_postgres_data >/dev/null 2>&1; then
  echo 'Production DB volume already exists. Initial-deploy script refuses to touch it.' >&2
  echo 'Use the Task C/E backup-aware upgrade procedure for existing production data.' >&2
  exit 1
fi
cd "$ROOT"
args=(--project-name "docflow-$ENVIRONMENT" --env-file "$SECRETS" -f compose.prod.yaml -f compose.cloud.yaml)
# Validate without printing interpolated configuration or secrets.
docker compose "${args[@]}" config --quiet
# Explicitly never launch the per-project caddy service, which uses the local-only profile.
docker compose "${args[@]}" pull db migrate db-setup backend worker frontend
docker compose "${args[@]}" up -d --no-build db migrate db-setup backend worker frontend
docker compose "${args[@]}" ps -a
echo "Initial $ENVIRONMENT stack started; run verify-cloud.sh and start the shared edge gateway."
