-- migrate:up

-- A company can approve the documents it uploads by default. Separation of
-- duties (uploader and reviewer may not approve) stays available as an
-- opt-in company setting (Settings > Company > Separation of duties).
ALTER TABLE company_settings
    ALTER COLUMN enforce_separation_of_duties SET DEFAULT FALSE;

-- Only companies that never changed their settings get the new default;
-- a policy an administrator saved explicitly is kept.
UPDATE company_settings
   SET enforce_separation_of_duties = FALSE
 WHERE updated_by IS NULL
   AND enforce_separation_of_duties;

-- migrate:down

ALTER TABLE company_settings
    ALTER COLUMN enforce_separation_of_duties SET DEFAULT TRUE;
