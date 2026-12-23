-- 0011: editable, auditable financial projections per production cycle
CREATE TABLE IF NOT EXISTS cycle_projections (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 cycle_external_id TEXT NOT NULL,
 tank_external_id TEXT,
 projected_harvest_date DATE,
 expected_harvest_kg NUMERIC(18,3) NOT NULL CHECK (expected_harvest_kg > 0),
 expected_sale_price_kg NUMERIC(18,2) NOT NULL CHECK (expected_sale_price_kg >= 0),
 remaining_feed_cost NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (remaining_feed_cost >= 0),
 remaining_biofloc_cost NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (remaining_biofloc_cost >= 0),
 remaining_labor_cost NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (remaining_labor_cost >= 0),
 remaining_other_cost NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (remaining_other_cost >= 0),
 notes TEXT,
 created_by UUID REFERENCES app_users(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id,cycle_external_id)
);
CREATE INDEX IF NOT EXISTS idx_cycle_projections_business ON cycle_projections(business_id,cycle_external_id);

DROP TRIGGER IF EXISTS trg_audit_cycle_projections ON cycle_projections;
CREATE TRIGGER trg_audit_cycle_projections
 AFTER INSERT OR UPDATE OR DELETE ON cycle_projections
 FOR EACH ROW EXECUTE FUNCTION write_audit_event();

INSERT INTO schema_migrations(version,name)
VALUES ('0011','cycle_financial_projections')
ON CONFLICT (version) DO NOTHING;
