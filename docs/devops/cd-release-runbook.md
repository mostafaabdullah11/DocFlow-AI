# OPS-02-C — Cloud release and rollback gates

This is a **deployment implementation**; a green local YAML/Bash validation does not mean a server was deployed. Existing `deploy-cloud.sh` is an **initial install** script and remains unchanged. This kit targets **upgrades of an already initialized staging stack** with protected backup credentials and verified off-host recovery.

## GitHub Actions flow

- Push to `dev`: publish SHA-tagged backend/frontend to GHCR. If repository variable `DOCFLOW_CLOUD_DEPLOY_ENABLED=true`, attempt staging deployment using restricted SSH.
- Push `v*` tag whose commit is reachable from `main`: publish images. The `production` environment job **does not execute production deployment**; requires separate reviewed manual release pending tested recovery and host provisioning. Configure required reviewers on the GitHub `production` Environment.
- `workflow_dispatch` builds/publishes the selected revision but does **not** deploy without a `dev` push. Do not use a feature-branch dispatch to publish unreviewed production artifacts.
- Build uses `GITHUB_TOKEN` `packages:write`. GHCR package visibility/access must be configured appropriately. Existing CI checks and branch protection must gate merge to `dev` or `main`.

## Server prerequisites (staging)

- `/opt/docflow/staging` is a persistent, clean **Git checkout**, not a transient Actions runner workspace. `deploy.sh` verifies that HEAD exactly matches the 40-character requested SHA.
- `/opt/docflow/staging/.env` and `/opt/docflow/staging/deploy.conf` are mode `0600`, not symlinks; deploy user must read them. `deploy.conf` example (placeholder only):

  ```bash
  DOCFLOW_GHCR_OWNER=replace-with-owner
  DOCFLOW_BACKUP_RUNNER=/usr/local/sbin/docflow-predeploy-backup
  ```

- `/opt/docflow/staging/release-state/last-success.sha` contains the **previous successfully deployed full commit SHA**. Set this **only after** independently verifying the first deployment. Release-state directory must be owned by the deploy user and mode 0700. Neither the previous image nor the release state may be fabricated.
- The host backup runner MUST fail unless an encrypted backup has been checked, restored in a disposable target, and copied off-host; do not configure a dummy success command. The wrapper in Task E by itself **does not** meet the off-site requirement.
- Configure GitHub `staging` Environment secrets: `DOCFLOW_DEPLOY_HOST`, `DOCFLOW_DEPLOY_USER`, `DOCFLOW_DEPLOY_SSH_KEY`, `DOCFLOW_DEPLOY_KNOWN_HOSTS` with independently verified server host key. SSH user must be restricted to the staging host and have only necessary Docker/repository privileges (Docker socket access is root-equivalent).
- Cloud edge (`docflow-edge`), staging DB/volumes, DNS, valid HTTPS, and GHCR image pull must already work. Never use `docker compose down -v`.
- Use a separate database release compatibility review for every schema migration; **image rollback does NOT reverse migrations**. The schema must be compatible with old and new application images or approval is blocked.

## Upgrade and failure path

`deploy.sh staging SHA` validates protected config, branch checkout, immutable SHA, release-state, and a successful predeployment backup; then pulls new app images, runs migrations and DB role setup, recreates app containers, and checks public HTTPS readiness and headers. On a post-migration failure it attempts `rollback.sh staging PREVIOUS_SHA` for **application images only**, leaves DB and volumes untouched, and fails the job. If rollback smoke fails, human recovery is required. Record a staging drill (RC2 -> RC1), with logs, timestamps, previous/replacement tags, and data/schema compatibility evidence before production.

**Limitations:** Not yet provisioned on a live host; no claimed real staging deployment, CI pass, production release, successful rollback drill, or backup-before-migrate acceptance. Real account login, OCR job, queue processing, and metrics access checks must be added to smoke tests when the team's authorized test account exists. Current `verify-cloud.sh` checks HTTPS frontend, readiness, database connectivity, HSTS and content-type protections.
