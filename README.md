This ZIP contains the project folder structure and coordination guides only. The app, database migrations, test suites, Dockerfiles, and CI jobs have not been implemented.# DocFlow AI

**Project structure scaffold (not an implemented application).**

AI-powered invoice and purchase-order processing MVP, developed by six specialists.

## Ownership

| Member | Responsibility | Primary folders |
|---|---|---|
| M1 | PostgreSQL database, migrations, constraints, seed data and database tests | `database/`, `docs/database/` |
| M2 | OCR, information extraction, structured JSON, AI tests and evaluation | `ai/`, `ai-eval/`, `docs/ai/` |
| M3 | FastAPI, business logic, authentication, APIs and backend tests | `backend/`, `docs/backend/`, `docs/api.md` (when implemented) |
| M4 | React + TypeScript frontend, mock data, UI and component tests | `frontend/`, `docs/frontend/` |
| M5 | Docker, GitHub, CI/CD, cloud deployment, backups and infrastructure tests | `.github/`, `devops/`, root `compose.yaml` (when implemented), `docs/devops/` |
| M6 | Independent functional/API/integration/E2E/security testing and reporting | `tests/`, `test-data/`, `docs/testing/` |

## Important

- This project repository currently contains **the initial folder structure and team coordination guides**. Application code, database migrations, automated test suites, Dockerfiles, and CI workflows will be added by the responsible team members as development progresses.
- Empty folders have `.gitkeep` files so Git can track them. Members can remove those placeholders as they add real files.
- Never commit `.env`, real credentials, API keys, sensitive documents, or private production data.
- M1 and M2 work independently **in parallel** during the first week. M3 and M4 start with contracts, skeletons, and mocks instead of waiting.
- Each feature is delivered with its own code, tests, instructions, and a reviewed pull request.

## Workflow

- `main`: release branch.
- `development`: integration branch.
- Each member creates a feature branch from `development`, pushes it, and opens a PR **into development**.
- Releases: approved PR from `development` to `main`, followed by a version tag.
- See `docs/coordination/` for required contracts and handoffs.

## Implementation order (dependency-based)

1. Agree on database schema, AI extraction JSON contract, and REST API contract.
2. M1 implements database; M2 implements AI/OCR in parallel; M5 prepares environments; M3/M4 start skeletons and mocks; M6 prepares independent test cases.
3. M3 integrates completed DB and AI pieces; M4 integrates API packages as available.
4. QA verifies delivered features incrementally and executes the full end-to-end suite before release.

git add .
git commit -m "docs: update project README description"
git push origin development