
-- migrate:up

-- DB-02-A: Four roles and company owner rule

ALTER TABLE users
ADD COLUMN approval_limit NUMERIC(14,2);

ALTER TABLE users
DROP CONSTRAINT IF EXISTS ck_users_role;

ALTER TABLE users
ADD CONSTRAINT ck_users_role
CHECK (
    role IN ('OWNER', 'ADMIN', 'MANAGER', 'EMPLOYEE')
);

ALTER TABLE users
ADD CONSTRAINT ck_users_approval_limit
CHECK (
    approval_limit IS NULL
    OR approval_limit >= 0
);

ALTER TABLE users
ADD CONSTRAINT ck_users_manager_limit
CHECK (
    role <> 'MANAGER'
    OR approval_limit IS NOT NULL
);

-- Promote the earliest active ADMIN in each company.
WITH ranked_admins AS (
    SELECT
        id,
        ROW_NUMBER() OVER (
            PARTITION BY company_id
            ORDER BY created_at ASC, id ASC
        ) AS rn
    FROM users
    WHERE role = 'ADMIN'
      AND is_active IS TRUE
)
UPDATE users AS u
SET role = 'OWNER'
FROM ranked_admins AS r
WHERE u.id = r.id
  AND r.rn = 1;

-- Verify the existing companies have exactly one owner.
DO $$
BEGIN
    IF EXISTS (
        SELECT 1
        FROM companies c
        WHERE (
            SELECT COUNT(*)
            FROM users u
            WHERE u.company_id = c.id
              AND u.role = 'OWNER'
              AND u.is_active IS TRUE
        ) <> 1
    ) THEN
        RAISE EXCEPTION
            'DB-02-A: Every existing company must have exactly one active OWNER';
    END IF;
END;
$$;

-- Never allow two active owners in the same company.
CREATE UNIQUE INDEX ux_users_one_active_owner
ON users (company_id)
WHERE role = 'OWNER'
  AND is_active IS TRUE;

-- Promote the first active administrator on new companies.
CREATE FUNCTION db02_promote_first_admin()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF NEW.role = 'ADMIN'
       AND NEW.is_active IS TRUE
       AND NOT EXISTS (
           SELECT 1
           FROM users
           WHERE company_id = NEW.company_id
             AND role = 'OWNER'
             AND is_active IS TRUE
       )
    THEN
        NEW.role := 'OWNER';
    END IF;

    RETURN NEW;
END;
$$;

CREATE TRIGGER trg_db02_first_admin
BEFORE INSERT ON users
FOR EACH ROW
EXECUTE FUNCTION db02_promote_first_admin();

-- Prevent removing the last active owner.
-- Deferred to allow owner transfer within one transaction.
CREATE FUNCTION db02_protect_last_owner()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
    IF OLD.role = 'OWNER'
       AND OLD.is_active IS TRUE
       AND EXISTS (
           SELECT 1
           FROM companies
           WHERE id = OLD.company_id
       )
       AND NOT EXISTS (
           SELECT 1
           FROM users
           WHERE company_id = OLD.company_id
             AND role = 'OWNER'
             AND is_active IS TRUE
       )
    THEN
        RAISE EXCEPTION
            'Cannot remove the last active OWNER'
            USING ERRCODE = '23514';
    END IF;

    RETURN NULL;
END;
$$;

CREATE CONSTRAINT TRIGGER trg_db02_last_owner
AFTER UPDATE OR DELETE ON users
DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW
EXECUTE FUNCTION db02_protect_last_owner();


-- migrate:down

DROP TRIGGER IF EXISTS trg_db02_last_owner ON users;
DROP FUNCTION IF EXISTS db02_protect_last_owner();

DROP TRIGGER IF EXISTS trg_db02_first_admin ON users;
DROP FUNCTION IF EXISTS db02_promote_first_admin();

DROP INDEX IF EXISTS ux_users_one_active_owner;

ALTER TABLE users
DROP CONSTRAINT IF EXISTS ck_users_manager_limit;

ALTER TABLE users
DROP CONSTRAINT IF EXISTS ck_users_approval_limit;

ALTER TABLE users
DROP CONSTRAINT IF EXISTS ck_users_role;

UPDATE users
SET role = CASE
    WHEN role = 'OWNER' THEN 'ADMIN'
    WHEN role = 'MANAGER' THEN 'EMPLOYEE'
    ELSE role
END;

ALTER TABLE users
ADD CONSTRAINT ck_users_role
CHECK (role IN ('ADMIN', 'EMPLOYEE'));

ALTER TABLE users
DROP COLUMN IF EXISTS approval_limit;
