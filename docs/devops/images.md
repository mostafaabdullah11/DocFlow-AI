# Container images (OPS-02-A)

## Images built from this repository

| Image | Dockerfile | Base | Runs as | Contents |
|---|---|---|---|---|
| `docflow-backend` | `backend/Dockerfile` | `python:3.12-slim` | `appuser` (non-root) | FastAPI API and worker (same image, different command), Tesseract OCR with `eng` and `ara` language packs, health check on `/ready` |
| `docflow-frontend` | `frontend/Dockerfile` | build `node:24-alpine` → runtime `nginx:stable-alpine` | Nginx `101:101` (edge-hardening overlay) | Static SPA; Nginx proxies `/api/` to the backend; health check |
| `docflow-ai-ocr:test` | `ai/Dockerfile` | `python:3.12-slim` | `aiuser` | Offline AI/OCR test run only (`--profile testing`, `network_mode: none`); not deployed |

## Third-party images

| Purpose | Image |
|---|---|
| Database | `postgres:16` (major tag only — pin a patch release or digest before `v1.0.0`) |
| Migrations | `ghcr.io/amacneil/dbmate:2.37.0` |
| Edge / TLS | `caddy:2` (major tag only — pin a patch release or digest before `v1.0.0`) |
| Monitoring | `prom/prometheus:v3.1.0`, `prom/alertmanager:v0.28.0`, `grafana/grafana-oss:11.4.0`, `prom/node-exporter:v1.8.2`, `gcr.io/cadvisor/cadvisor:v0.49.1`, `quay.io/prometheuscommunity/postgres-exporter:v0.16.0`, `quay.io/prometheus/blackbox-exporter:v0.25.0` |

## Tags and registry

* Registry: GitHub Container Registry, `ghcr.io/<owner>/docflow-backend` and `…/docflow-frontend`.
* **Tag = full 40-character commit SHA** (immutable). Release tags `v1.0.0-rc.N` and
  `v1.0.0` refer to the image of that commit. `latest` is never deployed.
* Build: `devops/scripts/publish-cloud-images.sh` (manual) or the CI publish job. Both
  build `linux/amd64` with buildx. The script refuses to run with uncommitted changes,
  so the tag always matches the source. The frontend is built with
  `VITE_API_BASE_URL=/api` and `VITE_DOCUMENTS_MODE=live`.
* Deploy pulls by SHA (`deploy.sh staging <SHA>`); rollback redeploys the previous
  SHA (`rollback.sh`, `docs/devops/rollback.md`).

## Image checks

| Check | How | Status |
|---|---|---|
| Builds reproducibly from a clean tree | publish script, CI | In place |
| Vulnerability scan (Trivy, fail on Critical/High with a fix) | CI after build | Pending in CI |
| Non-root user, health check | Dockerfiles | In place |
| Size budget | Record `docker image ls` sizes per release in `docs/devops/release.md` | To record at RC |

Docker was not available on the machine used for the QA-02 completion work, so
image builds and scans are not re-measured here.
