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

## Frontend review release — 2026-12-20

- Live dashboard uses the existing `GET /dashboard/v2` endpoint, scoped to the authenticated company and user. Owner/admin/manager analytics depend on `analytics:view`; employees see their own work. Financial values are grouped by currency and must be reconciled before accounting sign-off.
- Settings sections can be linked directly using `/settings?section=appearance|language|profile|security|notifications|company|legal`. Company settings depend on permission. Account and security controls use the existing live APIs.
- Language preference persists locally, with RTL direction for Arabic. Core UI copy and navigation are localized; some legacy/dynamic labels and service messages may still be English.
- Signup requires acceptance of the draft privacy and terms pages in the browser. The current registration API has no consent-history field; the checkbox does not create server-side proof of consent.
- Keep frontend and API on the same hostname in local development (both `127.0.0.1` or both `localhost`) for cookie-backed session refresh. Do not store access tokens in browser storage. Session time limits and MFA policy are enforced by the existing backend; this release does not alter them.
- The owner role is **company owner**, not platform super-admin. No backend, database, AI, or infrastructure changes are included.

For the release verification and remaining boundaries, see the accompanying IMPLEMENTATION_REPORT.md.
