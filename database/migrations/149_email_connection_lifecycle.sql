-- migrate:up

ALTER TABLE external_connections
  ADD COLUMN deleted_at TIMESTAMPTZ,
  ADD CONSTRAINT ck_external_connections_deleted_state CHECK (
    deleted_at IS NULL
    OR (disconnected_at IS NOT NULL AND credential_envelope_ref IS NULL)
  );

-- Deduplicate legacy case-variant mail connections before normalizing account_label.
WITH ranked AS (
  SELECT id,
         company_id,
         provider,
         lower(btrim(account_label)) AS norm_label,
         row_number() OVER (
           PARTITION BY company_id, provider, lower(btrim(account_label))
           ORDER BY
             (deleted_at IS NULL) DESC,
             (disconnected_at IS NULL) DESC,
             (credential_envelope_ref IS NOT NULL) DESC,
             connected_at DESC,
             id DESC
         ) AS rn
    FROM external_connections
   WHERE provider IN ('GMAIL', 'MICROSOFT365', 'IMAP')
)
UPDATE external_connections c
   SET disconnected_at = COALESCE(c.disconnected_at, now()),
       deleted_at = COALESCE(c.deleted_at, now()),
       credential_envelope_ref = NULL,
       readiness = 'EXTERNAL_ACCESS_PENDING',
       account_label = c.account_label || '#superseded-' || left(c.id::text, 8)
  FROM ranked r
 WHERE c.id = r.id
   AND r.rn > 1;

UPDATE external_connections
   SET account_label = lower(btrim(account_label))
 WHERE provider IN ('GMAIL', 'MICROSOFT365', 'IMAP')
   AND deleted_at IS NULL
   AND account_label <> lower(btrim(account_label));

CREATE FUNCTION docflow_normalize_mail_account_label()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  IF NEW.provider IN ('GMAIL', 'MICROSOFT365', 'IMAP') AND NEW.deleted_at IS NULL THEN
    NEW.account_label := lower(btrim(NEW.account_label));
  ELSE
    NEW.account_label := btrim(NEW.account_label);
  END IF;
  RETURN NEW;
END;
$$;

ALTER FUNCTION docflow_normalize_mail_account_label() OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION docflow_normalize_mail_account_label() FROM PUBLIC;

CREATE TRIGGER trg_normalize_mail_account_label
  BEFORE INSERT OR UPDATE OF provider, account_label, deleted_at ON external_connections
  FOR EACH ROW
  EXECUTE FUNCTION docflow_normalize_mail_account_label();

CREATE UNIQUE INDEX ux_external_connections_mail_active_ci
  ON external_connections (company_id, provider, lower(btrim(account_label)))
  WHERE provider IN ('GMAIL', 'MICROSOFT365', 'IMAP') AND deleted_at IS NULL;

-- migrate:down

DROP INDEX ux_external_connections_mail_active_ci;
DROP TRIGGER trg_normalize_mail_account_label ON external_connections;
DROP FUNCTION docflow_normalize_mail_account_label();

ALTER TABLE external_connections
  DROP CONSTRAINT ck_external_connections_deleted_state,
  DROP COLUMN deleted_at;
