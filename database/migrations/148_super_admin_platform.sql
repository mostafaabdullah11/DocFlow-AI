-- migrate:up

DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'docflow_platform') THEN
    CREATE ROLE docflow_platform NOLOGIN NOBYPASSRLS;
  END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO docflow_platform;

-- Company lifecycle status for safe platform suspension and reactivation.
ALTER TABLE companies
  ADD COLUMN status TEXT NOT NULL DEFAULT 'ACTIVE'
    CHECK (status IN ('ACTIVE', 'SUSPENDED')),
  ADD COLUMN suspended_at TIMESTAMPTZ,
  ADD COLUMN suspended_by UUID,
  ADD COLUMN suspended_reason TEXT,
  ADD CONSTRAINT ck_companies_suspension_state CHECK (
    (status = 'ACTIVE' AND suspended_at IS NULL)
    OR (status = 'SUSPENDED' AND suspended_at IS NOT NULL)
  );

-- Separate platform-level identity table (never linked to a tenant company).
CREATE TABLE platform_users (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  email TEXT NOT NULL CHECK (btrim(email) <> '' AND position('@' IN email) > 1),
  full_name TEXT NOT NULL CHECK (char_length(btrim(full_name)) BETWEEN 2 AND 150),
  password_hash TEXT NOT NULL CHECK (btrim(password_hash) <> ''),
  role TEXT NOT NULL CHECK (role IN ('SUPER_ADMIN', 'PLATFORM_STAFF')),
  permissions TEXT[] NOT NULL DEFAULT '{}',
  is_active BOOLEAN NOT NULL DEFAULT TRUE,
  theme_preference TEXT NOT NULL DEFAULT 'SYSTEM'
    CHECK (theme_preference IN ('LIGHT', 'DARK', 'SYSTEM')),
  mfa_enabled BOOLEAN NOT NULL DEFAULT FALSE,
  mfa_secret_encrypted BYTEA,
  mfa_enrolled_at TIMESTAMPTZ,
  mfa_setup_expires_at TIMESTAMPTZ,
  mfa_last_step BIGINT NOT NULL DEFAULT -1 CHECK (mfa_last_step >= -1),
  must_change_password BOOLEAN NOT NULL DEFAULT FALSE,
  password_changed_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  failed_login_count INTEGER NOT NULL DEFAULT 0 CHECK (failed_login_count >= 0),
  locked_until TIMESTAMPTZ,
  last_login_at TIMESTAMPTZ,
  created_by UUID REFERENCES platform_users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  CONSTRAINT ck_platform_users_mfa_state CHECK (
    (NOT mfa_enabled)
    OR (mfa_secret_encrypted IS NOT NULL AND mfa_enrolled_at IS NOT NULL)
  ),
  CONSTRAINT ck_platform_users_permissions CHECK (
    permissions <@ ARRAY[
      'platform:overview:view',
      'platform:companies:view',
      'platform:companies:manage_status',
      'platform:users:view',
      'platform:finance:view',
      'platform:finance:manage',
      'platform:analytics:view',
      'platform:audit:view'
    ]::text[]
  )
);

CREATE UNIQUE INDEX ux_platform_users_email_lower
  ON platform_users (lower(btrim(email)));

-- Prevent duplicate bootstrap Super Admin accounts and privilege escalation.
CREATE UNIQUE INDEX ux_platform_single_super_admin
  ON platform_users ((role))
  WHERE role = 'SUPER_ADMIN';

CREATE FUNCTION docflow_platform_user_guard()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  NEW.email := lower(btrim(NEW.email));
  NEW.full_name := btrim(NEW.full_name);

  IF EXISTS (
    SELECT 1
    FROM public.users u
    WHERE lower(btrim(u.email)) = NEW.email
  ) THEN
    RAISE EXCEPTION 'Email address is already registered to a company account'
      USING ERRCODE = '23505';
  END IF;

  IF TG_OP = 'UPDATE' THEN
    IF OLD.role <> NEW.role THEN
      RAISE EXCEPTION 'Platform role cannot be changed after creation'
        USING ERRCODE = '23514';
    END IF;
    IF OLD.role = 'SUPER_ADMIN' AND NOT NEW.is_active THEN
      RAISE EXCEPTION 'The Super Admin account cannot be deactivated'
        USING ERRCODE = '23514';
    END IF;
    NEW.updated_at := clock_timestamp();
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_platform_user_guard
  BEFORE INSERT OR UPDATE ON platform_users
  FOR EACH ROW
  EXECUTE FUNCTION docflow_platform_user_guard();

