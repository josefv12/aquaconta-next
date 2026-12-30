-- 0044: preserve fixed-asset history and allow multiple assets per purchase.
-- A single equipment purchase may contain several separately registered assets.
DROP INDEX IF EXISTS uq_simple_fixed_assets_source_transaction;
CREATE INDEX IF NOT EXISTS ix_simple_fixed_assets_business_source_transaction
  ON simple_fixed_assets(business_id,source_transaction_id)
  WHERE source_transaction_id IS NOT NULL;

CREATE OR REPLACE FUNCTION prevent_simple_fixed_asset_hard_delete()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
  RAISE EXCEPTION 'Fixed assets cannot be deleted; archive the asset instead.'
    USING ERRCODE = '55000';
END;
$$;

DROP TRIGGER IF EXISTS trg_prevent_simple_fixed_asset_hard_delete ON simple_fixed_assets;
CREATE TRIGGER trg_prevent_simple_fixed_asset_hard_delete
BEFORE DELETE ON simple_fixed_assets
FOR EACH ROW
EXECUTE FUNCTION prevent_simple_fixed_asset_hard_delete();

INSERT INTO schema_migrations(version,name)
VALUES ('0044','fixed_asset_history_and_purchase_link')
ON CONFLICT (version) DO NOTHING;
