
-- ==========================================
-- DOCFLOW AI - PRODUCTION ROLE BOOTSTRAP
-- ==========================================
-- Run after all database migrations.
-- Passwords are supplied through psql variables.
-- Requires a privileged provisioning account.

\set ON_ERROR_STOP on

-- Read secrets from the container environment.
\getenv backend_password POSTGRES_BACKEND_PASSWORD
\getenv worker_password POSTGRES_WORKER_PASSWORD

-- ==========================================
-- Create limited login roles if absent
-- ==========================================

SELECT
    'CREATE ROLE docflow_backend LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles
    WHERE rolname = 'docflow_backend'
)
\gexec

SELECT
    'CREATE ROLE docflow_worker_login LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS'
WHERE NOT EXISTS (
    SELECT 1 FROM pg_roles
    WHERE rolname = 'docflow_worker_login'
)
\gexec

-- ==========================================
-- Enforce security and set passwords
-- ==========================================

ALTER ROLE docflow_backend
    LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS
    PASSWORD :'backend_password';

ALTER ROLE docflow_worker_login
    LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS
    PASSWORD :'worker_password';

-- ==========================================
-- Runtime role membership
-- ==========================================

GRANT docflow_app TO docflow_backend;

GRANT docflow_app TO docflow_worker_login;

GRANT docflow_worker TO docflow_worker_login;

-- ==========================================
-- Database connection permissions
-- ==========================================

SELECT format(
    'GRANT CONNECT ON DATABASE %I TO docflow_backend, docflow_worker_login',
    current_database()
)
\gexec

-- ==========================================
-- Backend schema readiness
-- ==========================================

GRANT SELECT ON TABLE public.schema_migrations
    TO docflow_backend;

-- ==========================================
-- Verification
-- ==========================================

SELECT
    rolname,
    rolcanlogin,
    rolsuper,
    rolbypassrls
FROM pg_roles
WHERE rolname IN (
    'docflow_backend',
    'docflow_worker_login'
)
ORDER BY rolname;