CREATE FUNCTION docflow_tenant_email_platform_guard()
RETURNS TRIGGER
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
BEGIN
  IF EXISTS (
    SELECT 1
    FROM public.platform_users p
    WHERE lower(btrim(p.email)) = lower(btrim(NEW.email))
  ) THEN
    RAISE EXCEPTION 'Email address is reserved by a platform account'
      USING ERRCODE = '23505';
  END IF;
  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_users_platform_email_guard
  BEFORE INSERT OR UPDATE OF email ON users
  FOR EACH ROW
  EXECUTE FUNCTION docflow_tenant_email_platform_guard();

CREATE TABLE platform_sessions (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
  refresh_token_hash TEXT NOT NULL UNIQUE CHECK (btrim(refresh_token_hash) <> ''),
  previous_token_hash TEXT CHECK (
    previous_token_hash IS NULL
    OR (btrim(previous_token_hash) <> '' AND previous_token_hash <> refresh_token_hash)
  ),
  family_id UUID NOT NULL DEFAULT gen_random_uuid(),
  csrf_token_hash TEXT,
  ip_address INET,
  user_agent TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  last_used_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  idle_expires_at TIMESTAMPTZ NOT NULL,
  absolute_expires_at TIMESTAMPTZ NOT NULL,
  revoked_at TIMESTAMPTZ,
  revoked_reason TEXT,
  CONSTRAINT ck_platform_sessions_expiration CHECK (
    idle_expires_at > created_at AND absolute_expires_at >= idle_expires_at
  ),
  CONSTRAINT ck_platform_sessions_revoked_at CHECK (
    revoked_at IS NULL OR revoked_at >= created_at
  )
);

CREATE INDEX ix_platform_sessions_user_active
  ON platform_sessions (user_id, idle_expires_at DESC)
  WHERE revoked_at IS NULL;

CREATE INDEX ix_platform_sessions_previous_hash
  ON platform_sessions (previous_token_hash)
  WHERE previous_token_hash IS NOT NULL;

CREATE TABLE platform_mfa_challenges (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
  token_hash TEXT NOT NULL UNIQUE CHECK (token_hash ~ '^[0-9a-f]{64}$'),
  purpose TEXT NOT NULL CHECK (purpose IN ('LOGIN', 'ENROLL')),
  pending_secret_encrypted BYTEA,
  account_role TEXT NOT NULL CHECK (account_role IN ('SUPER_ADMIN', 'PLATFORM_STAFF')),
  account_email TEXT NOT NULL CHECK (btrim(account_email) <> ''),
  ip_address INET,
  user_agent TEXT,
  attempts INTEGER NOT NULL DEFAULT 0 CHECK (attempts BETWEEN 0 AND 10),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  expires_at TIMESTAMPTZ NOT NULL,
  consumed_at TIMESTAMPTZ,
  CONSTRAINT ck_platform_mfa_pending_secret CHECK (
    (purpose = 'ENROLL') OR (pending_secret_encrypted IS NULL)
  )
);

CREATE TABLE platform_recovery_codes (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id UUID NOT NULL REFERENCES platform_users(id) ON DELETE CASCADE,
  code_hash TEXT NOT NULL CHECK (code_hash ~ '^[0-9a-f]{64}$'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  used_at TIMESTAMPTZ,
  UNIQUE (user_id, code_hash)
);

CREATE TABLE platform_user_avatars (
  user_id UUID PRIMARY KEY REFERENCES platform_users(id) ON DELETE CASCADE,
  image_data BYTEA NOT NULL CHECK (octet_length(image_data) BETWEEN 1 AND 5242880),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp()
);

CREATE TABLE platform_audit_logs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  seq BIGSERIAL NOT NULL UNIQUE,
  actor_user_id UUID REFERENCES platform_users(id),
  actor_email TEXT,
  actor_role TEXT CHECK (
    actor_role IS NULL
    OR actor_role IN ('SUPER_ADMIN', 'PLATFORM_STAFF', 'SYSTEM')
  ),
  action TEXT NOT NULL CHECK (btrim(action) <> ''),
  category TEXT NOT NULL DEFAULT 'OTHER' CHECK (
    category IN (
      'SECURITY',
      'COMPANIES',
      'MONITORING',
      'BILLING',
      'SETTINGS',
      'TEAM',
      'OTHER'
    )
  ),
  target_type TEXT NOT NULL CHECK (btrim(target_type) <> ''),
  target_id TEXT,
  target_label TEXT,
  outcome TEXT NOT NULL DEFAULT 'SUCCESS'
    CHECK (outcome IN ('SUCCESS', 'DENIED', 'FAILED')),
  ip_address INET,
  user_agent TEXT,
  request_id TEXT,
  details JSONB NOT NULL DEFAULT '{}'::jsonb
    CHECK (jsonb_typeof(details) = 'object'),
  created_at TIMESTAMPTZ NOT NULL DEFAULT clock_timestamp(),
  prev_hash TEXT NOT NULL,
  row_hash TEXT NOT NULL
);

