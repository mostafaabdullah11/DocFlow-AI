-- migrate:up
ALTER TABLE users ADD COLUMN removed_at TIMESTAMPTZ;
ALTER TABLE users ADD CONSTRAINT ck_removed_user_inactive CHECK (removed_at IS NULL OR NOT is_active);
ALTER TABLE auth_mfa_challenges ADD COLUMN account_email TEXT;
ALTER TABLE platform_users DROP CONSTRAINT ck_platform_users_permissions;
ALTER TABLE platform_users ADD CONSTRAINT ck_platform_users_permissions CHECK (
  permissions <@ ARRAY['platform:overview:view', 'platform:companies:view',
  'platform:companies:manage_status', 'platform:users:view', 'platform:users:activity',
  'platform:users:manage', 'platform:finance:view', 'platform:finance:manage',
  'platform:analytics:view', 'platform:audit:view']::TEXT[]
);

CREATE FUNCTION docflow_guard_removed_user() RETURNS trigger
LANGUAGE plpgsql SET search_path = pg_catalog AS $$
BEGIN
  IF OLD.removed_at IS NOT NULL AND NEW.removed_at IS DISTINCT FROM OLD.removed_at THEN
    RAISE EXCEPTION 'Removed accounts cannot be restored' USING ERRCODE = '23514';
  END IF;
  RETURN NEW;
END;
$$;
CREATE TRIGGER trg_guard_removed_user BEFORE UPDATE OF removed_at ON users
FOR EACH ROW EXECUTE FUNCTION docflow_guard_removed_user();

CREATE OR REPLACE FUNCTION platform_list_company_users(p_company_id UUID DEFAULT NULL)
RETURNS TABLE(user_id UUID, company_id UUID, company_name TEXT, company_status TEXT,
  full_name TEXT, email TEXT, role TEXT, is_active BOOLEAN, mfa_enabled BOOLEAN,
  registration_pending BOOLEAN, created_at TIMESTAMPTZ, last_login_at TIMESTAMPTZ)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT u.id, u.company_id, c.name, c.status, u.full_name, u.email, u.role,
         u.is_active, u.mfa_enabled, u.registration_pending OR c.registration_pending,
         u.created_at, u.last_login_at
    FROM public.users u JOIN public.companies c ON c.id = u.company_id
   WHERE u.removed_at IS NULL AND (p_company_id IS NULL OR u.company_id = p_company_id)
   ORDER BY u.created_at DESC, u.id;
$$;

CREATE FUNCTION platform_company_user_activity(p_user UUID)
RETURNS TABLE(source TEXT, action TEXT, outcome TEXT, occurred_at TIMESTAMPTZ)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT history.source, history.action, history.outcome, history.occurred_at
  FROM public.users u
  CROSS JOIN LATERAL (
    (SELECT 'LOGIN'::TEXT, 'auth.session_created'::TEXT, 'SUCCESS'::TEXT, s.created_at
       FROM public.user_sessions s WHERE s.company_id = u.company_id AND s.user_id = u.id
       ORDER BY s.created_at DESC LIMIT 20)
    UNION ALL
    (SELECT 'ACCOUNT'::TEXT, a.action, a.outcome, a.created_at
       FROM public.audit_logs a WHERE a.company_id = u.company_id
         AND a.entity_type = 'user' AND a.entity_id = u.id
         AND (a.action LIKE 'auth.%' OR a.action LIKE 'user.%')
       ORDER BY a.created_at DESC LIMIT 20)
    UNION ALL
    (SELECT 'PLATFORM'::TEXT, a.action, a.outcome, a.created_at
       FROM public.platform_audit_logs a WHERE a.target_type = 'company_user'
         AND a.target_id = u.id::text ORDER BY a.created_at DESC LIMIT 20)
  ) AS history(source, action, outcome, occurred_at)
  WHERE u.id = p_user AND u.removed_at IS NULL
  ORDER BY history.occurred_at DESC LIMIT 30;
$$;

CREATE FUNCTION platform_change_company_user(p_user UUID, p_action TEXT)
RETURNS TABLE(result TEXT, company_id UUID, email TEXT, revoked_sessions BIGINT)
LANGUAGE plpgsql SECURITY DEFINER SET search_path = pg_catalog, public AS $$
DECLARE
  target public.users%ROWTYPE;
  company public.companies%ROWTYPE;
  revoked BIGINT := 0;
