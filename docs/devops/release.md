# Release process (OPS-02-C / OPS-02-K)

How a version of DocFlow AI goes from `dev` to production. The step-by-step
server mechanics (protected config, SHA checkout, pre-deploy backup, rollback)
are in `docs/devops/cd-release-runbook.md` and `docs/devops/rollback.md`.

## 1. Versions

* Semantic versions: `v1.0.0-rc.N` release candidates, then `v1.0.0`.
* A version tag is created on `main` only, on a commit that has passed the gates below.
* Images are identified by commit SHA (`docs/devops/images.md`). The tag records
  which SHA is the release.

## 2. Release gates (go / no-go)

| Gate | Evidence | Owner |
|---|---|---|
| All automated suites green on the release commit: backend unit, database, QA integration/security/contract, AI, frontend unit, lint, type check | CI run link; local measured results in `docs/testing/test-report.md` | M6 |
| E2E suite 3 consecutive green runs, no retries | Playwright report | M6 |
| 0 open Critical/High defects | Issue board | M6 |
| Migrations reviewed for old/new image compatibility (expand/contract) | `database/README.md` section G (migration guide), review note | M1 |
| Encrypted backup taken, restore-tested, copied off-host | Backup log | M5 |
| Staging deployment of the same SHA healthy for ≥ 24 h; monitoring green | Dashboards, alert history | M5 |
| Security scans clean (Trivy, dependency audit, gitleaks, ZAP baseline) | CI artifacts | M5 / M6 |
| Release notes written | `CHANGELOG` section / GitHub release | All |

The go/no-go decision is recorded in `docs/testing/release-readiness.md`.

## 3. Steps

1. Freeze `dev` and open a release PR `dev → main`; CI must pass, and reviewers approve.
2. Merge, then tag `v1.0.0-rc.N` on `main`. CI publishes SHA-tagged images.
3. Deploy the SHA to staging: `deploy.sh staging <SHA>`. Run the smoke test
   (`devops/scripts/smoke-test.sh`) and the read-mostly E2E release subset.
4. Production (manual, reviewed environment): pre-deploy backup → `deploy.sh production <SHA>`
   → `verify-cloud.sh` → smoke test.
5. Watch the monitoring dashboards for 1 hour, then announce.
6. If anything fails, roll back the **application images** with `rollback.sh <env> <PREVIOUS_SHA>`.
   Database migrations are not rolled back automatically, which is why every
   migration must be compatible with the previous image.
7. After `rc.N` is accepted, tag the same commit `v1.0.0`. Nothing is rebuilt.

## 4. Release record (fill in per release)

| Field | Value |
|---|---|
| Version / commit SHA | |
| Backend / frontend image digests and sizes | |
| Migrations included | e.g. `141_monitoring_queue_stats.sql` (additive) |
| Test evidence | link to CI run and `docs/testing/test-report.md` |
| Backup id verified before deploy | |
| Deployed at (staging / production) | |
| Go/no-go signed by | |

## 5. Current state (2026-12-15)

No release candidate has been tagged and no server deployment has been made. The
local evidence for the gates is in `docs/testing/test-report.md`, and the gates that
need a host are listed in `docs/devops/remaining-gates.md`.
