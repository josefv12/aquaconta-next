ALTER TABLE simple_fixed_assets
  ADD COLUMN IF NOT EXISTS source_transaction_id uuid NULL
  REFERENCES financial_transactions(id) ON DELETE RESTRICT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_simple_fixed_assets_source_transaction
  ON simple_fixed_assets(business_id,source_transaction_id)
  WHERE source_transaction_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_simple_fixed_assets_source_transaction
  ON simple_fixed_assets(source_transaction_id)
  WHERE source_transaction_id IS NOT NULL;
