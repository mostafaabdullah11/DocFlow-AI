#!/usr/bin/env bash
# Usage: GITHUB_OWNER=your-account bash devops/scripts/publish-cloud-images.sh
# Requires Docker buildx and an authenticated GHCR login with package write permission.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
OWNER="${GITHUB_OWNER:?Set your GitHub owner/org}"
TAG="$(git rev-parse --verify HEAD)"
[[ -z "$(git status --porcelain)" ]] || { echo 'Commit changes before publishing images' >&2; exit 1; }
case "$OWNER" in *[!a-zA-Z0-9_.-]*|'') echo 'Invalid GHCR owner' >&2; exit 2;; esac
BACKEND="ghcr.io/${OWNER,,}/docflow-backend:$TAG"
FRONTEND="ghcr.io/${OWNER,,}/docflow-frontend:$TAG"
docker buildx build --platform linux/amd64 --file backend/Dockerfile --tag "$BACKEND" --push .
docker buildx build --platform linux/amd64 --file frontend/Dockerfile \
  --build-arg VITE_API_BASE_URL=/api --build-arg VITE_DOCUMENTS_MODE=live \
  --tag "$FRONTEND" --push .
printf 'Published image references (not secrets):\n%s\n%s\n' "$BACKEND" "$FRONTEND"
