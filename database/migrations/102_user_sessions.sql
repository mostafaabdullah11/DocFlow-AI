
-- migrate:up

-- DB-02-B: Persistent user sessions and refresh-token tracking.
-- Store token hashes only. Never store raw refresh tokens.

CREATE TABLE user_sessions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    company_id UUID NOT NULL,
    user_id UUID NOT NULL,

    refresh_token_hash TEXT NOT NULL,
    previous_token_hash TEXT,

    family_id UUID NOT NULL DEFAULT gen_random_uuid(),

    user_agent TEXT,
    ip_address INET,

    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_used_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    idle_expires_at TIMESTAMPTZ NOT NULL,
    absolute_expires_at TIMESTAMPTZ NOT NULL,

    revoked_at TIMESTAMPTZ,
    revoked_reason TEXT,

    CONSTRAINT fk_user_sessions_user
        FOREIGN KEY (company_id, user_id)
        REFERENCES users (company_id, id)
        ON DELETE CASCADE,

    CONSTRAINT uq_user_sessions_company_id
        UNIQUE (company_id, id),

    CONSTRAINT uq_user_sessions_refresh_token_hash
        UNIQUE (refresh_token_hash),

    CONSTRAINT ck_user_sessions_refresh_hash
        CHECK (btrim(refresh_token_hash) <> ''),

    CONSTRAINT ck_user_sessions_previous_hash
        CHECK (
            previous_token_hash IS NULL
            OR btrim(previous_token_hash) <> ''
        ),

    CONSTRAINT ck_user_sessions_token_rotation
        CHECK (
            previous_token_hash IS NULL
            OR previous_token_hash <> refresh_token_hash
        ),

    CONSTRAINT ck_user_sessions_expiration
        CHECK (
            idle_expires_at > created_at
            AND absolute_expires_at >= idle_expires_at
        ),

    CONSTRAINT ck_user_sessions_last_used
        CHECK (last_used_at >= created_at),

    CONSTRAINT ck_user_sessions_revoked_at
        CHECK (
            revoked_at IS NULL
            OR revoked_at >= created_at
        ),

    CONSTRAINT ck_user_sessions_revoked_reason
        CHECK (
            revoked_reason IS NULL
            OR (
                btrim(revoked_reason) <> ''
                AND revoked_at IS NOT NULL
            )
        )
);

-- Active sessions for a user.
CREATE INDEX ix_user_sessions_active_user
    ON user_sessions (user_id)
    WHERE revoked_at IS NULL;

-- Revoke all sessions in a refresh-token family.
CREATE INDEX ix_user_sessions_active_family
    ON user_sessions (company_id, family_id)
    WHERE revoked_at IS NULL;

-- Find expired active sessions.
CREATE INDEX ix_user_sessions_active_expiry
    ON user_sessions (idle_expires_at)
    WHERE revoked_at IS NULL;

-- Lookup previously rotated tokens for reuse detection.
CREATE INDEX ix_user_sessions_previous_hash
    ON user_sessions (previous_token_hash)
    WHERE previous_token_hash IS NOT NULL;


-- migrate:down

DROP TABLE user_sessions;
