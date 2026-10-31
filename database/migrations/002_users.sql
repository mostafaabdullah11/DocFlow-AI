-- migrate:up
CREATE TABLE users (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    company_id      UUID NOT NULL,
    email           TEXT NOT NULL,
    full_name       TEXT NOT NULL,
    password_hash   TEXT NOT NULL,
    role            TEXT NOT NULL,
    is_active       BOOLEAN NOT NULL DEFAULT TRUE,
    CONSTRAINT fk_users_company FOREIGN KEY (company_id)
        REFERENCES companies(id),
    CONSTRAINT uq_users_company_id UNIQUE (company_id, id),
    CONSTRAINT ck_users_role CHECK (role IN ('ADMIN', 'EMPLOYEE')),
    CONSTRAINT ck_users_email_nonblank CHECK (btrim(email) <> '')
);

CREATE UNIQUE INDEX uq_users_email_ci ON users (lower(btrim(email)));

-- migrate:down
DROP TABLE users;
