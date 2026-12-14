-- migrate:up

CREATE TABLE user_avatars (
    company_id UUID NOT NULL,
    user_id UUID NOT NULL,
    image_data BYTEA NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),

    PRIMARY KEY (company_id, user_id),

    FOREIGN KEY (company_id, user_id)
        REFERENCES users(company_id, id)
        ON DELETE CASCADE,

    CHECK (octet_length(image_data) BETWEEN 1 AND 2097152)
);

SELECT docflow_secure_tenant_table(
    'public.user_avatars'::regclass
);

REVOKE ALL ON user_avatars FROM docflow_readonly;


-- migrate:down

DROP TABLE user_avatars;