# DocFlow AI — CI/CD Workflow

Workflows live in [`.github/workflows/`](../../.github/workflows/). Diagram:
[ci-cd-pipeline.png](../diagrams/ci-cd-pipeline.png).

## Triggers

All five workflows run on:

* `push` to `development`, `dev` and `feature/devops-final-integration`;
* `pull_request` into `development`, `dev` and `main`;
* manual `workflow_dispatch` (all except `infrastructure-ci.yml`).

There are no path filters, so every workflow runs for every change.
The `dev` branch was added to the triggers on 2026-12-04 because it is the
team's working integration branch.

## Pipelines

| Workflow | Jobs and steps | Secrets |
|---|---|---|
| `db-ci.yml` — Database CI | Validate Compose → start PostgreSQL 16 → create isolated `_test` database → `make db-up` → verify all migrations → `pytest database/tests` → load and validate `database/seeds/scenarios.sql` → full rebuild (migrate → rollback all → migrate) with pinned dbmate | none (CI-only placeholder credentials) |
| `backend-ci.yml` — Backend CI | **Job 1** `backend-tests`: Python 3.12, install, `ruff check .`, `pytest tests` (in-memory). **Job 2** `backend-postgres-and-qa`: PostgreSQL 16 service, Tesseract OCR, backend + AI requirements, pinned dbmate `up`, backend PostgreSQL tests, QA `tests/integration` + `tests/security` (fails if any test is skipped), JUnit artifact `qa-integration-results` | none |
| `frontend-ci.yml` — Frontend CI | Node, `npm ci`, `npm run lint`, `npm run build` (type check + bundle), `npm test` | none |
| `ai-docker-ci.yml` — AI Docker CI | Build `ai/Dockerfile`, verify Tesseract, run AI tests offline (`--network none`, LLM disabled) | none |
| `infrastructure-ci.yml` — Infrastructure CI | `docker compose config`, start PostgreSQL 16, connection test, stop | none |

No workflow calls Gemini or any paid service; LLM use is disabled
(`DOCFLOW_ENABLE_LLM=0`) and live-Gemini tests are skipped unless
`DOCFLOW_LIVE_TESTS=1`.

## Required status checks

Branch protection with required checks must be configured by a repository
administrator in GitHub (*Settings → Branches*). Recommended required checks
for `main` and `development`/`dev`:

* `PostgreSQL Migrations` (db-ci)
* `Backend Lint and Unit Tests`, `Backend PostgreSQL and QA Integration Tests` (backend-ci)
* `Frontend Build and Tests` (frontend-ci)
* `Build and Test AI Docker Image` (ai-docker-ci)
* `Infrastructure Check` (infrastructure-ci)

**Status: NOT VERIFIED.** Repository settings could not be inspected or
changed during the 2026-12-04 review (no administrative access was used).

## Deployment and smoke testing

* Continuous deployment (`deploy.yml`) is **not implemented — BLOCKED**: no
  hosting provider, production URL or deployment secrets have been chosen.
  See [`docs/deployment.md`](../deployment.md).
* The post-deployment smoke test is ready:
  [`devops/scripts/smoke-test.sh`](../../devops/scripts/smoke-test.sh). A future
  deploy workflow should run it against the deployed URLs and fail the
  deployment on a non-zero exit code.

## Local equivalents

| CI step | Local command |
|---|---|
| Database tests | `DOCFLOW_TEST_DATABASE_URL=postgres://…/docflow_ai_test python -m pytest database/tests` |
| Backend lint/tests | `cd backend && ruff check . && python -m pytest -q` |
| QA integration/security | `DOCFLOW_TEST_DATABASE_URL=… python -m pytest tests/integration tests/security` |
| Frontend | `cd frontend && npm run lint && npm run build && npm test` |
| AI | `python -m pytest -q ai/tests` or `make ai-test` |
