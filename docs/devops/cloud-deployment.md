# OPS-02-B: One VM, staging and production, public HTTPS

This package **does not edit `compose.prod.yaml`**. `compose.cloud.yaml` attaches
frontends to an external shared `docflow-edge` network and puts each stack's
private Caddy behind an inactive profile. Shared gateway is in `devops/edge/`.

## Prerequisites

- Ubuntu 24.04 LTS Linux host, Docker Engine + Compose v2, buildx on developer
  workstation, Git, `curl`; at least 40 GB disk. Host must have adequate CPU/RAM.
- A registered DNS domain with two real records pointing at the VM; firewall
  inbound 80 TCP, 443 TCP/UDP and restricted 22 TCP. Caddy can then obtain ACME
  certificates. Never use `docflow.example.com` as a live domain.
- SSH key authentication and trusted deploy user; Docker group is root-equivalent.
- GHCR images built from one committed SHA by `publish-cloud-images.sh` on a
  trusted build workstation, with registry packages made accessible to VM (public
  packages or a short-scoped read-only registry credential).
- For local testing keep using the verified `compose.prod.yaml` + `compose.local.yaml`.

## One-time setup and secrets

1. Provision the Ubuntu server and DNS. Record actual provider/cost in
   `docs/devops/hosting-decision.md`.
2. On server, install Docker + Compose using provider-supported packages. Add
   unattended upgrades, correct SSH/firewall restrictions (Task F expands).
3. Create directories `/opt/docflow/edge`, `/opt/docflow/staging`,
   `/opt/docflow/production`. Check out the SAME tested revision into each
   application's directory. Put package `devops/edge/compose.yaml`, `Caddyfile`
   and `.env` in `/opt/docflow/edge/`.
4. Keep **separate** `/opt/docflow/staging/.env` and
   `/opt/docflow/production/.env` from `devops/cloud.env.example`; replace every
   placeholder, generate **distinct** secrets for each environment, and use
   `chmod 600` for all `.env` files. Note `MFA_ENCRYPTION_KEY` must be a valid
   Fernet key (Python `cryptography.fernet.Fernet.generate_key()`). The DB
   provisioning script requires the role names used in the production Compose.
5. For staging, use `DOCFLOW_DOMAIN=staging.docflow.<your-domain>` and
   `DOCFLOW_EDGE_ALIAS=docflow-staging-frontend`; production uses the matching
   production domain and `docflow-prod-frontend` alias. Image refs must be
   actual GHCR SHA tags; never default to `:dev` on the host.
6. At project root of the checked-out revision, run
   `bash devops/scripts/prepare-cloud-edge.sh` (once on the VM).
7. Staging first: `bash devops/scripts/deploy-cloud.sh staging` from
   `/opt/docflow/staging`, then run production from
   `/opt/docflow/production` with
   `CONFIRM_PRODUCTION_INITIAL_DEPLOY=YES bash devops/scripts/deploy-cloud.sh production`.
   Both are initial installs; later migrations require tested pre-deploy backups
   and rollback through Task C/E. Do not use these to overwrite an existing DB.
8. Start shared gateway **only after** both frontends are running and DNS is
   ready: `cd /opt/docflow/edge && docker compose --env-file .env up -d`.
   Use a valid ACME email and the two real hostnames.
9. Run `bash devops/scripts/verify-cloud.sh https://<staging-hostname>` and
   similarly for production. **No insecure `curl -k`**.
10. Record real public URLs and evidence in `docs/deployment.md`; don't claim
    deployment complete until verified from an external network.

## Verification and isolation

- `docker compose --project-name docflow-staging --env-file /opt/docflow/staging/.env -f compose.prod.yaml -f compose.cloud.yaml ps -a`
- Repeat with project `docflow-production` and its own env path.
- Ensure `db` has **no published port** in both projects; only `docflow-edge`
  gateway publishes 80/443. Avoid `docker compose down -v`.
- Check `docker exec` user IDs on all application services; Caddy UID 1000 and
  frontend UID 101 use the Task A verified permissions.
- `docker network inspect docflow-edge` should show exactly the gateway and
  frontends of the running environments, not their databases.
- Compare volume sets: project-prefixed Postgres volumes must be distinct.
- Run readiness and security headers verification with verify-cloud.sh.

## Operational scope and limitations

- This is **manual initial deployment** (Task B). GitHub Actions staging trigger,
  release approvals, build/push from CI, automatic backups before migrations,
  automated rollback and release drills are **Task C and E**.
- A single shared network and gateway is a controlled trust boundary, not strong
  isolation against a compromised frontend. Do not connect databases to edge.
- The existing `devops/scripts/smoke-test.sh` performs state-changing operations;
  do not run its auto-registration mode on the production database. Task C will
  add dedicated smoke accounts and full post-deploy tests.
- Take encrypted, off-host backups (Task E) before any real production data is
  introduced. Do not treat a sole VM/disk as recoverable storage.
- Never upload populated .env files to a ZIP or repository. Rotate credentials
  if a secret archive has been disclosed.
