-- migrate:up
CREATE TABLE companies (
    id                UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name              TEXT NOT NULL,
    default_currency  VARCHAR(3) NOT NULL DEFAULT 'EGP',
    CONSTRAINT ck_companies_currency
        CHECK (default_currency ~ '^[A-Z]{3}$')
);

-- migrate:down
DROP TABLE companies;
