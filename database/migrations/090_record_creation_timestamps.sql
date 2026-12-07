-- migrate:up

-- Add creation timestamps to the remaining core entities.
-- Documents already has created_at from migration 080.

ALTER TABLE companies
    ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE users
    ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE invoices
    ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now();

ALTER TABLE purchase_orders
    ADD COLUMN created_at TIMESTAMPTZ NOT NULL DEFAULT now();


-- migrate:down

ALTER TABLE purchase_orders
    DROP COLUMN created_at;

ALTER TABLE invoices
    DROP COLUMN created_at;

ALTER TABLE users
    DROP COLUMN created_at;

ALTER TABLE companies
    DROP COLUMN created_at;
