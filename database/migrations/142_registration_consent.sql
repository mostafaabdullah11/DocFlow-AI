-- migrate:up

ALTER TABLE companies
    ADD COLUMN registration_pending BOOLEAN NOT NULL DEFAULT FALSE,
    ADD COLUMN registration_activated_at TIMESTAMPTZ,
    ADD CONSTRAINT ck_company_pending_activation CHECK (
        NOT registration_pending OR registration_activated_at IS NULL
    );

ALTER TABLE users
    ADD COLUMN registration_pending BOOLEAN NOT NULL DEFAULT FALSE;

CREATE TABLE legal_documents (
    kind TEXT NOT NULL CHECK (kind IN ('terms', 'privacy')),
    version TEXT NOT NULL CHECK (
        length(btrim(version)) BETWEEN 1 AND 80
    ),
    content TEXT NOT NULL CHECK (
        length(btrim(content)) > 0
    ),
    is_current BOOLEAN NOT NULL DEFAULT FALSE,
    published_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (kind, version)
);

CREATE UNIQUE INDEX uq_legal_document_current
    ON legal_documents(kind) WHERE is_current;

ALTER TABLE legal_documents OWNER TO docflow_owner;

REVOKE ALL ON legal_documents
FROM PUBLIC, docflow_app, docflow_readonly;

GRANT SELECT ON legal_documents TO docflow_app;

CREATE TABLE user_consents (
    company_id UUID NOT NULL,
    user_id UUID NOT NULL,
    kind TEXT NOT NULL,
    version TEXT NOT NULL,

    accepted_at TIMESTAMPTZ NOT NULL DEFAULT now(),

    PRIMARY KEY (
        company_id,
        user_id,
        kind,
        version
    ),

    FOREIGN KEY (company_id, user_id)
        REFERENCES users(company_id, id),

    FOREIGN KEY (kind, version)
        REFERENCES legal_documents(kind, version)
);

SELECT docflow_secure_tenant_table(
    'public.user_consents'::regclass
);

REVOKE UPDATE, DELETE ON user_consents
FROM docflow_app;

REVOKE ALL ON user_consents
FROM docflow_readonly;


-- migrate:down

DROP TABLE user_consents;

DROP TABLE legal_documents;

ALTER TABLE users
    DROP COLUMN registration_pending;

ALTER TABLE companies
    DROP CONSTRAINT ck_company_pending_activation,
    DROP COLUMN registration_activated_at,
    DROP COLUMN registration_pending;