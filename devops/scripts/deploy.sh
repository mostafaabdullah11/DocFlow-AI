#!/usr/bin/env bash
# OPS-02-C: existing-stack upgrade only. Use deploy-cloud.sh for initial deployment.
# Requires a separately configured and tested host backup runner.
set -euo pipefail
umask 077
usage() { echo 'Usage: deploy.sh staging|production FULL_40_CHARACTER_COMMIT_SHA' >&2; exit 2; }
[[ $# == 2 ]] || usage
environment="$1"; sha="$2"
[[ "$environment" == staging || "$environment" == production ]] || usage
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] || usage
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
secret_dir="/opt/docflow/$environment"
secrets="$secret_dir/.env"
config="$secret_dir/deploy.conf"
state_dir="$secret_dir/release-state"
for f in "$secrets" "$config"; do
  [[ -f "$f" && ! -L "$f" && -r "$f" ]] || { echo "Missing/invalid protected host config: $f" >&2; exit 1; }
  [[ "$(stat -c %a "$f")" == 600 ]] || { echo "Required mode 600: $f" >&2; exit 1; }
done
# deploy.conf is owned by the trusted deploy operator. It is NOT checked in.
# Required: DOCFLOW_GHCR_OWNER, DOCFLOW_BACKUP_RUNNER (absolute executable path).
# Optional: DOCFLOW_DEPLOY_CI=YES, to allow preauthorized non-interactive deployment.
# shellcheck disable=SC1090
source "$config"
: "${DOCFLOW_GHCR_OWNER:?Set DOCFLOW_GHCR_OWNER in deploy.conf}"
: "${DOCFLOW_BACKUP_RUNNER:?Set DOCFLOW_BACKUP_RUNNER in deploy.conf}"
[[ "$DOCFLOW_GHCR_OWNER" =~ ^[a-z0-9_.-]+$ ]] || { echo 'Invalid GHCR owner' >&2; exit 2; }
[[ "$DOCFLOW_BACKUP_RUNNER" == /* && -x "$DOCFLOW_BACKUP_RUNNER" && ! -L "$DOCFLOW_BACKUP_RUNNER" ]] || { echo 'Backup runner must be absolute, executable, and not a symlink' >&2; exit 2; }
[[ "$environment" != production || "${DOCFLOW_PRODUCTION_APPROVED:-}" == YES ]] || { echo 'Production approval missing' >&2; exit 2; }
[[ "$root" == "$secret_dir" ]] || { echo "Run from the persistent checkout at $secret_dir" >&2; exit 2; }
[[ "$(git -C "$root" rev-parse HEAD)" == "$sha" ]] || { echo 'Checkout does not match requested SHA' >&2; exit 2; }
[[ -z "$(git -C "$root" status --porcelain)" ]] || { echo 'Refusing dirty working tree' >&2; exit 2; }
[[ -f "$state_dir/last-success.sha" ]] || { echo 'No previous release: use initial deploy procedure, not upgrade' >&2; exit 2; }
previous="$(cat "$state_dir/last-success.sha")"
[[ "$previous" =~ ^[0-9a-f]{40}$ ]] || { echo 'Invalid previous release state' >&2; exit 2; }
[[ "$previous" != "$sha" ]] || { echo 'Release SHA already deployed' >&2; exit 2; }
[[ -d "$state_dir" && ! -L "$state_dir" ]] || { echo 'Invalid release state directory' >&2; exit 2; }
exec 9>"$state_dir/.deploy.lock"
flock -n 9 || { echo 'Deployment already running' >&2; exit 3; }
# This must produce a VERIFIED encrypted, recoverable off-host copy before migrations.
# Fail closed: do not perform upgrades if it does not succeed.
echo 'Running required pre-deployment backup/verification gate.'
"$DOCFLOW_BACKUP_RUNNER" "$environment" || { echo 'Predeployment backup gate failed' >&2; exit 1; }
export DOCFLOW_BACKEND_IMAGE="ghcr.io/$DOCFLOW_GHCR_OWNER/docflow-backend:$sha"
export DOCFLOW_FRONTEND_IMAGE="ghcr.io/$DOCFLOW_GHCR_OWNER/docflow-frontend:$sha"
args=(--project-name "docflow-$environment" --env-file "$secrets" -f "$root/compose.prod.yaml" -f "$root/compose.cloud.yaml")
cd "$root"
docker network inspect docflow-edge >/dev/null
# Validate before touching the running stack; migrate may be forward-only.
docker compose "${args[@]}" config --quiet
docker compose "${args[@]}" pull backend worker frontend
# Database schema migrations are not undone by an image rollback.
# The release MUST satisfy expand/contract backwards compatibility review.
docker compose "${args[@]}" run --rm migrate
docker compose "${args[@]}" run --rm db-setup
rollback_on_error() {
  echo 'Post-migration deployment or smoke check failed. Restoring previous application images.' >&2
  if ! bash "$root/devops/scripts/rollback.sh" "$environment" "$previous"; then
    echo 'AUTOMATIC APPLICATION ROLLBACK FAILED; operator intervention required.' >&2
  fi
  echo 'DB migrations were NOT rolled back; verify compatibility and check logs.' >&2
}
trap rollback_on_error ERR
# Upgrade app containers; preserve DB and its volumes.
docker compose "${args[@]}" up -d --no-deps --no-build --wait backend worker frontend
host="$(sed -n 's/^DOCFLOW_DOMAIN=//p' "$secrets" | tail -n 1)"
[[ "$host" =~ ^[a-zA-Z0-9.-]+$ ]] || { echo 'Invalid DOCFLOW_DOMAIN' >&2; false; }
bash "$root/devops/scripts/verify-cloud.sh" "https://$host"
trap - ERR
printf '%s\n' "$sha" > "$state_dir/last-success.sha.tmp"
mv -f "$state_dir/last-success.sha.tmp" "$state_dir/last-success.sha"
echo "PASS: $environment app upgrade and public HTTPS checks for $sha"
