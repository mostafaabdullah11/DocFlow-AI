-- migrate:up

CREATE TABLE auth_email_change_challenges (
    id UUID NOT NULL UNIQUE,
    company_id UUID NOT NULL,
    user_id UUID NOT NULL,

    new_email TEXT NOT NULL
        CHECK (btrim(new_email) <> ''),

    binding_hash TEXT NOT NULL
        CHECK (binding_hash ~ '^[0-9a-f]{64}$'),

    code_hash TEXT NOT NULL
        CHECK (code_hash ~ '^[0-9a-f]{64}$'),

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
    'public.auth_email_change_challenges'::regclass
);

REVOKE ALL ON auth_email_change_challenges
FROM docflow_readonly;

REVOKE DELETE ON auth_email_change_challenges
FROM docflow_app;


-- migrate:down

DROP TABLE auth_email_change_challenges;