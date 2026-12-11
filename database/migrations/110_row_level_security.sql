-- migrate:up

-- Administration: run migrations with a privileged migration account.
-- docflow_owner is NOLOGIN, and BYPASSRLS allows only audited SECURITY DEFINER
-- entry points to perform pre-tenant authentication/registration.
DO $$ BEGIN
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_owner') THEN
   CREATE ROLE docflow_owner NOLOGIN BYPASSRLS;
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_app') THEN
   CREATE ROLE docflow_app NOLOGIN NOBYPASSRLS;
 END IF;
 IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_readonly') THEN
   CREATE ROLE docflow_readonly NOLOGIN NOBYPASSRLS;
 END IF;
END $$;
-- Ensure the NOLOGIN owner can execute narrowly-scoped pre-tenant SECURITY DEFINER operations.
ALTER ROLE docflow_owner BYPASSRLS;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO docflow_app, docflow_readonly, docflow_owner;
GRANT CREATE ON SCHEMA public TO docflow_owner;

CREATE FUNCTION docflow_secure_tenant_table(p_table REGCLASS) RETURNS VOID
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE tbl TEXT := p_table::text;
    is_company BOOLEAN := p_table='public.companies'::regclass;
    column_name TEXT := CASE WHEN is_company THEN 'id' ELSE 'company_id' END;
BEGIN
    IF NOT is_company AND NOT EXISTS (
       SELECT 1 FROM pg_attribute WHERE attrelid=p_table AND attname='company_id' AND NOT attisdropped
    ) THEN
       RAISE EXCEPTION 'Table % has no company_id',p_table;
    END IF;
    EXECUTE format('ALTER TABLE %s ENABLE ROW LEVEL SECURITY',tbl);
    EXECUTE format('ALTER TABLE %s FORCE ROW LEVEL SECURITY',tbl);
    EXECUTE format('DROP POLICY IF EXISTS docflow_tenant_scope ON %s',tbl);
    EXECUTE format(
        'CREATE POLICY docflow_tenant_scope ON %s FOR ALL TO docflow_app,docflow_readonly '
        || 'USING (%I = NULLIF(current_setting(''app.company_id'', true), '''')::uuid) '
        || 'WITH CHECK (%I = NULLIF(current_setting(''app.company_id'', true), '''')::uuid)',
        tbl, column_name, column_name
    );
    EXECUTE format('ALTER TABLE %s OWNER TO docflow_owner',tbl);
    EXECUTE format('GRANT SELECT,INSERT,UPDATE,DELETE ON %s TO docflow_app',tbl);
    EXECUTE format('GRANT SELECT ON %s TO docflow_readonly',tbl);
    EXECUTE format('REVOKE TRUNCATE ON %s FROM docflow_app,docflow_readonly',tbl);
END;
$$;

DO $$
DECLARE t REGCLASS;
BEGIN
 FOR t IN SELECT c.oid::regclass FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND c.relkind IN ('r','p') AND
 (c.relname='companies' OR EXISTS (SELECT 1 FROM pg_attribute a
  WHERE a.attrelid=c.oid AND a.attname='company_id' AND NOT a.attisdropped))
 LOOP
  IF t='public.audit_logs'::regclass THEN
     PERFORM docflow_secure_tenant_table(t);
     REVOKE UPDATE,DELETE ON audit_logs FROM docflow_app;
  ELSE
     PERFORM docflow_secure_tenant_table(t);
  END IF;
 END LOOP;
END $$;

-- Login attempts do not contain a tenant id: accessible only through functions.
ALTER TABLE login_attempts OWNER TO docflow_owner;
REVOKE ALL ON login_attempts FROM PUBLIC,docflow_app,docflow_readonly;
REVOKE ALL ON FUNCTION login_attempts_purge_old() FROM PUBLIC;

-- Login before a tenant is known is a narrowly-scoped privileged operation.
CREATE FUNCTION auth_find_user_by_email(p_email TEXT)
RETURNS TABLE(id UUID,company_id UUID,role TEXT,password_hash TEXT,is_active BOOLEAN,
 locked_until TIMESTAMPTZ,mfa_enabled BOOLEAN,must_change_password BOOLEAN)
LANGUAGE SQL SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT u.id,u.company_id,u.role,u.password_hash,u.is_active,u.locked_until,
        u.mfa_enabled,u.must_change_password
 FROM public.users u WHERE lower(btrim(u.email))=lower(btrim(p_email)) LIMIT 1;
$$;

CREATE FUNCTION auth_register_company(p_name TEXT,p_email TEXT,p_full_name TEXT,p_password_hash TEXT)
RETURNS TABLE(company_id UUID,owner_id UUID)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF btrim(p_name)='' OR btrim(p_email)='' OR btrim(p_full_name)='' OR btrim(p_password_hash)='' THEN
  RAISE EXCEPTION 'Registration fields must be nonempty' USING ERRCODE='23514';
 END IF;
 INSERT INTO public.companies(name) VALUES(p_name) RETURNING id INTO company_id;
 INSERT INTO public.users(company_id,email,full_name,password_hash,role)
 VALUES(company_id,p_email,p_full_name,p_password_hash,'ADMIN') RETURNING id INTO owner_id;
 RETURN NEXT;
END;
$$;

CREATE FUNCTION jobs_claim_next(p_worker_id TEXT)
RETURNS TABLE(job_id UUID,company_id UUID,document_id UUID)
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
BEGIN
 IF btrim(p_worker_id)='' THEN RAISE EXCEPTION 'worker required'; END IF;
 RETURN QUERY WITH candidate AS (
 SELECT j.id FROM public.processing_jobs j
 WHERE j.company_id = NULLIF(current_setting('app.company_id',true),'')::uuid
 AND j.status='QUEUED' AND j.run_after<=now() AND j.attempts<j.max_attempts
 ORDER BY j.run_after,j.created_at FOR UPDATE SKIP LOCKED LIMIT 1
 )
 UPDATE public.processing_jobs j SET status='RUNNING', attempts=attempts+1,
 locked_by=p_worker_id,locked_at=now() FROM candidate c WHERE j.id=c.id
 RETURNING j.id,j.company_id,j.document_id;
