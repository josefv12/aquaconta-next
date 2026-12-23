-- 0003: migration ledger
CREATE TABLE IF NOT EXISTS schema_migrations (
  version TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  applied_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO schema_migrations(version,name)
VALUES
 ('0001','initial'),
 ('0002','financial_accounting_core')
ON CONFLICT (version) DO NOTHING;
