-- migrate:up

-- Correct the per-tenant audit-chain ordering under concurrent INSERTs.
-- Migration 105 used an IDENTITY id allocated before the BEFORE INSERT trigger;
-- a later transaction could receive an earlier id while waiting for the lock.
-- verify_audit_chain() orders by id, so the hash order could disagree with id.
-- Assign the definitive id AFTER taking the company advisory transaction lock.
-- This deliberately leaves gaps in the identity sequence (normal and safe).
-- Existing audit rows and hashes are never altered or re-sequenced.

CREATE OR REPLACE FUNCTION public.docflow_audit_append()
RETURNS trigger
LANGUAGE plpgsql
SECURITY DEFINER
SET search_path = pg_catalog, public
AS $audit$
DECLARE
    last_hash BYTEA;
BEGIN
    PERFORM pg_advisory_xact_lock(
        hashtextextended(COALESCE(NEW.company_id::text, 'platform'), 2026)
    );

    -- The caller's initial identity value was allocated BEFORE the lock.
    -- Allocate a new, monotonically ordered value INSIDE the tenant lock.
    -- SECURITY DEFINER lets docflow_app insert without granting it direct
    -- access to the identity sequence; owner is an internal NOLOGIN role.
    NEW.id := nextval(pg_get_serial_sequence('public.audit_logs', 'id')::regclass);

    SELECT a.row_hash INTO last_hash
    FROM public.audit_logs AS a
    WHERE a.company_id IS NOT DISTINCT FROM NEW.company_id
    ORDER BY a.id DESC
    LIMIT 1;

    NEW.prev_hash := COALESCE(last_hash, decode(repeat('00', 32), 'hex'));
    NEW.row_hash := public.digest(
        NEW.prev_hash || convert_to(public.docflow_audit_payload(NEW), 'UTF8'),
        'sha256'
    );
    RETURN NEW;
END;
$audit$;

ALTER FUNCTION public.docflow_audit_append() OWNER TO docflow_owner;
REVOKE ALL ON FUNCTION public.docflow_audit_append()
    FROM PUBLIC, docflow_app, docflow_readonly;

-- migrate:down

-- Restore the original trigger contract from migration 105 for clean
-- migration verification. Never downgrade a populated audit database
-- without an explicit data-retention/rollback plan.
CREATE OR REPLACE FUNCTION public.docflow_audit_append()
RETURNS trigger
LANGUAGE plpgsql
SECURITY INVOKER
SET search_path = pg_catalog, public
AS $audit$
DECLARE
    last_hash BYTEA;
BEGIN
    PERFORM pg_advisory_xact_lock(
        hashtextextended(COALESCE(NEW.company_id::text, 'platform'), 2026)
    );
    SELECT a.row_hash INTO last_hash
    FROM public.audit_logs AS a
    WHERE a.company_id IS NOT DISTINCT FROM NEW.company_id
    ORDER BY a.id DESC
    LIMIT 1;
    NEW.prev_hash := COALESCE(last_hash, decode(repeat('00', 32), 'hex'));
    NEW.row_hash := public.digest(
        NEW.prev_hash || convert_to(public.docflow_audit_payload(NEW), 'UTF8'),
        'sha256'
    );
    RETURN NEW;
END;
$audit$;