END;
$$;

CREATE FUNCTION jobs_requeue_stuck(p_older_than INTERVAL) RETURNS BIGINT
LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE changed BIGINT;
BEGIN
 IF p_older_than <= INTERVAL '0 second' THEN RAISE EXCEPTION 'Positive interval required'; END IF;
 UPDATE public.processing_jobs j SET
   status=CASE WHEN attempts>=max_attempts THEN 'DEAD' ELSE 'QUEUED' END,
   locked_by=NULL,locked_at=NULL,run_after=now(),
   finished_at=CASE WHEN attempts>=max_attempts THEN now() ELSE NULL END
 WHERE j.company_id=NULLIF(current_setting('app.company_id',true),'')::uuid
   AND j.status='RUNNING' AND j.locked_at < now()-p_older_than;
 GET DIAGNOSTICS changed=ROW_COUNT;
 RETURN changed;
END;
$$;

CREATE FUNCTION login_attempts_record(p_email TEXT,p_ip INET,p_succeeded BOOLEAN)
RETURNS BIGINT LANGUAGE plpgsql SECURITY DEFINER SET search_path=pg_catalog,public AS $$
DECLARE result BIGINT;
BEGIN
 INSERT INTO public.login_attempts(email_normalized,ip_address,succeeded)
 VALUES(lower(btrim(p_email)),p_ip,p_succeeded) RETURNING id INTO result;
 RETURN result;
END;
$$;
CREATE FUNCTION login_attempts_recent(p_email TEXT,p_since TIMESTAMPTZ)
RETURNS BIGINT LANGUAGE SQL STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
 SELECT count(*) FROM public.login_attempts
 WHERE email_normalized=lower(btrim(p_email)) AND attempted_at>=p_since AND NOT succeeded;
$$;

-- This privileged migration-only helper retains the migration role as owner: later
-- migrations create tables under that role, then transfer ownership securely.
ALTER FUNCTION auth_find_user_by_email(TEXT) OWNER TO docflow_owner;
ALTER FUNCTION auth_register_company(TEXT,TEXT,TEXT,TEXT) OWNER TO docflow_owner;
ALTER FUNCTION jobs_claim_next(TEXT) OWNER TO docflow_owner;
ALTER FUNCTION jobs_requeue_stuck(INTERVAL) OWNER TO docflow_owner;
ALTER FUNCTION login_attempts_record(TEXT,INET,BOOLEAN) OWNER TO docflow_owner;
ALTER FUNCTION login_attempts_recent(TEXT,TIMESTAMPTZ) OWNER TO docflow_owner;

REVOKE ALL ON FUNCTION docflow_secure_tenant_table(REGCLASS) FROM PUBLIC,docflow_app,docflow_readonly;
REVOKE ALL ON FUNCTION auth_find_user_by_email(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION auth_register_company(TEXT,TEXT,TEXT,TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION jobs_claim_next(TEXT) FROM PUBLIC;
REVOKE ALL ON FUNCTION jobs_requeue_stuck(INTERVAL) FROM PUBLIC;
REVOKE ALL ON FUNCTION login_attempts_record(TEXT,INET,BOOLEAN) FROM PUBLIC;
REVOKE ALL ON FUNCTION login_attempts_recent(TEXT,TIMESTAMPTZ) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION auth_find_user_by_email(TEXT),
 auth_register_company(TEXT,TEXT,TEXT,TEXT),jobs_claim_next(TEXT),jobs_requeue_stuck(INTERVAL),
 login_attempts_record(TEXT,INET,BOOLEAN),login_attempts_recent(TEXT,TIMESTAMPTZ) TO docflow_app;
REVOKE UPDATE,DELETE ON audit_logs FROM docflow_app;
-- Grants on functions below can be revisited when M5 provisions worker-only login roles.

-- migrate:down

DROP FUNCTION login_attempts_recent(TEXT,TIMESTAMPTZ);
DROP FUNCTION login_attempts_record(TEXT,INET,BOOLEAN);
DROP FUNCTION jobs_requeue_stuck(INTERVAL);
DROP FUNCTION jobs_claim_next(TEXT);
DROP FUNCTION auth_register_company(TEXT,TEXT,TEXT,TEXT);
DROP FUNCTION auth_find_user_by_email(TEXT);
-- Revoke access granted by this migration before disabling the policies.
DO $$
DECLARE t REGCLASS;
BEGIN
 FOR t IN SELECT c.oid::regclass FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
 WHERE n.nspname='public' AND c.relkind IN ('r','p') AND
 (c.relname='companies' OR EXISTS (SELECT 1 FROM pg_attribute a
  WHERE a.attrelid=c.oid AND a.attname='company_id' AND NOT a.attisdropped))
 LOOP
  EXECUTE format('DROP POLICY IF EXISTS docflow_tenant_scope ON %s',t::text);
  EXECUTE format('ALTER TABLE %s DISABLE ROW LEVEL SECURITY',t::text);
  EXECUTE format('ALTER TABLE %s NO FORCE ROW LEVEL SECURITY',t::text);
  EXECUTE format('REVOKE ALL ON %s FROM docflow_app,docflow_readonly',t::text);
 END LOOP;
END $$;
DROP FUNCTION docflow_secure_tenant_table(REGCLASS);
-- Roles and ownership survive rollback: other migrations and connected logins may depend on them.
