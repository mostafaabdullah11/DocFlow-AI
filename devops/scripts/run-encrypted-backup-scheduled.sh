#!/usr/bin/env bash
# Invoke from a host scheduler AFTER configuring secure external secrets and storage.
# Never hardcodes credentials, private keys or production DB URLs.
set -euo pipefail
umask 077

root="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
: "${BACKUP_DATABASE_URL:?Set a least-privilege database connection via a secret store}"
: "${AGE_RECIPIENT:?Set the recipient public key via secure configuration}"
: "${BACKUP_OUTPUT_DIR:?Set an absolute encrypted backup output directory outside the repository}"
[[ "$BACKUP_OUTPUT_DIR" == /* ]] || { echo 'BACKUP_OUTPUT_DIR must be absolute' >&2; exit 2; }
[[ -d "$BACKUP_OUTPUT_DIR" ]] || { echo 'BACKUP_OUTPUT_DIR must exist in advance' >&2; exit 2; }
[[ ! -L "$BACKUP_OUTPUT_DIR" ]] || { echo 'BACKUP_OUTPUT_DIR cannot be a symlink' >&2; exit 2; }
root_abs="$(cd "$root" && pwd -P)"
out_abs="$(cd "$BACKUP_OUTPUT_DIR" && pwd -P)"
case "$out_abs/" in "$root_abs/"*) echo 'Refusing to store backup in Git repository' >&2; exit 2;; esac
: "${BACKUP_RETENTION_DAYS:=14}"
[[ "$BACKUP_RETENTION_DAYS" =~ ^[1-9][0-9]*$ ]] || { echo 'BACKUP_RETENTION_DAYS must be a positive integer' >&2; exit 2; }
for cmd in flock find sha256sum; do command -v "$cmd" >/dev/null || { echo "Missing $cmd" >&2; exit 2; }; done
lock="$out_abs/.backup.lock"
exec 9>"$lock"
flock -n 9 || { echo 'Backup already in progress' >&2; exit 3; }

# Existing encryptor checks pg_dump format, encrypts, writes a checksum, and fails closed.
export BACKUP_OUTPUT_DIR="$out_abs"
bash "$root/devops/scripts/backup-encrypted.sh"
# Only rotate when the new encrypted backup and its checksum have been verified.
shopt -s nullglob
archives=("$out_abs"/docflow-*.dump.age)
((${#archives[@]} > 0)) || { echo 'No encrypted archive found' >&2; exit 1; }
newest="$(printf '%s\n' "${archives[@]}" | sort | tail -n 1)"
[[ -s "$newest" && -s "$newest.sha256" ]] || { echo 'Missing encrypted file/checksum' >&2; exit 1; }
( cd "$out_abs" && sha256sum --check --status "$(basename "$newest").sha256" ) || { echo 'Checksum verification failed' >&2; exit 1; }
# Keep at least the newest complete backup and prune only known filename patterns.
while IFS= read -r -d '' file; do
  [[ "$file" == "$newest" ]] && continue
  [[ -f "$file.sha256" ]] || continue
  rm -f -- "$file" "$file.sha256"
done < <(find "$out_abs" -maxdepth 1 -type f -name 'docflow-*.dump.age' -mtime +"$BACKUP_RETENTION_DAYS" -print0)
# OPS-02-D: report success to the node-exporter textfile collector (optional).
# Written only after the checksum was verified; atomic rename so a scrape never
# sees a partial file. Alert "BackupTooOld" fires when this is older than 26 h.
if [[ -n "${BACKUP_METRICS_DIR:-}" ]]; then
  [[ -d "$BACKUP_METRICS_DIR" ]] || { echo 'BACKUP_METRICS_DIR must exist' >&2; exit 2; }
  metric_tmp="$(mktemp "$BACKUP_METRICS_DIR/.docflow_backup.XXXXXX")"
  {
    echo '# HELP docflow_backup_last_success_timestamp_seconds Unix time of the last verified encrypted backup.'
    echo '# TYPE docflow_backup_last_success_timestamp_seconds gauge'
    echo "docflow_backup_last_success_timestamp_seconds $(date +%s)"
  } > "$metric_tmp"
  chmod 0644 "$metric_tmp"
  mv -f "$metric_tmp" "$BACKUP_METRICS_DIR/docflow_backup.prom"
fi
echo 'Encrypted backup verified; local retention completed.'
echo 'OFF-SITE COPY AND ISOLATED RESTORE ARE STILL REQUIRED.'