CREATE INDEX ix_platform_audit_logs_created
  ON platform_audit_logs (created_at DESC, seq DESC);

CREATE INDEX ix_platform_audit_logs_category
  ON platform_audit_logs (category, created_at DESC);

CREATE FUNCTION docflow_platform_audit_chain()
RETURNS TRIGGER
LANGUAGE plpgsql
SET search_path = pg_catalog, public
AS $$
DECLARE
  v_prev TEXT;
  v_payload TEXT;
BEGIN
  PERFORM pg_advisory_xact_lock(9481201, 1);

  SELECT a.row_hash
    INTO v_prev
    FROM public.platform_audit_logs a
   ORDER BY a.seq DESC
   LIMIT 1;

  IF v_prev IS NULL THEN
    v_prev := repeat('0', 64);
  END IF;

  IF NEW.id IS NULL THEN
    NEW.id := gen_random_uuid();
  END IF;
  IF NEW.created_at IS NULL THEN
    NEW.created_at := clock_timestamp();
  END IF;
  IF NEW.details IS NULL THEN
    NEW.details := '{}'::jsonb;
  END IF;

  NEW.prev_hash := v_prev;
  v_payload := concat_ws(
    '|',
    NEW.prev_hash,
    NEW.id::text,
    COALESCE(NEW.actor_user_id::text, ''),
    COALESCE(NEW.actor_role, ''),
    NEW.action,
    NEW.category,
    NEW.target_type,
    COALESCE(NEW.target_id, ''),
    NEW.outcome,
    to_char(NEW.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
    NEW.details::text
  );
  NEW.row_hash := encode(digest(v_payload, 'sha256'), 'hex');
  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_platform_audit_chain
  BEFORE INSERT ON platform_audit_logs
  FOR EACH ROW
  EXECUTE FUNCTION docflow_platform_audit_chain();

CREATE FUNCTION docflow_platform_audit_immutable()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'platform_audit_logs is append-only'
    USING ERRCODE = '23514';
END;
$$;

CREATE TRIGGER trg_platform_audit_immutable
  BEFORE UPDATE OR DELETE ON platform_audit_logs
  FOR EACH ROW
  EXECUTE FUNCTION docflow_platform_audit_immutable();

CREATE FUNCTION verify_platform_audit_chain()
RETURNS TABLE(is_valid BOOLEAN, broken_at_id UUID, checked_rows BIGINT)
LANGUAGE plpgsql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  rec RECORD;
  expected_prev TEXT := repeat('0', 64);
  expected_hash TEXT;
  total BIGINT := 0;
BEGIN
  FOR rec IN
    SELECT *
      FROM public.platform_audit_logs
     ORDER BY seq ASC
  LOOP
    total := total + 1;
    expected_hash := encode(
      digest(
        concat_ws(
          '|',
          expected_prev,
          rec.id::text,
          COALESCE(rec.actor_user_id::text, ''),
          COALESCE(rec.actor_role, ''),
          rec.action,
          rec.category,
          rec.target_type,
          COALESCE(rec.target_id, ''),
          rec.outcome,
          to_char(rec.created_at AT TIME ZONE 'UTC', 'YYYY-MM-DD"T"HH24:MI:SS.US"Z"'),
          rec.details::text
        ),
        'sha256'
      ),
      'hex'
    );
    IF rec.prev_hash <> expected_prev OR rec.row_hash <> expected_hash THEN
      RETURN QUERY SELECT FALSE, rec.id, total;
      RETURN;
    END IF;
    expected_prev := rec.row_hash;
  END LOOP;

  RETURN QUERY SELECT TRUE, NULL::UUID, total;
END;
$$;

CREATE TABLE platform_settings (
  id BOOLEAN PRIMARY KEY DEFAULT TRUE CHECK (id),
  platform_name TEXT NOT NULL DEFAULT 'DocFlow AI'
    CHECK (char_length(btrim(platform_name)) BETWEEN 2 AND 120),
  support_email TEXT NOT NULL DEFAULT 'support@docflow.local'
    CHECK (position('@' IN support_email) > 1),
  allow_public_registration BOOLEAN NOT NULL DEFAULT TRUE,
  default_trial_plan TEXT NOT NULL DEFAULT 'Enterprise'
    CHECK (char_length(btrim(default_trial_plan)) BETWEEN 2 AND 60),
  audit_retention_days INTEGER NOT NULL DEFAULT 365
    CHECK (audit_retention_days BETWEEN 30 AND 3650),
  session_idle_minutes INTEGER NOT NULL DEFAULT 30
    CHECK (session_idle_minutes BETWEEN 5 AND 1440),
  updated_by UUID REFERENCES platform_users(id),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO platform_settings (id) VALUES (TRUE);

CREATE TABLE platform_billing_records (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  billed_company_id UUID NOT NULL REFERENCES companies(id) ON DELETE RESTRICT,
  billing_month CHAR(7) NOT NULL
    CHECK (billing_month ~ '^[0-9]{4}-(0[1-9]|1[0-2])$'),
  plan_name TEXT NOT NULL DEFAULT 'Enterprise'
    CHECK (char_length(btrim(plan_name)) BETWEEN 2 AND 80),
  currency VARCHAR(3) NOT NULL DEFAULT 'USD'
    CHECK (currency ~ '^[A-Z]{3}$'),
  billed_amount NUMERIC(14, 2) NOT NULL CHECK (billed_amount >= 0),
  collected_amount NUMERIC(14, 2) NOT NULL
    CHECK (collected_amount >= 0 AND collected_amount <= billed_amount),
  allocated_cost NUMERIC(14, 2) NOT NULL DEFAULT 0 CHECK (allocated_cost >= 0),
  payment_status TEXT NOT NULL GENERATED ALWAYS AS (
    CASE
      WHEN billed_amount = 0 THEN 'WAIVED'
      WHEN collected_amount >= billed_amount THEN 'PAID'
      WHEN collected_amount > 0 THEN 'PARTIAL'
      ELSE 'OUTSTANDING'
    END
  ) STORED,
  notes TEXT,
  recorded_by UUID REFERENCES platform_users(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (billed_company_id, billing_month, currency)
);

CREATE INDEX ix_platform_billing_month
  ON platform_billing_records (billing_month DESC, billed_company_id);

-- Pre-auth lookup functions (minimal columns, owned by docflow_owner).
CREATE FUNCTION auth_find_platform_user_by_email(p_email TEXT)
RETURNS TABLE(
  id UUID,
  email TEXT,
  full_name TEXT,
  role TEXT,
  permissions TEXT[],
  password_hash TEXT,
  is_active BOOLEAN,
  locked_until TIMESTAMPTZ,
  mfa_enabled BOOLEAN,
  must_change_password BOOLEAN
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT p.id,
         p.email,
         p.full_name,
         p.role,
         p.permissions,
         p.password_hash,
         p.is_active,
         p.locked_until,
         p.mfa_enabled,
         p.must_change_password
    FROM public.platform_users p
   WHERE lower(btrim(p.email)) = lower(btrim(p_email))
   LIMIT 1;
$$;

CREATE FUNCTION auth_company_is_active(p_company_id UUID)
RETURNS BOOLEAN
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT COALESCE(
    (
      SELECT c.status = 'ACTIVE' AND NOT COALESCE(c.registration_pending, FALSE)
        FROM public.companies c
       WHERE c.id = p_company_id
    ),
    FALSE
  );
$$;

-- Narrowly-scoped aggregate & administrative platform functions (zero private tenant content).
CREATE FUNCTION platform_list_companies()
RETURNS TABLE(
  company_id UUID,
  name TEXT,
  status TEXT,
  registration_pending BOOLEAN,
  suspended_at TIMESTAMPTZ,
  suspended_reason TEXT,
  created_at TIMESTAMPTZ,
  owner_name TEXT,
  owner_email TEXT,
  total_users BIGINT,
  active_users BIGINT,
  total_documents BIGINT,
  approved_documents BIGINT,
  pending_review_documents BIGINT,
  failed_documents BIGINT,
  processing_documents BIGINT,
  extraction_success_runs BIGINT,
  extraction_partial_runs BIGINT,
  extraction_failed_runs BIGINT,
  last_activity_at TIMESTAMPTZ
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT c.id AS company_id,
         c.name,
         c.status,
         COALESCE(c.registration_pending, FALSE) AS registration_pending,
         c.suspended_at,
         c.suspended_reason,
         c.created_at,
         ow.full_name AS owner_name,
         ow.email AS owner_email,
         COALESCE(uc.total_users, 0) AS total_users,
         COALESCE(uc.active_users, 0) AS active_users,
         COALESCE(dc.total_documents, 0) AS total_documents,
         COALESCE(dc.approved_documents, 0) AS approved_documents,
         COALESCE(dc.pending_review_documents, 0) AS pending_review_documents,
         COALESCE(dc.failed_documents, 0) AS failed_documents,
         COALESCE(dc.processing_documents, 0) AS processing_documents,
         COALESCE(ec.success_runs, 0) AS extraction_success_runs,
         COALESCE(ec.partial_runs, 0) AS extraction_partial_runs,
         COALESCE(ec.failed_runs, 0) AS extraction_failed_runs,
         GREATEST(c.created_at, dc.last_doc_at, uc.last_user_at) AS last_activity_at
    FROM public.companies c
    LEFT JOIN LATERAL (
      SELECT u.full_name, u.email
        FROM public.users u
       WHERE u.company_id = c.id
         AND u.role = 'OWNER'
       ORDER BY u.is_active DESC, u.created_at ASC
       LIMIT 1
    ) ow ON TRUE
    LEFT JOIN LATERAL (
      SELECT count(*) AS total_users,
             count(*) FILTER (WHERE u.is_active AND NOT COALESCE(u.registration_pending, FALSE)) AS active_users,
             max(COALESCE(u.last_login_at, u.created_at)) AS last_user_at
        FROM public.users u
       WHERE u.company_id = c.id
    ) uc ON TRUE
    LEFT JOIN LATERAL (
      SELECT count(*) AS total_documents,
             count(*) FILTER (WHERE d.status = 'APPROVED') AS approved_documents,
             count(*) FILTER (WHERE d.status IN ('PENDING_REVIEW', 'REVIEWED')) AS pending_review_documents,
             count(*) FILTER (WHERE d.status = 'FAILED') AS failed_documents,
             count(*) FILTER (WHERE d.status IN ('UPLOADED', 'PROCESSING')) AS processing_documents,
             max(d.updated_at) AS last_doc_at
        FROM public.documents d
       WHERE d.company_id = c.id
    ) dc ON TRUE
    LEFT JOIN LATERAL (
      SELECT count(*) FILTER (WHERE r.outcome = 'SUCCESS') AS success_runs,
             count(*) FILTER (WHERE r.outcome = 'PARTIAL') AS partial_runs,
             count(*) FILTER (WHERE r.outcome = 'FAILED') AS failed_runs
        FROM public.extraction_runs r
       WHERE r.company_id = c.id
    ) ec ON TRUE
   WHERE NOT COALESCE(c.registration_pending, FALSE)
   ORDER BY c.created_at DESC, c.id;
$$;

CREATE FUNCTION platform_list_company_users(p_company_id UUID DEFAULT NULL)
RETURNS TABLE(
  user_id UUID,
  company_id UUID,
  company_name TEXT,
  company_status TEXT,
  full_name TEXT,
  email TEXT,
  role TEXT,
  is_active BOOLEAN,
  mfa_enabled BOOLEAN,
  registration_pending BOOLEAN,
  created_at TIMESTAMPTZ,
  last_login_at TIMESTAMPTZ
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT u.id AS user_id,
         u.company_id,
         c.name AS company_name,
         c.status AS company_status,
         u.full_name,
         u.email,
         u.role,
         u.is_active,
         u.mfa_enabled,
         COALESCE(u.registration_pending, FALSE) AS registration_pending,
         u.created_at,
         u.last_login_at
    FROM public.users u
    JOIN public.companies c ON c.id = u.company_id
   WHERE NOT COALESCE(c.registration_pending, FALSE)
     AND NOT COALESCE(u.registration_pending, FALSE)
     AND (p_company_id IS NULL OR u.company_id = p_company_id)
   ORDER BY u.created_at DESC, u.id;
$$;

CREATE FUNCTION platform_set_company_status(
  p_company_id UUID,
  p_status TEXT,
  p_actor_id UUID,
  p_reason TEXT DEFAULT NULL
)
RETURNS TABLE(
  company_id UUID,
  name TEXT,
  previous_status TEXT,
  new_status TEXT,
  suspended_at TIMESTAMPTZ,
  revoked_sessions BIGINT
)
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
DECLARE
  v_prev TEXT;
  v_name TEXT;
  v_suspended_at TIMESTAMPTZ;
  v_revoked BIGINT := 0;
BEGIN
  IF p_status NOT IN ('ACTIVE', 'SUSPENDED') THEN
    RAISE EXCEPTION 'Invalid company status %', p_status
      USING ERRCODE = '23514';
  END IF;

  SELECT c.status, c.name
    INTO v_prev, v_name
    FROM public.companies c
   WHERE c.id = p_company_id
     AND NOT COALESCE(c.registration_pending, FALSE)
     FOR UPDATE;

  IF NOT FOUND THEN
    RAISE EXCEPTION 'Company not found'
      USING ERRCODE = 'P0002';
  END IF;

  IF p_status = 'SUSPENDED' THEN
    v_suspended_at := clock_timestamp();
    UPDATE public.companies
       SET status = 'SUSPENDED',
           suspended_at = v_suspended_at,
           suspended_by = p_actor_id,
           suspended_reason = NULLIF(btrim(COALESCE(p_reason, '')), '')
     WHERE id = p_company_id;

    UPDATE public.user_sessions
       SET revoked_at = GREATEST(clock_timestamp(), created_at),
           revoked_reason = 'company_suspended'
     WHERE user_sessions.company_id = p_company_id
       AND revoked_at IS NULL;
    GET DIAGNOSTICS v_revoked = ROW_COUNT;
  ELSE
    v_suspended_at := NULL;
    UPDATE public.companies
       SET status = 'ACTIVE',
           suspended_at = NULL,
           suspended_by = NULL,
           suspended_reason = NULL
     WHERE id = p_company_id;
  END IF;

  RETURN QUERY
    SELECT p_company_id, v_name, v_prev, p_status, v_suspended_at, v_revoked;
END;
$$;

CREATE FUNCTION platform_usage_monthly_stats(p_company_id UUID DEFAULT NULL)
RETURNS TABLE(
  month_key TEXT,
  company_id UUID,
  company_name TEXT,
  uploaded_documents BIGINT,
  approved_documents BIGINT,
  rejected_documents BIGINT,
  failed_documents BIGINT,
  ai_success_runs BIGINT,
  ai_partial_runs BIGINT,
  ai_failed_runs BIGINT
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  WITH doc_months AS (
    SELECT to_char(d.created_at AT TIME ZONE 'UTC', 'YYYY-MM') AS month_key,
           d.company_id,
           count(*) AS uploaded_documents,
           count(*) FILTER (WHERE d.status = 'APPROVED') AS approved_documents,
           count(*) FILTER (WHERE d.status = 'REJECTED') AS rejected_documents,
           count(*) FILTER (WHERE d.status = 'FAILED') AS failed_documents
      FROM public.documents d
     WHERE (p_company_id IS NULL OR d.company_id = p_company_id)
     GROUP BY 1, 2
  ),
  run_months AS (
    SELECT to_char(r.created_at AT TIME ZONE 'UTC', 'YYYY-MM') AS month_key,
           r.company_id,
           count(*) FILTER (WHERE r.outcome = 'SUCCESS') AS ai_success_runs,
           count(*) FILTER (WHERE r.outcome = 'PARTIAL') AS ai_partial_runs,
           count(*) FILTER (WHERE r.outcome = 'FAILED') AS ai_failed_runs
      FROM public.extraction_runs r
     WHERE (p_company_id IS NULL OR r.company_id = p_company_id)
     GROUP BY 1, 2
  ),
  keys AS (
    SELECT month_key, company_id FROM doc_months
    UNION
    SELECT month_key, company_id FROM run_months
  )
  SELECT k.month_key,
         k.company_id,
         c.name AS company_name,
         COALESCE(dm.uploaded_documents, 0),
         COALESCE(dm.approved_documents, 0),
         COALESCE(dm.rejected_documents, 0),
         COALESCE(dm.failed_documents, 0),
         COALESCE(rm.ai_success_runs, 0),
         COALESCE(rm.ai_partial_runs, 0),
         COALESCE(rm.ai_failed_runs, 0)
    FROM keys k
    JOIN public.companies c ON c.id = k.company_id
    LEFT JOIN doc_months dm
      ON dm.month_key = k.month_key AND dm.company_id = k.company_id
    LEFT JOIN run_months rm
      ON rm.month_key = k.month_key AND rm.company_id = k.company_id
   WHERE NOT COALESCE(c.registration_pending, FALSE)
   ORDER BY k.month_key ASC, c.name ASC;
$$;

CREATE FUNCTION platform_ai_method_stats(p_company_id UUID DEFAULT NULL)
RETURNS TABLE(
  method TEXT,
  field_count BIGINT,
  avg_confidence NUMERIC(6, 4)
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT f.method,
         count(*) AS field_count,
         COALESCE(round(avg(f.confidence), 4), 0)::numeric(6, 4) AS avg_confidence
    FROM public.extraction_field_results f
    JOIN public.companies c ON c.id = f.company_id
   WHERE NOT COALESCE(c.registration_pending, FALSE)
     AND (p_company_id IS NULL OR f.company_id = p_company_id)
   GROUP BY f.method
   ORDER BY count(*) DESC, f.method ASC;
$$;

CREATE FUNCTION platform_operational_health()
RETURNS TABLE(
  queued_jobs BIGINT,
  running_jobs BIGINT,
  succeeded_jobs BIGINT,
  failed_jobs BIGINT,
  dead_jobs BIGINT,
  oldest_queued_seconds DOUBLE PRECISION,
  active_tenant_sessions BIGINT,
  active_platform_sessions BIGINT,
  failed_logins_1h BIGINT,
  locked_tenant_accounts BIGINT,
  locked_platform_accounts BIGINT
)
LANGUAGE SQL
STABLE
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $$
  SELECT (SELECT count(*) FROM public.processing_jobs WHERE status = 'QUEUED'),
         (SELECT count(*) FROM public.processing_jobs WHERE status = 'RUNNING'),
         (SELECT count(*) FROM public.processing_jobs WHERE status = 'SUCCEEDED'),
         (SELECT count(*) FROM public.processing_jobs WHERE status = 'FAILED'),
         (SELECT count(*) FROM public.processing_jobs WHERE status = 'DEAD'),
         COALESCE(
           (
             SELECT extract(epoch FROM now() - min(created_at))::double precision
               FROM public.processing_jobs
              WHERE status IN ('QUEUED', 'RUNNING')
           ),
           0::double precision
         ),
         (
           SELECT count(*)
             FROM public.user_sessions
            WHERE revoked_at IS NULL
              AND idle_expires_at > now()
              AND absolute_expires_at > now()
         ),
         (
           SELECT count(*)
             FROM public.platform_sessions
            WHERE revoked_at IS NULL
              AND idle_expires_at > now()
              AND absolute_expires_at > now()
         ),
         (SELECT count(*) FROM public.login_attempts WHERE NOT succeeded AND attempted_at >= now() - interval '1 hour'),
         (SELECT count(*) FROM public.users WHERE locked_until > now()),
         (SELECT count(*) FROM public.platform_users WHERE locked_until > now());
$$;

-- Transfer ownership to docflow_owner and isolate privileges strictly.
ALTER TABLE platform_users OWNER TO docflow_owner;
ALTER TABLE platform_sessions OWNER TO docflow_owner;
ALTER TABLE platform_mfa_challenges OWNER TO docflow_owner;
ALTER TABLE platform_recovery_codes OWNER TO docflow_owner;
ALTER TABLE platform_user_avatars OWNER TO docflow_owner;
ALTER TABLE platform_audit_logs OWNER TO docflow_owner;
ALTER SEQUENCE platform_audit_logs_seq_seq OWNER TO docflow_owner;
ALTER TABLE platform_settings OWNER TO docflow_owner;
ALTER TABLE platform_billing_records OWNER TO docflow_owner;

ALTER FUNCTION docflow_platform_user_guard() OWNER TO docflow_owner;
ALTER FUNCTION docflow_tenant_email_platform_guard() OWNER TO docflow_owner;
ALTER FUNCTION docflow_platform_audit_chain() OWNER TO docflow_owner;
ALTER FUNCTION docflow_platform_audit_immutable() OWNER TO docflow_owner;
ALTER FUNCTION verify_platform_audit_chain() OWNER TO docflow_owner;
ALTER FUNCTION auth_find_platform_user_by_email(TEXT) OWNER TO docflow_owner;
ALTER FUNCTION auth_company_is_active(UUID) OWNER TO docflow_owner;
ALTER FUNCTION platform_list_companies() OWNER TO docflow_owner;
ALTER FUNCTION platform_list_company_users(UUID) OWNER TO docflow_owner;
ALTER FUNCTION platform_set_company_status(UUID, TEXT, UUID, TEXT) OWNER TO docflow_owner;
ALTER FUNCTION platform_usage_monthly_stats(UUID) OWNER TO docflow_owner;
ALTER FUNCTION platform_ai_method_stats(UUID) OWNER TO docflow_owner;
ALTER FUNCTION platform_operational_health() OWNER TO docflow_owner;

REVOKE ALL ON platform_users FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_sessions FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_mfa_challenges FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_recovery_codes FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_user_avatars FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_audit_logs FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON SEQUENCE platform_audit_logs_seq_seq FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_settings FROM PUBLIC, docflow_app, docflow_readonly;
REVOKE ALL ON platform_billing_records FROM PUBLIC, docflow_app, docflow_readonly;

REVOKE ALL ON FUNCTION docflow_platform_user_guard() FROM PUBLIC;
REVOKE ALL ON FUNCTION docflow_tenant_email_platform_guard() FROM PUBLIC;
REVOKE ALL ON FUNCTION docflow_platform_audit_chain() FROM PUBLIC;
REVOKE ALL ON FUNCTION docflow_platform_audit_immutable() FROM PUBLIC;
REVOKE ALL ON FUNCTION verify_platform_audit_chain() FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_find_platform_user_by_email(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_company_is_active(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_list_companies() FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_list_company_users(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_set_company_status(UUID, TEXT, UUID, TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_usage_monthly_stats(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_ai_method_stats(UUID) FROM PUBLIC;
REVOKE ALL ON FUNCTION platform_operational_health() FROM PUBLIC;

GRANT SELECT, INSERT, UPDATE ON platform_users TO docflow_platform;
GRANT SELECT, INSERT, UPDATE ON platform_sessions TO docflow_platform;
GRANT SELECT, INSERT, UPDATE ON platform_mfa_challenges TO docflow_platform;
GRANT SELECT, INSERT, UPDATE, DELETE ON platform_recovery_codes TO docflow_platform;
GRANT SELECT, INSERT, UPDATE, DELETE ON platform_user_avatars TO docflow_platform;
GRANT SELECT, INSERT ON platform_audit_logs TO docflow_platform;
GRANT USAGE, SELECT ON SEQUENCE platform_audit_logs_seq_seq TO docflow_platform;
GRANT SELECT, UPDATE ON platform_settings TO docflow_platform;
GRANT SELECT, INSERT, UPDATE ON platform_billing_records TO docflow_platform;

GRANT EXECUTE ON FUNCTION auth_find_platform_user_by_email(TEXT) TO docflow_app, docflow_platform;
GRANT EXECUTE ON FUNCTION auth_company_is_active(UUID) TO docflow_app, docflow_platform;
GRANT EXECUTE ON FUNCTION verify_platform_audit_chain() TO docflow_platform;
GRANT EXECUTE ON FUNCTION platform_list_companies() TO docflow_platform;
GRANT EXECUTE ON FUNCTION platform_list_company_users(UUID) TO docflow_platform;
GRANT EXECUTE ON FUNCTION platform_set_company_status(UUID, TEXT, UUID, TEXT) TO docflow_platform;
GRANT EXECUTE ON FUNCTION platform_usage_monthly_stats(UUID) TO docflow_platform;
GRANT EXECUTE ON FUNCTION platform_ai_method_stats(UUID) TO docflow_platform;
GRANT EXECUTE ON FUNCTION platform_operational_health() TO docflow_platform;
GRANT EXECUTE ON FUNCTION login_attempts_record(TEXT, INET, BOOLEAN) TO docflow_platform;
GRANT EXECUTE ON FUNCTION login_attempts_recent(TEXT, TIMESTAMPTZ) TO docflow_platform;
GRANT EXECUTE ON FUNCTION auth_ip_attempts_recent(INET, TIMESTAMPTZ) TO docflow_platform;

-- migrate:down

REVOKE EXECUTE ON FUNCTION login_attempts_record(TEXT, INET, BOOLEAN) FROM docflow_platform;
REVOKE EXECUTE ON FUNCTION login_attempts_recent(TEXT, TIMESTAMPTZ) FROM docflow_platform;
REVOKE EXECUTE ON FUNCTION auth_ip_attempts_recent(INET, TIMESTAMPTZ) FROM docflow_platform;

DROP FUNCTION platform_operational_health();
DROP FUNCTION platform_ai_method_stats(UUID);
DROP FUNCTION platform_usage_monthly_stats(UUID);
DROP FUNCTION platform_set_company_status(UUID, TEXT, UUID, TEXT);
DROP FUNCTION platform_list_company_users(UUID);
DROP FUNCTION platform_list_companies();
DROP FUNCTION auth_company_is_active(UUID);
DROP FUNCTION auth_find_platform_user_by_email(TEXT);
DROP FUNCTION verify_platform_audit_chain();

DROP TABLE platform_billing_records;
DROP TABLE platform_settings;
DROP TRIGGER trg_platform_audit_immutable ON platform_audit_logs;
DROP FUNCTION docflow_platform_audit_immutable();
DROP TRIGGER trg_platform_audit_chain ON platform_audit_logs;
DROP FUNCTION docflow_platform_audit_chain();
DROP TABLE platform_audit_logs;
DROP TABLE platform_user_avatars;
DROP TABLE platform_recovery_codes;
DROP TABLE platform_mfa_challenges;
DROP TABLE platform_sessions;

DROP TRIGGER trg_users_platform_email_guard ON users;
DROP FUNCTION docflow_tenant_email_platform_guard();
DROP TRIGGER trg_platform_user_guard ON platform_users;
DROP FUNCTION docflow_platform_user_guard();
DROP TABLE platform_users;

ALTER TABLE companies
  DROP CONSTRAINT ck_companies_suspension_state,
  DROP COLUMN suspended_reason,
  DROP COLUMN suspended_by,
  DROP COLUMN suspended_at,
  DROP COLUMN status;

REVOKE USAGE ON SCHEMA public FROM docflow_platform;
