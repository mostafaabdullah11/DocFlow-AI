-- migrate:up

CREATE EXTENSION IF NOT EXISTS pgcrypto;
CREATE TABLE audit_logs (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    company_id UUID REFERENCES companies(id),
    actor_user_id UUID,
    actor_role TEXT,
    action TEXT NOT NULL,
    entity_type TEXT NOT NULL,
    entity_id UUID,
    outcome TEXT NOT NULL,
    ip_address INET,
    user_agent TEXT,
    request_id TEXT,
    details JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    prev_hash BYTEA NOT NULL,
    row_hash BYTEA NOT NULL,
    CONSTRAINT fk_audit_actor FOREIGN KEY(company_id,actor_user_id) REFERENCES users(company_id,id),
    CONSTRAINT ck_audit_outcome CHECK(outcome IN ('SUCCESS','DENIED','FAILURE')),
    CONSTRAINT ck_audit_hash_lengths CHECK(octet_length(prev_hash)=32 AND octet_length(row_hash)=32),
    CONSTRAINT ck_audit_action CHECK (btrim(action) <> ''),
    CONSTRAINT ck_audit_entity_type CHECK (btrim(entity_type) <> '')
);
CREATE INDEX ix_audit_company_created ON audit_logs(company_id,created_at DESC);
CREATE INDEX ix_audit_company_action ON audit_logs(company_id,action);
CREATE INDEX ix_audit_company_actor ON audit_logs(company_id,actor_user_id);
CREATE INDEX ix_audit_company_entity ON audit_logs(company_id,entity_type,entity_id);

-- jsonb serialisation normalises object key order; epoch avoids timezone differences.
CREATE FUNCTION docflow_audit_payload(r audit_logs) RETURNS TEXT
LANGUAGE SQL IMMUTABLE AS $$
SELECT jsonb_build_array(r.id, r.company_id, r.actor_user_id, r.actor_role,
    r.action, r.entity_type, r.entity_id, r.outcome,
    r.ip_address::text, r.user_agent, r.request_id,
    r.details, extract(epoch FROM r.created_at))::text;
$$;

CREATE FUNCTION docflow_audit_append() RETURNS TRIGGER LANGUAGE plpgsql AS $$
DECLARE last_hash BYTEA;
BEGIN
    -- Two simultaneous writers for one tenant must serialize the chain.
    PERFORM pg_advisory_xact_lock(hashtextextended(COALESCE(NEW.company_id::text,'platform'), 2026));
    SELECT a.row_hash INTO last_hash FROM audit_logs a
        WHERE a.company_id IS NOT DISTINCT FROM NEW.company_id
        ORDER BY a.id DESC LIMIT 1;
    NEW.prev_hash := COALESCE(last_hash, decode(repeat('00',32),'hex'));
    NEW.row_hash := digest(NEW.prev_hash || convert_to(docflow_audit_payload(NEW),'UTF8'),'sha256');
    RETURN NEW;
END;
$$;
CREATE TRIGGER trg_audit_append BEFORE INSERT ON audit_logs
FOR EACH ROW EXECUTE FUNCTION docflow_audit_append();
CREATE FUNCTION docflow_audit_immutable() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'audit_logs is append-only' USING ERRCODE='23514';
END;
$$;
CREATE TRIGGER trg_audit_immutable BEFORE UPDATE OR DELETE ON audit_logs
FOR EACH ROW EXECUTE FUNCTION docflow_audit_immutable();

CREATE FUNCTION verify_audit_chain(p_company_id UUID)
RETURNS TABLE(valid BOOLEAN,first_broken_id BIGINT,checked BIGINT)
LANGUAGE plpgsql STABLE AS $$
DECLARE rec audit_logs%ROWTYPE;
    prev BYTEA := decode(repeat('00',32),'hex');
BEGIN
    valid := TRUE; first_broken_id := NULL; checked := 0;
    FOR rec IN SELECT * FROM audit_logs a
        WHERE a.company_id IS NOT DISTINCT FROM p_company_id ORDER BY a.id
    LOOP
        checked := checked+1;
        IF rec.prev_hash IS DISTINCT FROM prev OR
           rec.row_hash IS DISTINCT FROM digest(rec.prev_hash || convert_to(docflow_audit_payload(rec),'UTF8'),'sha256')
        THEN
            valid := FALSE; first_broken_id := rec.id;
            RETURN NEXT; RETURN;
        END IF;
        prev := rec.row_hash;
    END LOOP;
    RETURN NEXT;
END;
$$;

-- migrate:down

DROP FUNCTION verify_audit_chain(UUID);
DROP TRIGGER trg_audit_immutable ON audit_logs;
DROP TRIGGER trg_audit_append ON audit_logs;
DROP FUNCTION docflow_audit_immutable();
DROP FUNCTION docflow_audit_append();
DROP FUNCTION docflow_audit_payload(audit_logs);
DROP TABLE audit_logs;
-- pgcrypto is shared infrastructure; intentionally retained on rollback.
