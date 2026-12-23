-- 0010: local authentication credentials for AquaConta owners
ALTER TABLE app_users
 ADD COLUMN IF NOT EXISTS password_hash TEXT,
 ADD COLUMN IF NOT EXISTS is_active BOOLEAN NOT NULL DEFAULT TRUE;

CREATE UNIQUE INDEX IF NOT EXISTS uq_app_users_email_lower
 ON app_users (lower(email));

INSERT INTO schema_migrations(version,name)
VALUES ('0010','local_authentication')
ON CONFLICT (version) DO NOTHING;
