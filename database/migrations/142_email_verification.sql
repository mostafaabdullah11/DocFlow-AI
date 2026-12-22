-- migrate:up

ALTER TABLE users
    ADD COLUMN email_verified_at TIMESTAMPTZ,
    ADD COLUMN email_verified_address TEXT,
    ADD CONSTRAINT ck_users_verified_email_pair CHECK (
        (email_verified_at IS NULL) =
        (email_verified_address IS NULL)
    );

CREATE TABLE auth_email_challenges (
    id UUID NOT NULL UNIQUE,
    company_id UUID NOT NULL,
    user_id UUID NOT NULL,

    email TEXT NOT NULL,

    token_hash TEXT NOT NULL
        CHECK (token_hash ~ '^[0-9a-f]{64}$'),

    code_hash TEXT NOT NULL
        CHECK (code_hash ~ '^[0-9a-f]{64}$'),

    password_changed_at TIMESTAMPTZ,

    created_at TIMESTAMPTZ NOT NULL,
    expires_at TIMESTAMPTZ NOT NULL,

    attempts INTEGER NOT NULL DEFAULT 0
        CHECK (attempts BETWEEN 0 AND 5),

    consumed_at TIMESTAMPTZ,

    PRIMARY KEY (company_id, user_id),

    FOREIGN KEY (company_id, user_id)
        REFERENCES users(company_id, id)
        ON DELETE CASCADE,

    CHECK (expires_at > created_at)
);

SELECT docflow_secure_tenant_table(
    'public.auth_email_challenges'::regclass
);

REVOKE SELECT ON auth_email_challenges
FROM docflow_readonly;


-- migrate:down

DROP TABLE auth_email_challenges;

ALTER TABLE users
    DROP CONSTRAINT ck_users_verified_email_pair,
    DROP COLUMN email_verified_address,
    DROP COLUMN email_verified_at;