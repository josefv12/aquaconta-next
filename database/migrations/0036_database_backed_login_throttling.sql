-- 0036: database-backed login throttling across Render instances.
-- Store keyed digests only; never persist raw email addresses or client IPs.
CREATE TABLE auth_login_attempts (
    id BIGSERIAL PRIMARY KEY,
    email_hash TEXT NOT NULL,
    client_hash TEXT NOT NULL,
    attempted_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX idx_auth_login_attempts_email_time
    ON auth_login_attempts(email_hash, attempted_at DESC);

CREATE INDEX idx_auth_login_attempts_email_client_time
    ON auth_login_attempts(email_hash, client_hash, attempted_at DESC);

INSERT INTO schema_migrations(version, name)
VALUES ('0036', 'database_backed_login_throttling')
ON CONFLICT (version) DO NOTHING;
