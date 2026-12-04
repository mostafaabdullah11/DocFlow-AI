# DocFlow AI — Frontend

React 19 + TypeScript + Vite user interface for DocFlow AI.

* Architecture: [`docs/frontend/architecture.md`](../docs/frontend/architecture.md)
* Pages: [`docs/frontend/pages.md`](../docs/frontend/pages.md)
* User Manual: [`docs/user-manual.md`](../docs/user-manual.md)

## Requirements

* Node.js `^22.12.0` or `>=24` (see `engines` in `package.json`; verified with Node 24.19)
* npm (bundled with Node.js)
* For `live` mode: the backend running with `AUTH_STORAGE=postgres`
  (see [`backend/README.md`](../backend/README.md))

## Install

```bash
cd frontend
npm ci
```

## Environment variables

Copy `.env.example` to `.env.local` (never commit it):

| Variable | Example | Meaning |
|---|---|---|
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Backend base URL. The Docker image uses `/api` (proxied by Nginx). |
| `VITE_DOCUMENTS_MODE` | `live` | `live` = PostgreSQL backend, `local` = in-memory backend, `demo` = mock data without a backend. Production builds always use `live`. |

`VITE_` variables are embedded in the public bundle — never put secrets in them.

## Run

```bash
npm run dev            # http://127.0.0.1:5173
```

The backend must allow the frontend origin in `ALLOWED_ORIGINS`.

## Build

```bash
npm run build          # type check + production bundle in dist/
npm run preview        # serve dist/ locally
```

Docker: `docker compose up -d --build frontend` builds `frontend/Dockerfile`
and serves the app with Nginx on `http://127.0.0.1:8080`.

## Quality checks

```bash
npm run lint           # ESLint (0 errors, 3 react-hooks warnings on 2026-12-04)
npm test               # Vitest + Testing Library (73 tests passed on 2026-12-04)
npm run typecheck      # TypeScript only
```

Component/page tests live next to the code (`src/**/*.test.tsx`) and use the
setup in `src/tests/setup.ts`. Browser end-to-end tests against the real
backend are in [`tests/e2e`](../tests/e2e) (Playwright, owned by QA).
