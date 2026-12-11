# RLS design and privileged entry points

**Migration:** 110. Every new tenant table in migrations 120–136 calls
`docflow_secure_tenant_table('public.TABLE'::regclass)` in its `migrate:up`.
This enables and forces RLS, creates a tenant-scoped policy for `docflow_app`
and `docflow_readonly`, and grants minimal DML access. Core `companies` uses
`id`, every other tenant-scoped table uses `company_id`.

**Ordinary request:** backend M3 must authenticate tenant/actor, acquire a pooled
connection, `BEGIN`, issue `SELECT set_config('app.company_id', :company_uuid, true)`
(equivalent to `SET LOCAL app.company_id`), perform all queries and `COMMIT`.
Never use a session-level `SET` on a shared connection. When setting is missing,
ordinary tenant SELECT returns zero rows and INSERT/UPDATE checks reject
cross-tenant writes. All tenant linkages use composite company FKs wherever
possible. **A client must not be allowed to choose arbitrary tenant UUIDs**;
the backend establishes scope from an authenticated principal.

**Roles:** `docflow_app` is NOLOGIN and NOBYPASSRLS; M5 creates its LOGIN member.
`docflow_readonly` has SELECT only and is RLS restricted.
`docflow_owner` is privileged NOLOGIN/BYPASSRLS. This privilege is required for
pre-tenant email login/registration SECURITY DEFINER routines with forced RLS;
its use must be limited to trusted functions reviewed by M3/M5. **Never grant
`docflow_owner` membership to the ordinary backend login.** The migration-only
helper `docflow_secure_tenant_table` intentionally remains owned by the privileged
migration account so it can secure later newly created tables; its EXECUTE is
revoked from untrusted roles.

**Auth entry points** (`auth_find_user_by_email`, `auth_register_company`)
execute under trusted definer and expose fixed columns. Login attempt functions
handle non-tenant pre-auth data without table-level SELECT grants. Durable worker
functions require the tenant setting; `jobs_claim_next` uses SKIP LOCKED.

**Caveat:** backend migrations' existing SQL and integration tests still use
an administrative connection; PostgreSQL 16 acceptance requires re-running with
an actual `docflow_app` login and verifying view-specific privileges.

**Search path:** privileged functions use `search_path=pg_catalog,public`; no
application-supplied dynamic SQL identifiers are accepted. Review permissions
on `public` and ownership for newly created extension objects in deployment.
