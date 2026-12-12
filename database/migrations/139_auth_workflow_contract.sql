-- migrate:up

-- Migration 139: schema contract required by the backend authentication,
-- approval-workflow and background-worker code (db/session.py REQUIRED_MIGRATIONS).
-- Purely additive: new nullable/defaulted columns, one new tenant table, one new
-- NOLOGIN role and two SECURITY DEFINER entry points. No existing data is changed.

------------------------------------------------------------------------------
-- 1. TOTP enrollment state on users
------------------------------------------------------------------------------
-- mfa_setup_expires_at: deadline of a pending (not yet confirmed) TOTP setup.
-- mfa_last_step: last accepted TOTP time step (replay protection); -1 = none.
ALTER TABLE users
    ADD COLUMN mfa_setup_expires_at TIMESTAMPTZ,
    ADD COLUMN mfa_last_step BIGINT NOT NULL DEFAULT -1,
    ADD CONSTRAINT ck_users_mfa_last_step CHECK (mfa_last_step >= -1);

------------------------------------------------------------------------------
-- 2. MFA login / enrollment challenges
------------------------------------------------------------------------------
CREATE TABLE auth_mfa_challenges (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID NOT NULL REFERENCES companies(id),
    user_id UUID NOT NULL,
    token_hash TEXT NOT NULL,
    purpose TEXT NOT NULL,
    pending_secret_encrypted BYTEA,
    account_role TEXT NOT NULL,
    password_changed_at TIMESTAMPTZ,
    expires_at TIMESTAMPTZ NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    consumed_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_auth_mfa_challenges_company_id UNIQUE (company_id, id),
    CONSTRAINT uq_auth_mfa_challenges_token_hash UNIQUE (token_hash),
    CONSTRAINT fk_auth_mfa_challenges_user
        FOREIGN KEY (company_id, user_id) REFERENCES users(company_id, id),
    CONSTRAINT ck_auth_mfa_challenges_purpose
        CHECK (purpose IN ('LOGIN', 'ENROLL')),
    CONSTRAINT ck_auth_mfa_challenges_token_hash
        CHECK (token_hash ~ '^[0-9a-f]{64}$'),
    CONSTRAINT ck_auth_mfa_challenges_secret_purpose
        CHECK (purpose = 'ENROLL' OR pending_secret_encrypted IS NULL),
    CONSTRAINT ck_auth_mfa_challenges_attempts CHECK (attempts >= 0),
    CONSTRAINT ck_auth_mfa_challenges_consumed
        CHECK (consumed_at IS NULL OR consumed_at >= created_at)
);
CREATE INDEX ix_auth_mfa_challenges_open
    ON auth_mfa_challenges(company_id, user_id)
    WHERE consumed_at IS NULL;
SELECT docflow_secure_tenant_table('public.auth_mfa_challenges'::regclass);
-- Challenges are consumed, never deleted by the application.
REVOKE DELETE ON auth_mfa_challenges FROM docflow_app;

------------------------------------------------------------------------------
-- 3. Per-IP authentication throttling (pre-tenant, like login_attempts_recent)
------------------------------------------------------------------------------
CREATE FUNCTION auth_ip_attempts_recent(p_ip INET, p_since TIMESTAMPTZ)
RETURNS BIGINT LANGUAGE SQL STABLE SECURITY DEFINER
SET search_path=pg_catalog,public AS $$
 SELECT count(*) FROM public.login_attempts
 WHERE ip_address=p_ip AND attempted_at>=p_since;
$$;
ALTER FUNCTION auth_ip_attempts_recent(INET,TIMESTAMPTZ) OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION auth_ip_attempts_recent(INET,TIMESTAMPTZ) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_ip_attempts_recent(INET,TIMESTAMPTZ) TO docflow_app;

------------------------------------------------------------------------------
-- 4. Approval workflow: analysis gate and policy fingerprint
------------------------------------------------------------------------------
ALTER TABLE documents
    ADD COLUMN analysis_status TEXT NOT NULL DEFAULT 'NOT_RUN',
    ADD CONSTRAINT ck_documents_analysis_status
        CHECK (analysis_status IN ('NOT_RUN', 'READY', 'FAILED'));

-- SHA-256 (hex) of the approval policy in force when the step was recorded;
-- NULL for steps recorded before this migration (treated as stale).
ALTER TABLE approval_steps
    ADD COLUMN policy_digest TEXT,
    ADD CONSTRAINT ck_approval_steps_policy_digest
        CHECK (policy_digest IS NULL OR policy_digest ~ '^[0-9a-f]{64}$');

------------------------------------------------------------------------------
-- 5. Background-worker role and tenant discovery
------------------------------------------------------------------------------
-- Workers run "SET LOCAL ROLE docflow_worker" only to discover tenants, then
-- operate per tenant as docflow_app. The login role used by worker processes
-- must be granted membership: GRANT docflow_worker TO <worker_login>.
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_worker') THEN
   CREATE ROLE docflow_worker NOLOGIN NOBYPASSRLS;
 END IF;
END $$;
GRANT USAGE ON SCHEMA public TO docflow_worker;

CREATE FUNCTION docflow_worker_companies()
RETURNS TABLE(company_id UUID) LANGUAGE SQL STABLE SECURITY DEFINER
SET search_path=pg_catalog,public AS $$
 SELECT c.id FROM public.companies c ORDER BY c.id;
$$;
ALTER FUNCTION docflow_worker_companies() OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION docflow_worker_companies() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION docflow_worker_companies() TO docflow_worker;

-- migrate:down

REVOKE ALL ON FUNCTION docflow_worker_companies() FROM docflow_worker;
DROP FUNCTION docflow_worker_companies();
REVOKE USAGE ON SCHEMA public FROM docflow_worker;
-- The cluster-wide role is kept if other databases still depend on it.
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_worker')
    AND NOT EXISTS (SELECT 1 FROM pg_shdepend d JOIN pg_roles r ON r.oid=d.refobjid
                    WHERE r.rolname='docflow_worker')
    AND NOT EXISTS (SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.roleid
                    WHERE r.rolname='docflow_worker') THEN
   DROP ROLE docflow_worker;
 END IF;
END $$;

ALTER TABLE approval_steps
    DROP CONSTRAINT ck_approval_steps_policy_digest,
    DROP COLUMN policy_digest;

ALTER TABLE documents
    DROP CONSTRAINT ck_documents_analysis_status,
    DROP COLUMN analysis_status;

DROP FUNCTION auth_ip_attempts_recent(INET,TIMESTAMPTZ);

DROP TABLE auth_mfa_challenges;

ALTER TABLE users
    DROP CONSTRAINT ck_users_mfa_last_step,
    DROP COLUMN mfa_last_step,
    DROP COLUMN mfa_setup_expires_at;
