-- 0017: distinguish an unconfigured opening balance from an explicitly configured zero balance.
ALTER TABLE simple_cash_accounts
  ADD COLUMN IF NOT EXISTS opening_balance_configured BOOLEAN NOT NULL DEFAULT FALSE;

-- Existing non-zero opening balances were explicitly entered before this flag existed.
UPDATE simple_cash_accounts
SET opening_balance_configured=TRUE
WHERE opening_balance<>0 AND opening_balance_configured=FALSE;

INSERT INTO schema_migrations(version,name)
VALUES ('0017','cash_balance_opening_date_integrity')
ON CONFLICT (version) DO NOTHING;
