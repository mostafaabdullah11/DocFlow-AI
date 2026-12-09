-- migrate:up

CREATE TABLE company_settings (
    company_id UUID PRIMARY KEY REFERENCES companies(id) ON DELETE CASCADE,
    default_currency CHAR(3) NOT NULL DEFAULT 'EGP',
    dual_approval_threshold NUMERIC(14,2) NOT NULL DEFAULT 100000.00,
    enforce_separation_of_duties BOOLEAN NOT NULL DEFAULT TRUE,
    require_2fa_for_privileged BOOLEAN NOT NULL DEFAULT TRUE,
    duplicate_window_days INTEGER NOT NULL DEFAULT 90,
    updated_by UUID,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT fk_settings_updater FOREIGN KEY (company_id,updated_by) REFERENCES users(company_id,id),
    CONSTRAINT ck_settings_currency CHECK (default_currency ~ '^[A-Z]{3}$'),
    CONSTRAINT ck_settings_threshold CHECK (dual_approval_threshold >= 0),
    CONSTRAINT ck_settings_duplicate_window CHECK (duplicate_window_days BETWEEN 1 AND 3650)
);
INSERT INTO company_settings(company_id, default_currency)
SELECT id, default_currency FROM companies;
CREATE FUNCTION docflow_company_settings_on_create() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO company_settings(company_id, default_currency) VALUES (NEW.id,NEW.default_currency);
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_company_settings_after_create AFTER INSERT ON companies
FOR EACH ROW EXECUTE FUNCTION docflow_company_settings_on_create();

-- migrate:down

DROP TRIGGER trg_company_settings_after_create ON companies;
DROP FUNCTION docflow_company_settings_on_create();
DROP TABLE company_settings;