BEGIN
  IF p_action NOT IN ('activate', 'deactivate', 'revoke-sessions', 'remove') THEN
    RAISE EXCEPTION 'Unsupported user action' USING ERRCODE = '23514';
  END IF;
  SELECT c.* INTO company FROM public.companies c
    JOIN public.users u ON u.company_id = c.id AND u.id = p_user
    FOR UPDATE OF c;
  SELECT u.* INTO target FROM public.users u
    WHERE u.id = p_user AND u.company_id = company.id AND u.removed_at IS NULL
    FOR UPDATE;
  IF NOT FOUND THEN
    RETURN QUERY SELECT 'NOT_FOUND'::TEXT, NULL::UUID, NULL::TEXT, 0::BIGINT;
    RETURN;
  END IF;
  IF target.role = 'OWNER' AND p_action IN ('deactivate', 'remove') THEN
    RETURN QUERY SELECT 'OWNER_TRANSFER_REQUIRED'::TEXT, company.id, target.email, revoked;
    RETURN;
  END IF;
  IF p_action = 'activate' AND (company.registration_pending OR target.registration_pending OR company.status <> 'ACTIVE') THEN
    RETURN QUERY SELECT 'PENDING_OR_SUSPENDED'::TEXT, company.id, target.email, revoked;
    RETURN;
  END IF;
  IF p_action <> 'activate' THEN
    UPDATE public.user_sessions s SET revoked_at = GREATEST(clock_timestamp(), s.created_at),
      revoked_reason = 'platform_user_' || p_action
    WHERE s.company_id = company.id AND s.user_id = p_user AND s.revoked_at IS NULL;
    GET DIAGNOSTICS revoked = ROW_COUNT;
    UPDATE public.auth_mfa_challenges ch SET consumed_at = GREATEST(clock_timestamp(), ch.created_at),
      pending_secret_encrypted = NULL
    WHERE ch.company_id = company.id AND ch.user_id = p_user AND ch.consumed_at IS NULL;
    UPDATE public.auth_trusted_devices td SET revoked_at = clock_timestamp()
    WHERE td.company_id = company.id AND td.user_id = p_user AND td.revoked_at IS NULL;
  END IF;
  IF p_action <> 'revoke-sessions' THEN
    -- Run the owner invariant while this function still has company-table access.
    SET CONSTRAINTS public.trg_db02_last_owner IMMEDIATE;
    UPDATE public.users u SET is_active = (p_action = 'activate'),
      removed_at = CASE WHEN p_action = 'remove' THEN clock_timestamp() ELSE NULL END
    WHERE u.company_id = company.id AND u.id = p_user;
    SET CONSTRAINTS public.trg_db02_last_owner DEFERRED;
  END IF;
  RETURN QUERY SELECT 'SUCCESS'::TEXT, company.id, target.email, revoked;
END;
$$;

ALTER FUNCTION platform_company_user_activity(UUID) OWNER TO docflow_owner;
ALTER FUNCTION platform_change_company_user(UUID, TEXT) OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION platform_company_user_activity(UUID), platform_change_company_user(UUID, TEXT) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION platform_company_user_activity(UUID), platform_change_company_user(UUID, TEXT) TO docflow_platform;

CREATE TABLE platform_notification_reads (
    user_id UUID NOT NULL REFERENCES platform_users(id),
    audit_id UUID NOT NULL REFERENCES platform_audit_logs(id),
    read_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (user_id, audit_id)
);
ALTER TABLE platform_notification_reads OWNER TO docflow_owner;
REVOKE ALL ON platform_notification_reads FROM PUBLIC;
GRANT SELECT, INSERT ON platform_notification_reads TO docflow_platform;

-- migrate:down
DROP TABLE platform_notification_reads;
DROP FUNCTION platform_change_company_user(UUID, TEXT);
DROP FUNCTION platform_company_user_activity(UUID);
CREATE OR REPLACE FUNCTION platform_list_company_users(p_company_id UUID DEFAULT NULL)
RETURNS TABLE(user_id UUID, company_id UUID, company_name TEXT, company_status TEXT,
  full_name TEXT, email TEXT, role TEXT, is_active BOOLEAN, mfa_enabled BOOLEAN,
  registration_pending BOOLEAN, created_at TIMESTAMPTZ, last_login_at TIMESTAMPTZ)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path = pg_catalog, public AS $$
  SELECT u.id, u.company_id, c.name, c.status, u.full_name, u.email, u.role,
         u.is_active, u.mfa_enabled, u.registration_pending, u.created_at, u.last_login_at
    FROM public.users u JOIN public.companies c ON c.id = u.company_id
   WHERE NOT c.registration_pending AND NOT u.registration_pending
     AND (p_company_id IS NULL OR u.company_id = p_company_id)
   ORDER BY u.created_at DESC, u.id;
$$;
DROP TRIGGER trg_guard_removed_user ON users;
DROP FUNCTION docflow_guard_removed_user();
ALTER TABLE auth_mfa_challenges DROP COLUMN account_email;
ALTER TABLE users DROP COLUMN removed_at;
UPDATE platform_users SET permissions = array_remove(array_remove(
  permissions, 'platform:users:activity'), 'platform:users:manage');
ALTER TABLE platform_users DROP CONSTRAINT ck_platform_users_permissions;
ALTER TABLE platform_users ADD CONSTRAINT ck_platform_users_permissions CHECK (
  permissions <@ ARRAY['platform:overview:view', 'platform:companies:view',
  'platform:companies:manage_status', 'platform:users:view', 'platform:finance:view',
  'platform:finance:manage', 'platform:analytics:view', 'platform:audit:view']::TEXT[]
);
