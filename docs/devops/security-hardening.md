# Security hardening (OPS-02-F, F-26)

What is hardened, where it is configured and how it is verified. The threat model
and the OWASP ASVS checklist are in `docs/security/`.

| Status legend | |
|---|---|
| **In config** | Present in the committed configuration and checked locally |
| **On host** | Must be applied and checked on the VM (pending host access) |

## 1. Edge and transport

| Control | Where | Status |
|---|---|---|
| HTTPS only, automatic certificates (ACME) | `devops/caddy/Caddyfile.production` | In config; on host |
| HSTS `max-age=31536000` | Caddy `header` block, and backend middleware on HTTPS requests | In config |
| `X-Content-Type-Options: nosniff`, `Referrer-Policy`, `Permissions-Policy`, `-Server` | Caddy; the backend adds `X-Frame-Options: DENY` and `Cache-Control: private, no-store` to API responses | In config; API headers asserted by `tests/security/test_input_safety.py` |
| Content-Security-Policy for the SPA (`script-src 'self'`, `object-src 'none'`, `frame-ancestors 'self'`) | Caddy `@frontend` matcher | In config |
| Request body limit 12 MB at the edge; 10 MiB / 10 pages in the API | Caddy `request_body`, `MAX_UPLOAD_SIZE`, `MAX_PDF_PAGES` | In config; tested (`test_tc_sec_07/08`) |
| Only ports 80/443 public; all service ports bound to `127.0.0.1` | `compose.prod.yaml`, monitoring overlay | In config; firewall on host |

Note: Caddy sends `X-Frame-Options: SAMEORIGIN` for the SPA, while the API sends
`DENY`. Both prevent framing by other sites.

## 2. Containers

| Control | Where | Status |
|---|---|---|
| Non-root users: backend `appuser`, AI `aiuser`, frontend Nginx `101:101`, Caddy `1000:1000` | Dockerfiles, `compose.edge-hardening.yaml` | In config |
| Read-only root filesystems with size-limited `tmpfs` (`nosuid,nodev`) | `compose.hardening.yaml` (backend, worker), `compose.edge-hardening.yaml` (frontend, caddy) | In config |
| `cap_drop: ALL` (Caddy keeps only `NET_BIND_SERVICE`) | `compose.edge-hardening.yaml`, monitoring overlay | In config |
| `no-new-privileges` | Monitoring overlay; recommended for all services | Partly |
| Database on an internal network without egress; frontend cannot reach it | `compose.prod.yaml` `database_network: internal: true` | In config |
| Least-privilege database logins (`docflow_backend`, `docflow_worker_login`: `NOSUPERUSER NOBYPASSRLS`); row-level security on every tenant table | `devops/scripts/setup-production-roles.sql`, migration 110 | In config; RLS tested (`database/tests`) |
| Log rotation `json-file` 10 MB × 3 | `compose.prod.yaml` `x-logging` | In config |
| Pinned image versions; no `latest` | Compose files. Application images by commit SHA; `postgres:16` and `caddy:2` are major-version tags and should be pinned to a digest before `v1.0.0` | Partly |

Start the hardened stack with all overlays:

```bash
docker compose -f compose.prod.yaml -f compose.hardening.yaml -f compose.edge-hardening.yaml up -d
```

## 3. Application

Authentication, sessions, MFA, RBAC, tenant isolation, CSRF, upload validation,
formula-injection escaping and audit integrity are covered by 57 QA-02 security and
integration tests and 71 QA-01 tests. All 128 passed on 2026-12-15
(`docs/testing/test-report.md`). In production, debug is forced off
(`debug=settings.DEBUG and not settings.is_production`), cookies are `Secure`
(`COOKIE_SECURE=true`) and the LLM is disabled (`DOCFLOW_ENABLE_LLM=0`).

## 4. Secrets

* Secrets live only in the server `.env` (mode 0600, not a symlink) or a secret
  store; `docs/devops/secrets-inventory.md` lists each one with its purpose and owner.
* The monitoring overlay passes tokens as Docker secrets (files), never as
  configuration text.
* `publish-cloud-images.sh` refuses to build from a dirty tree, so no stray local
  file is baked into an image.

## 5. Host (to apply on the VM)

| Control | Command / setting |
|---|---|
| Firewall | `ufw default deny incoming; ufw allow 22,80,443/tcp; ufw enable` |
| SSH | Keys only (`PasswordAuthentication no`, `PermitRootLogin no`), fail2ban for `sshd` |
| Updates | `unattended-upgrades` for security updates |
| Docker | Deploy user in the `docker` group only (root-equivalent; restrict to this host) |
| Time | NTP enabled (TOTP and audit timestamps depend on it) |

## 6. Scanning

| Scan | Where | Status |
|---|---|---|
| Image vulnerabilities (Trivy) | CI after image build | Pending in CI |
| Python and npm dependencies (`pip-audit`, `npm audit`) | CI | Pending in CI. Not run on a developer machine, so the dependency inventory is not sent to an external service from there |
| Secret scanning (gitleaks) | CI on every push | Pending in CI |
| OWASP ZAP baseline and API scans | Against staging (QA-02-E) | Not run; needs staging |
| Local hardening checks | `devops/tests/test_local_security.py`, `devops/tests/test_infrastructure.py` | Available |
