# DocFlow AI — Backend Security

Controls as implemented in `backend/app/core/security.py`, `core/config.py`,
`api/*` and the PostgreSQL repositories. Each control listed under "Verified
by" has an automated test that passed on 2026-12-04
(`tests/security/test_api_security.py`, backend `tests/test_security*.py`).

## 1. Authentication

| Control | Implementation | Verified by |
|---|---|---|
| Password storage | Argon2 via `pwdlib` (`PasswordHash.recommended()`); plain passwords never stored or logged. Length 8–128. | backend auth tests |
| Login errors | Unknown email and wrong password return the same 401 `AUTHENTICATION_FAILED` message (no account enumeration). | `test_auth_integration.py` |
| Token | JWT HS256 with `sub`, `company_id`, `role`, `iss`, `aud`, `jti`, `iat`, `exp`; lifetime `JWT_EXPIRATION_HOURS` (8 h). | `test_api_security.py` (8-hour lifetime) |
| Token validation | Signature, algorithm allow-list (`HS256` only), issuer, audience and expiry are enforced; `alg: none`, tampered and expired tokens → 401. | `test_api_security.py` |
| Secret | `JWT_SECRET` from the environment; missing, placeholder (`SET_RANDOM_SECRET_LOCALLY`) or shorter-than-32-byte secrets are refused. | backend `test_security.py` |
| Current user | Every protected request reloads the user; deactivated users are rejected. | backend tests |
| Frontend storage | The access token is held in memory only (not `localStorage`), reducing XSS token theft. | frontend tests |

## 2. Authorization

| Role | Allowed |
|---|---|
| `ADMIN` | Everything an employee can do, plus create/list users (`/users`) and approve documents. |
| `EMPLOYEE` | Upload, view, edit, review, acknowledge issues, resolve duplicates, match, export, dashboard. |

* Employee attempts to approve → 403 "Administrator approval is required."
* Employee attempts to create users → 403.

## 3. Company isolation

* `company_id` is taken **only** from the verified token, never from the
  request body or query.
* Every SQL statement on business tables filters by `company_id`; the
  database also enforces company-consistent composite foreign keys.
* Accessing another company's document, file, preview, issues, flags or
  matches returns **404** (not 403), so the existence of foreign IDs is not
  revealed.
* Users lists, dashboard counters and exports are computed from the caller's
  company only.
* Verified by: `test_api_security.py` isolation tests and E2E
  `test_company_isolation.spec.ts`.

## 4. Upload security

| Control | Value |
|---|---|
| Allowed types | PDF, JPEG, PNG — extension **and** declared MIME must agree |
| Content check | PDF must start with `%PDF-` and parse; images must open with Pillow in the declared format and pass `verify()` |
| Size limit | `MAX_UPLOAD_SIZE` (10 MB) → 413 |
| Page limit | `MAX_PDF_PAGES` (10) → 422 |
| Encrypted PDF | rejected (422) |
| Image bomb | pixel-count limit → 422 |
| File name | sanitised by `clean_filename`; never used as a filesystem path (bytes are stored in PostgreSQL) |
| Downloads | `Cache-Control: private, no-store`, `X-Content-Type-Options: nosniff`, attachment disposition |

A rejected upload creates no database row (verified in `test_api_security.py`).

## 5. Input handling and errors

* SQL uses bound parameters only; SQL-injection probes in search, filters and
  IDs return normal results or 422 (verified).
* Workflow request bodies use `extra="forbid"`; invalid UUIDs, JSON and
  over-long values → 422.
* All errors use `{"error": {"code", "message"}}`. Unexpected and
  SQLAlchemy errors return a generic message; stack traces, SQL and file paths
  are never returned (verified by the "no internal leak" test).
* CSV/XLSX export escapes formula-leading cells.

## 6. AI and external services

* Default `DOCFLOW_ENABLE_LLM=0`: documents never leave the server.
* Tests run with the LLM disabled and block outbound network calls
  ("outbound network attempts blocked during unit tests: 0").
* API keys are read from the environment only and are never logged.

## 7. Transport and deployment

* CORS is restricted to `ALLOWED_ORIGINS`.
* HTTPS is expected to be terminated by the hosting platform or reverse
  proxy. **Production HTTPS is not verified** because no production deployment
  exists yet (see [`docs/deployment.md`](../deployment.md)).
* Secrets live in `.env` (git-ignored) locally and in GitHub/hosting secret
  stores in CI/production. `.env.example` contains placeholders only.

## 8. Known limitations

* No login rate limiting / lockout is implemented.
* No refresh tokens or server-side token revocation: a token stays valid until
  it expires (8 h) unless the user is deactivated.
* Background processing is not a durable queue.
