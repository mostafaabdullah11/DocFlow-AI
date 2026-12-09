-- migrate:up

CREATE TABLE login_attempts (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    email_normalized TEXT NOT NULL,
    ip_address INET NOT NULL,
    succeeded BOOLEAN NOT NULL,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT ck_login_email_normalized CHECK (email_normalized = lower(btrim(email_normalized)) AND email_normalized <> '')
);
CREATE INDEX ix_login_attempts_email_time ON login_attempts(email_normalized, attempted_at DESC);
CREATE INDEX ix_login_attempts_ip_time ON login_attempts(ip_address, attempted_at DESC);
CREATE FUNCTION login_attempts_purge_old() RETURNS BIGINT LANGUAGE plpgsql AS $$
DECLARE removed BIGINT;
BEGIN
    DELETE FROM login_attempts WHERE attempted_at < now() - interval '30 days';
    GET DIAGNOSTICS removed = ROW_COUNT;
    RETURN removed;
END;
$$;

-- migrate:down

DROP FUNCTION login_attempts_purge_old();
DROP TABLE login_attempts;
