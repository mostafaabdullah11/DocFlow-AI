-- migrate:up

CREATE TABLE auth_trusted_devices (
    id UUID PRIMARY KEY,
    company_id UUID NOT NULL,
    user_id UUID NOT NULL,

    token_hash TEXT NOT NULL UNIQUE
        CHECK (token_hash ~ '^[0-9a-f]{64}$'),

    user_agent TEXT NOT NULL
        CHECK (length(user_agent) <= 256),

    ip_address INET NOT NULL,

    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,
    last_used_at TIMESTAMPTZ NOT NULL,
    revoked_at TIMESTAMPTZ,

    FOREIGN KEY (company_id, user_id)
        REFERENCES users(company_id, id)
        ON DELETE CASCADE,

    CHECK (expires_at > created_at)
);

CREATE INDEX ix_trusted_devices_user
    ON auth_trusted_devices(company_id, user_id)
    WHERE revoked_at IS NULL;

SELECT docflow_secure_tenant_table(
    'public.auth_trusted_devices'::regclass
);

REVOKE ALL ON auth_trusted_devices
FROM docflow_readonly;

REVOKE DELETE ON auth_trusted_devices
FROM docflow_app;


CREATE FUNCTION auth_invalidate_trusted_devices()
RETURNS TRIGGER

LANGUAGE plpgsql
SECURITY DEFINER

SET search_path=pg_catalog,public

AS $$

BEGIN

    IF OLD.password_hash IS DISTINCT FROM NEW.password_hash

       OR OLD.password_changed_at
          IS DISTINCT FROM NEW.password_changed_at

       OR OLD.email
          IS DISTINCT FROM NEW.email

       OR OLD.email_verified_at
          IS DISTINCT FROM NEW.email_verified_at

       OR OLD.email_verified_address
          IS DISTINCT FROM NEW.email_verified_address

       OR OLD.mfa_secret_encrypted
          IS DISTINCT FROM NEW.mfa_secret_encrypted

       OR OLD.mfa_enabled
          IS DISTINCT FROM NEW.mfa_enabled

       OR OLD.role
          IS DISTINCT FROM NEW.role

       OR OLD.is_active
          IS DISTINCT FROM NEW.is_active

       OR OLD.must_change_password
          IS DISTINCT FROM NEW.must_change_password

    THEN

        UPDATE public.auth_trusted_devices

        SET revoked_at=clock_timestamp()

        WHERE company_id=OLD.company_id
          AND user_id=OLD.id
          AND revoked_at IS NULL;

    END IF;

    RETURN NEW;

END;

$$;


ALTER FUNCTION auth_invalidate_trusted_devices()
OWNER TO docflow_owner;

REVOKE ALL ON FUNCTION auth_invalidate_trusted_devices()
FROM PUBLIC;


CREATE TRIGGER trg_auth_invalidate_trusted_devices

AFTER UPDATE ON users

FOR EACH ROW

EXECUTE FUNCTION auth_invalidate_trusted_devices();


-- migrate:down

DROP TRIGGER trg_auth_invalidate_trusted_devices
ON users;

DROP FUNCTION auth_invalidate_trusted_devices();

DROP TABLE auth_trusted_devices;