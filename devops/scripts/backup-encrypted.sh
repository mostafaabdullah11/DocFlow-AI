#!/usr/bin/env bash
# Encrypted logical backup; does not change existing backup.sh or DB schema.
# Set AGE_RECIPIENT to an age public key, BACKUP_DATABASE_URL to an appropriate
# read-only backup credential URL, optionally BACKUP_OUTPUT_DIR. Never commit keys.
set -euo pipefail
umask 077
for cmd in pg_dump pg_restore age sha256sum mktemp; do
  command -v "$cmd" >/dev/null || { echo "Missing dependency: $cmd" >&2; exit 2; }
done
: "${BACKUP_DATABASE_URL:?Required: BACKUP_DATABASE_URL}"
: "${AGE_RECIPIENT:?Required: AGE_RECIPIENT public key}"
case "$AGE_RECIPIENT" in age1*) ;; *) echo 'Expected an age public recipient (age1...)' >&2; exit 2;; esac
out_dir="${BACKUP_OUTPUT_DIR:-./backups/encrypted}"
mkdir -p "$out_dir"
chmod 700 "$out_dir"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
stamp="$(date -u +%Y%m%dT%H%M%SZ)"
archive="$work/database.dump"
output="$out_dir/docflow-${stamp}.dump.age"
pg_dump --format=custom --no-owner --no-privileges --file="$archive" --dbname="$BACKUP_DATABASE_URL"
pg_restore --list "$archive" >/dev/null
age --encrypt --recipient "$AGE_RECIPIENT" --output "$work/backup.age" "$archive"
[[ -s "$work/backup.age" ]] || { echo 'Encryption produced empty output' >&2; exit 1; }
sha256sum "$work/backup.age" | sed "s|$work/backup.age|$(basename "$output")|" > "$work/checksum"
mv "$work/backup.age" "$output"
mv "$work/checksum" "$output.sha256"
echo "Encrypted backup created: $output"
echo 'IMPORTANT: Off-site transfer, retention, and isolated restore verification are not automatic.'
