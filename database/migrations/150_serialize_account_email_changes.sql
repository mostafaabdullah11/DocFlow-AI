-- migrate:up
-- Serialize ownership of normalized email addresses across the two account tables.
CREATE FUNCTION docflow_lock_account_email()
RETURNS trigger
LANGUAGE plpgsql
SET search_path = pg_catalog
AS $$
BEGIN
  IF TG_OP = 'UPDATE' THEN
    IF lower(btrim(OLD.email)) = lower(btrim(NEW.email)) THEN
      RETURN NEW;
    END IF;
  END IF;
  PERFORM pg_advisory_xact_lock(hashtextextended(lower(btrim(NEW.email)), 742610));
  RETURN NEW;
END;
$$;

ALTER FUNCTION docflow_lock_account_email() OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION docflow_lock_account_email() FROM PUBLIC;

-- Trigger order is alphabetical. These locks precede each cross-table lookup.
CREATE TRIGGER trg_a_lock_platform_email
BEFORE INSERT OR UPDATE OF email ON platform_users
FOR EACH ROW EXECUTE FUNCTION docflow_lock_account_email();

CREATE TRIGGER trg_a_lock_tenant_email
BEFORE INSERT OR UPDATE OF email ON users
FOR EACH ROW EXECUTE FUNCTION docflow_lock_account_email();

-- migrate:down
DROP TRIGGER trg_a_lock_tenant_email ON users;
DROP TRIGGER trg_a_lock_platform_email ON platform_users;
DROP FUNCTION docflow_lock_account_email();

