# DocFlow AI — Deployment Rollback and Release Recovery

## 1. Releases and tags

Releases are identified by annotated Git tags on `main` that point to an
integrated, tested commit:

| Tag | Meaning |
|---|---|
| `v0.1` | Database foundation |
| `v0.2` | Core application |
| `v0.3` | Complete MVP features |
| `v1.0` | Final release |

**Status (2026-12-04): no tags exist in the repository.** Tags must be created
by the release owner only after the corresponding CI run is green and the
release is integrated, for example:

```bash
git tag -a v0.3 -m "DocFlow AI v0.3 — complete MVP features" <commit>
git push origin v0.3
```

(Creating tags was out of scope for the review because Git write operations
were not permitted.)

## 2. Preserving previous versions

* Build images with the release tag in addition to `dev`, e.g.
  `docflow-backend:v0.3`, `docflow-frontend:v0.3`, and keep the previous
  release's images in the registry/host.
* Record the deployed tag in the deployment log (or as `APP_VERSION`, which is
  returned by `GET /`).
* Take a database backup immediately before every deployment
  ([backup-recovery.md](backup-recovery.md)).

## 3. Identify the current release

```bash
curl -s http://<host>/api/        # "version" field = APP_VERSION
docker image ls docflow-backend   # tags present on the host
git describe --tags               # on the deployed checkout
```

## 4. Roll back the application

1. Confirm the failure (smoke test output, `make logs-backend`).
2. Check out or select the previous release: `git checkout v0.2` (or set the
   image tags to the previous release).
3. Redeploy: `docker compose up -d --build backend frontend` (or
   `docker compose up -d` with the previous image tags).
4. Verify: `docker compose ps` shows healthy services, `curl /ready` returns
   `"status":"ready"`, and `bash devops/scripts/smoke-test.sh` exits 0.
5. Record the rollback (time, from/to tag, reason) and open an Issue.

## 5. Database migration risks

* Rolling back application code does **not** roll back the schema.
* Migrations should be backward compatible for one release (add columns/tables
  first, remove them only in a later release), so the previous backend can run
  on the newer schema.
* `make db-rollback` is deliberately disabled for the application database.
  Schema rollback (`dbmate rollback`) is only allowed on disposable `_test`
  databases (`make db-test-rollback`).
* If a migration damaged data, recover with the pre-deployment backup into a
  new database ([backup-recovery.md §3](backup-recovery.md)) rather than with
  down-migrations, which can drop data.

## 6. Verification evidence

| Check | Status |
|---|---|
| Rollback of a deployed release | **NOT RUN — BLOCKED** (no deployment environment, no release tags) |
| Migration down/up on a disposable database | PASS — 17 migrations rolled back and re-applied, 43 database tests passed before and after (2026-12-04) |
| Health verification tooling | PASS — `smoke-test.sh` passes on a healthy stack and fails (exit 1) when the backend is unreachable |
