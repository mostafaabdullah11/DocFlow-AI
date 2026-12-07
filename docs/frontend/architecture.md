# DocFlow AI — Frontend Architecture

React 19 + TypeScript 6 single-page application built with Vite 8
(`frontend/`). Page-by-page behaviour is described in [pages.md](pages.md);
end-user instructions with screenshots are in
[`docs/user-manual.md`](../user-manual.md).

## 1. Structure

| Folder | Content |
|---|---|
| `src/main.tsx`, `src/App.tsx` | Entry point, router (`createBrowserRouter`), workspace-mode selection, readiness gate |
| `src/pages/` | Route pages: `LoginPage`, `RegisterPage`, `LocalDashboardPage`, `LocalUploadPage`, `LocalDocumentsPage`, `LocalDocumentDetailsPage`, `DocumentReviewPage`, `LocalExportPage`, `UsersPage`; `DashboardPage`, `UploadPage`, `DocumentsPage` are the original mock-data pages used in `demo` mode |
| `src/components/layout/` | `AppShell`, `WorkspaceLayout`, `AriesWorkspace` (sidebar + header), `AriesAuth` (auth screens) |
| `src/components/auth/` | `ProtectedRoute` (authentication and role guard), `AuthVisual` |
| `src/components/documents/` | Upload components (`DocumentUpload`, `LiveDocumentUpload`) |
| `src/components/workspace/` | `DocumentViewer` (PDF/image preview with paging and zoom), `ReviewExtras` (validation issues, duplicates, PO matching), `WorkspaceUI` (shared cards, badges, confidence indicators) |
| `src/components/common/` | Icons and brand elements |
| `src/context/AuthContext.tsx` | Authentication state: current user, login, register, logout, session-expiry handling |
| `src/services/` | `api.ts` (HTTP client), `authService.ts`, `workspaceService.ts` (documents, checks, exports, dashboard), `workflowService.ts` (save, review, approve, reprocess, matching), `documentService.ts` / `liveDocumentService.ts` (mock and live document listing) |
| `src/types/` | TypeScript models mirroring the API contract (`auth.ts`, `documents.ts`) |
| `src/mocks/` | Mock users and documents for `demo` mode |
| `src/hooks/useUnsavedChanges.ts` | Warns before leaving a page with unsaved edits |
| `src/styles/` | Design system CSS (`design.css`, `workspace.css`, `workflow.css`, theme files) |
| `src/tests/setup.ts` | Vitest + Testing Library setup |

## 2. Workspace modes (`VITE_DOCUMENTS_MODE`)

| Mode | Used for | Backend |
|---|---|---|
| `live` | Normal use; **always used in production builds** | Real API with `AUTH_STORAGE=postgres`; review route `/documents/:id/review` enabled |
| `local` | Development against an in-memory backend | Real API with memory storage |
| `demo` | UI development without a backend (default in `npm run dev` when unset) | Mock data from `src/mocks/` |

In `live`/`local` mode `WorkspaceConnectionGate` calls `GET /ready` first and
refuses to start if the backend storage does not match the mode (for example a
`live` build connected to a non-persistent backend).

## 3. API client (`services/api.ts`)

* Base URL from `VITE_API_BASE_URL` (Docker build uses `/api`, proxied by Nginx).
* JSON requests with a 20 s timeout (`AbortController`).
* The JWT is kept **in memory only** (`setAccessToken`); a full page reload
  therefore signs the user out. This is a deliberate XSS-hardening decision.
* A 401 response clears the token and notifies subscribers
  (`subscribeSessionExpired`), which return the user to the login page with a
  "session expired" message.
* Errors are converted to `ApiClientError` with the backend's
  `{"error":{"code","message"}}` message, so pages can show the server's
  explanation (for example the exact approval-blocking rule).
* Binary responses (original file, preview, CSV/XLSX) use `apiRequestBlob`.

## 4. State management

* Authentication state: React context (`AuthContext`).
* Page data: local component state loaded through the services; no global
  store is needed. The review page polls `GET /documents/{id}/status` while a
  document is `UPLOADED`/`PROCESSING`.
* Every mutating request sends the document `revision`; a 409 conflict tells
  the user to refresh.

## 5. Routing and protection

| Route | Access |
|---|---|
| `/`, `/login`, `/register` | public |
| `/dashboard`, `/upload`, `/documents`, `/documents/:id`, `/documents/:id/review`, `/export` | authenticated |
| `/admin/users` | `ADMIN` only (`ProtectedRoute allowedRoles={["ADMIN"]}`) |

## 6. Build, lint and test

| Command | Purpose |
|---|---|
| `npm run dev` | Vite dev server (port 5173) |
| `npm run build` | `tsc --noEmit` type check + production build to `dist/` |
| `npm run lint` | ESLint 10 (`eslint.config.js`: JS + TypeScript recommended + React hooks) |
| `npm test` | Vitest 5 + Testing Library in jsdom (`vitest.config.ts`) |

Production image: `frontend/Dockerfile` builds the app and serves `dist/` with
Nginx (`frontend/nginx.conf`), which also proxies `/api/` to the backend.
