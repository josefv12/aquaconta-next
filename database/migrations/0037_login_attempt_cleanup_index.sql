-- 0037: keep expiry cleanup bounded as the login-attempt table grows.
-- The login endpoint prunes expired attempts on each authentication request.
CREATE INDEX idx_auth_login_attempts_time
    ON auth_login_attempts(attempted_at);

INSERT INTO schema_migrations(version, name)
VALUES ('0037', 'login_attempt_cleanup_index')
ON CONFLICT (version) DO NOTHING;
