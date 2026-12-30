-- 0041: simple fixed assets registry. No depreciation or useful-life fields.
CREATE TABLE IF NOT EXISTS simple_fixed_assets (
  id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  business_id uuid NOT NULL REFERENCES businesses(id) ON DELETE RESTRICT,
  name text NOT NULL CHECK (char_length(btrim(name)) BETWEEN 2 AND 160),
  purchase_value numeric(18,2) NOT NULL CHECK (purchase_value > 0),
  purchase_date date NOT NULL,
  is_active boolean NOT NULL DEFAULT true,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS ix_simple_fixed_assets_business_active_date
  ON simple_fixed_assets(business_id, is_active, purchase_date);
DROP TRIGGER IF EXISTS trg_audit_simple_fixed_assets ON simple_fixed_assets;
CREATE TRIGGER trg_audit_simple_fixed_assets
 AFTER INSERT OR UPDATE OR DELETE ON simple_fixed_assets
 FOR EACH ROW EXECUTE FUNCTION write_audit_event();
INSERT INTO schema_migrations(version,name)
VALUES ('0041','simple_fixed_assets_without_depreciation')
ON CONFLICT (version) DO NOTHING;
