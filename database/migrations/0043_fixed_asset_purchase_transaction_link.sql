-- 0043: link fixed assets to their originating equipment purchase.
ALTER TABLE simple_fixed_assets
  ADD COLUMN IF NOT EXISTS source_transaction_id uuid NULL
  REFERENCES financial_transactions(id) ON DELETE RESTRICT;

CREATE UNIQUE INDEX IF NOT EXISTS uq_simple_fixed_assets_source_transaction
  ON simple_fixed_assets(business_id,source_transaction_id)
  WHERE source_transaction_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_simple_fixed_assets_source_transaction
  ON simple_fixed_assets(source_transaction_id)
  WHERE source_transaction_id IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0043','fixed_asset_purchase_transaction_link')
ON CONFLICT (version) DO NOTHING;
