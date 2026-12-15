#!/usr/bin/env bash
# Usage: bash devops/scripts/verify-cloud.sh https://staging.docflow.example.org
set -euo pipefail
URL="${1:?Pass HTTPS base URL}"
case "$URL" in https://*) ;; *) echo 'Expected https:// URL' >&2; exit 2;; esac
URL="${URL%/}"
command -v curl >/dev/null
ready="$(mktemp)"
headers="$(mktemp)"
trap 'rm -f "$ready" "$headers"' EXIT
curl --fail --silent --show-error --max-time 30 --output "$ready" "$URL/api/ready"
grep -q '"status":"ready"' "$ready" || { echo 'Backend not ready' >&2; exit 1; }
grep -q '"database":"connected"' "$ready" || { echo 'Database not connected' >&2; exit 1; }
curl --fail --silent --show-error --max-time 30 --output /dev/null "$URL/"
curl --fail --silent --show-error --max-time 30 -D "$headers" -o /dev/null "$URL/api/ready"
grep -qi '^strict-transport-security:' "$headers" || { echo 'Missing HSTS' >&2; exit 1; }
grep -qi '^x-content-type-options:' "$headers" || { echo 'Missing X-Content-Type-Options' >&2; exit 1; }
# No -k: public TLS chain and DNS are actually verified.
echo "PASS: $URL frontend, /api/ready, database, HTTPS trust and security headers"
