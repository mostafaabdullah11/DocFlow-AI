# DocFlow AI — Backend Architecture

This document describes the FastAPI backend as implemented in `backend/`.
API details are in [`docs/api.md`](../api.md), business rules in
[business-rules.md](business-rules.md) and security in [security.md](security.md).
Diagrams: [component](../diagrams/component-architecture.png),
[class](../diagrams/backend-class.png),
[upload/processing sequence](../diagrams/upload-processing-sequence.png).

## 1. Layers and responsibilities

| Layer | Location | Responsibility |
|---|---|---|
| Application | `app/main.py` | Creates the FastAPI app, CORS, exception handlers, `/`, `/health`, `/ready`; mounts the routers. |
| API (routers) | `app/api/auth.py`, `users.py`, `workspace.py`, `workflow.py` | HTTP contract only: request parsing, authentication dependency, status codes. `workspace.router` includes `workflow.router`. |
| Schemas | `app/schemas/` | Pydantic request/response models (`auth.py`, `workspace.py`, `workflow.py`, `documents.py`). Workflow inputs use `extra="forbid"`. |
| Services | `app/services/` | Business logic without HTTP: authentication, file inspection, processing, validation, duplicate detection, matching, export. |
| Repositories | `app/repositories/` | PostgreSQL access with SQLAlchemy Core/text queries in company-scoped transactions (`PostgresAuthRepository`, `PostgresWorkspace`, `PostgresWorkflow`) plus in-memory variants for unit tests. |
| Integrations | `app/integrations/` | `AIAdapter` protocol, `RealAIAdapter` (calls `ai.pipeline.process_document`) and `FakeAIAdapter` (explicitly marked mock output). |
| Core | `app/core/` | Settings (`config.py`), JWT and Argon2 (`security.py`), dependencies, `AppException` hierarchy and the error envelope (`exceptions.py`). |
| DB | `app/db/session.py` | Engine/session factory, `is_database_available()`, `is_database_schema_ready()`. |

`app/api/documents.py` is an earlier document router that is **not mounted**
in `main.py` (only a unit test imports it). The live document API is
`workspace.py` + `workflow.py`.

## 2. Storage modes

`AUTH_STORAGE` is read at import time:

* `postgres` — production/integration mode. Companies, users, documents,
  original file bytes (`documents.file_data`), extraction results, validation
  issues, duplicate flags and PO matches are stored in PostgreSQL.
* `memory` — unit-test and demo mode (`FakeAuthRepository`, `MemoryWorkspace`).
  `/ready` reports `"persistent": false`.

## 3. Database integration

* Connection: `DATABASE_URL` in SQLAlchemy form (`postgresql+psycopg://…`).
* Schema ownership: the Database Engineer's dbmate migrations in
  `database/migrations/`; the backend never creates tables.
* `/ready` returns 503 when PostgreSQL is unreachable or migrations are
  incomplete.
* Each mutating operation runs in one transaction and locks the company row
  (`lock_company`) so concurrent uploads/decisions in the same company are
  serialised.
* Optimistic concurrency: clients send `revision` (the document's
  `updated_at`). A stale revision returns **409 CONFLICT**
  ("Document changed. Refresh before continuing.").
* PostgreSQL vocabulary differs in two places and is mapped by the repository:
  duplicate basis `SAME_SUPPLIER_AND_NUMBER`/`SAME_FILE` (DB) ↔
  `SUPPLIER_AND_NUMBER`/`SAME_FILE_HASH` (API).

## 4. AI integration

* `POST /documents` stores the file, then schedules
  `processing_service.process_new_upload` with FastAPI `BackgroundTasks`.
* `begin_processing` moves the document to `PROCESSING` and returns a
  revision; `run_processing` ignores stale attempts (revision changed).
* `AI_PROCESSING_MODE=real` calls `RealAIAdapter.extract_for_storage`, which
  wraps `ai.pipeline.process_document` (RULES_ONLY by default; an external LLM
  is used only when `DOCFLOW_ENABLE_LLM=1` and a key is configured).
* The adapter maps the AI contract (`docs/ai/extraction-contract.md`) to the
  stored invoice/PO model, including per-field confidences and warnings.
* An exception in extraction stores a `FAILED` extraction outcome; the
  document still reaches `PENDING_REVIEW` so a person can enter data manually.
  Database errors during persistence never overwrite data with `FAILED`.
* A document stuck in `PROCESSING` for more than 20 minutes can be reprocessed.
* Limitation: `BackgroundTasks` are not durable jobs; a process restart during
  extraction leaves the document in `PROCESSING` until it is reprocessed.

## 5. Request flow (upload example)

1. `workspace_user` dependency decodes the JWT and loads the active user.
2. `file_service.inspect_file` checks size (≤ `MAX_UPLOAD_SIZE`), real file
   signature (PDF `%PDF-`, JPEG, PNG), image integrity and PDF page count
   (≤ `MAX_PDF_PAGES`).
3. `PostgresWorkspace.create` inserts the document with SHA-256 and bytes.
4. Background processing runs; validation and duplicate checks are refreshed
   when extraction finishes and whenever data is saved.

## 6. Running locally

See [`backend/README.md`](../../backend/README.md) for the full guide. Short form:

```bash
cd backend
python -m venv .venv && .venv/Scripts/activate      # Windows; use bin/activate on Linux
pip install -r requirements.txt -r ../ai/requirements.txt
# .env at the repository root provides DATABASE_URL, JWT_SECRET, AUTH_STORAGE=postgres …
uvicorn app.main:app --reload
python -m pytest -q                                    # unit tests (no network, no Gemini)
DOCFLOW_TEST_DATABASE_URL=postgres://…/docflow_ai_test python -m pytest -q   # + PostgreSQL tests
```
