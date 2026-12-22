-- migrate:up

-- OPS-02-D: system-wide processing-queue health for Prometheus (postgres-exporter).
-- processing_jobs has FORCE ROW LEVEL SECURITY, so a monitoring login sees no rows.
-- This narrowly-scoped SECURITY DEFINER function returns aggregate counts only:
-- no company id, document id, file name or error text leaves the database.
DO $$
BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_monitor') THEN
    CREATE ROLE docflow_monitor NOLOGIN NOBYPASSRLS;
  END IF;
END
$$;

CREATE FUNCTION monitoring_queue_stats()
RETURNS TABLE(status TEXT, jobs BIGINT, oldest_age_seconds DOUBLE PRECISION)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT s.status,
         count(j.id),
         COALESCE(extract(epoch FROM now() - min(j.created_at)), 0)::double precision
  FROM unnest(ARRAY['QUEUED','RUNNING','SUCCEEDED','FAILED','DEAD']) AS s(status)
  LEFT JOIN public.processing_jobs j ON j.status = s.status
  GROUP BY s.status;
$$;

-- Authentication health: failed logins in the last 5 minutes and accounts that
-- are locked now. Counts only; no e-mail address, IP address or user id.
CREATE FUNCTION monitoring_auth_stats()
RETURNS TABLE(failed_logins_5m BIGINT, locked_accounts BIGINT)
LANGUAGE SQL STABLE SECURITY DEFINER SET search_path=pg_catalog,public AS $$
  SELECT (SELECT count(*) FROM public.login_attempts
          WHERE NOT succeeded AND attempted_at >= now() - interval '5 minutes'),
         (SELECT count(*) FROM public.users WHERE locked_until > now());
$$;

ALTER FUNCTION monitoring_queue_stats() OWNER TO docflow_owner;
ALTER FUNCTION monitoring_auth_stats() OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION monitoring_queue_stats() FROM PUBLIC;
REVOKE ALL ON FUNCTION monitoring_auth_stats() FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO docflow_monitor;
GRANT EXECUTE ON FUNCTION monitoring_queue_stats(), monitoring_auth_stats() TO docflow_monitor;

-- migrate:down

DROP FUNCTION monitoring_auth_stats();
DROP FUNCTION monitoring_queue_stats();
REVOKE USAGE ON SCHEMA public FROM docflow_monitor;
-- Release any remaining grants held by the monitoring role before removal.
-- RESTRICT prevents cascading into unrelated objects.
DROP OWNED BY docflow_monitor RESTRICT;
DO $$
BEGIN
  IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='docflow_monitor')
     AND NOT EXISTS (SELECT 1 FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.roleid
                     WHERE r.rolname='docflow_monitor') THEN
    DROP ROLE docflow_monitor;
  END IF;
END
$$;
