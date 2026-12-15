#!/usr/bin/env bash
# Application-image rollback only; never restore a database in-place automatically.
set -euo pipefail
[[ $# == 2 ]] || { echo 'Usage: rollback.sh staging|production FULL_40_CHARACTER_SHA' >&2; exit 2; }
environment="$1"; sha="$2"
[[ "$environment" == staging || "$environment" == production ]] || exit 2
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || exit 2
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
secrets="/opt/docflow/$environment/.env"
config="/opt/docflow/$environment/deploy.conf"
for f in "$secrets" "$config"; do
  [[ -f "$f" && ! -L "$f" && -r "$f" && "$(stat -c %a "$f")" == 600 ]] || exit 2
done
# shellcheck disable=SC1090
source "$config"
: "${DOCFLOW_GHCR_OWNER:?Missing owner}"
[[ "$DOCFLOW_GHCR_OWNER" =~ ^[a-z0-9_.-]+$ ]] || exit 2
[[ "$root" == "/opt/docflow/$environment" ]] || exit 2
export DOCFLOW_BACKEND_IMAGE="ghcr.io/$DOCFLOW_GHCR_OWNER/docflow-backend:$sha"
export DOCFLOW_FRONTEND_IMAGE="ghcr.io/$DOCFLOW_GHCR_OWNER/docflow-frontend:$sha"
cd "$root"
args=(--project-name "docflow-$environment" --env-file "$secrets" -f compose.prod.yaml -f compose.cloud.yaml)
docker compose "${args[@]}" config --quiet
docker compose "${args[@]}" pull backend worker frontend
docker compose "${args[@]}" up -d --no-deps --no-build --wait backend worker frontend
host="$(sed -n 's/^DOCFLOW_DOMAIN=//p' "$secrets" | tail -n 1)"
[[ "$host" =~ ^[a-zA-Z0-9.-]+$ ]] || exit 2
bash "$root/devops/scripts/verify-cloud.sh" "https://$host"
echo "PASS: $environment application image rollback to $sha (DB schema unchanged)"
