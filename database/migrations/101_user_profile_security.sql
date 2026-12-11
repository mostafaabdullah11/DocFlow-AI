
-- migrate:up

-- DB-02-B: User profiles, account security, and MFA recovery.

-- full_name already exists in 002_users.sql.
ALTER TABLE users
    ADD COLUMN phone TEXT,
    ADD COLUMN theme_preference TEXT NOT NULL DEFAULT 'SYSTEM',
    ADD COLUMN mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN mfa_secret_encrypted BYTEA,
    ADD COLUMN mfa_enrolled_at TIMESTAMPTZ,
    ADD COLUMN password_changed_at TIMESTAMPTZ,
    ADD COLUMN must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN failed_login_count INTEGER NOT NULL DEFAULT 0,
    ADD COLUMN locked_until TIMESTAMPTZ,
    ADD COLUMN last_login_at TIMESTAMPTZ;

ALTER TABLE users
    ADD CONSTRAINT ck_users_theme_preference
        CHECK (theme_preference IN ('LIGHT', 'DARK', 'SYSTEM')),
    ADD CONSTRAINT ck_users_phone_nonblank
        CHECK (phone IS NULL OR btrim(phone) <> ''),
    ADD CONSTRAINT ck_users_failed_login_count
        CHECK (failed_login_count >= 0),
    ADD CONSTRAINT ck_users_mfa_enrollment
        CHECK (
            mfa_enabled IS FALSE
            OR (
                mfa_secret_encrypted IS NOT NULL
                AND mfa_enrolled_at IS NOT NULL
            )
        );

CREATE TABLE user_recovery_codes (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id UUID NOT NULL,
    user_id UUID NOT NULL,
    code_hash TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    used_at TIMESTAMPTZ,

    CONSTRAINT fk_recovery_codes_user
        FOREIGN KEY (company_id, user_id)
        REFERENCES users (company_id, id)
        ON DELETE CASCADE,

    CONSTRAINT ck_recovery_codes_hash_nonblank
        CHECK (btrim(code_hash) <> ''),

    CONSTRAINT uq_recovery_codes_user_hash
        UNIQUE (company_id, user_id, code_hash)
);

CREATE INDEX ix_recovery_codes_unused
    ON user_recovery_codes (company_id, user_id)
    WHERE used_at IS NULL;


-- migrate:down

DROP TABLE user_recovery_codes;

ALTER TABLE users
    DROP CONSTRAINT ck_users_mfa_enrollment,
    DROP CONSTRAINT ck_users_failed_login_count,
    DROP CONSTRAINT ck_users_phone_nonblank,
    DROP CONSTRAINT ck_users_theme_preference;

ALTER TABLE users
    DROP COLUMN last_login_at,
    DROP COLUMN locked_until,
    DROP COLUMN failed_login_count,
    DROP COLUMN must_change_password,
    DROP COLUMN password_changed_at,
    DROP COLUMN mfa_enrolled_at,
    DROP COLUMN mfa_secret_encrypted,
    DROP COLUMN mfa_enabled,
    DROP COLUMN theme_preference,
    DROP COLUMN phone;
