-- 0004: auditable allocations for shared pisciculture expenses
CREATE TABLE IF NOT EXISTS expense_allocation_batches (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 source_record_id UUID NOT NULL REFERENCES integration_source_records(id),
 total_amount NUMERIC(18,2) NOT NULL CHECK (total_amount > 0),
 method TEXT NOT NULL CHECK (method IN ('EQUAL','MANUAL')),
 cycle_count INTEGER NOT NULL CHECK (cycle_count > 0),
 status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','POSTED','REPLACED')),
 supersedes_batch_id UUID REFERENCES expense_allocation_batches(id),
 created_by UUID REFERENCES app_users(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 posted_at TIMESTAMPTZ,
 UNIQUE (supersedes_batch_id)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_active_expense_allocation_batch
 ON expense_allocation_batches(source_record_id) WHERE status = 'POSTED';

CREATE TABLE IF NOT EXISTS expense_allocations (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 batch_id UUID NOT NULL REFERENCES expense_allocation_batches(id) ON DELETE RESTRICT,
 cycle_external_id TEXT NOT NULL,
 tank_external_id TEXT,
 amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
 percentage NUMERIC(9,6) NOT NULL CHECK (percentage > 0 AND percentage <= 100),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (batch_id, cycle_external_id)
);
CREATE INDEX IF NOT EXISTS idx_expense_allocations_cycle ON expense_allocations(cycle_external_id);

CREATE OR REPLACE FUNCTION validate_expense_allocation_batch() RETURNS trigger AS $$
DECLARE allocation_count INTEGER;
DECLARE allocation_total NUMERIC(18,2);
BEGIN
 IF NEW.status = 'POSTED' AND OLD.status = 'DRAFT' THEN
   SELECT COUNT(*), COALESCE(SUM(amount),0)
     INTO allocation_count, allocation_total
     FROM expense_allocations WHERE batch_id = NEW.id;
   IF allocation_count <> NEW.cycle_count OR allocation_total <> NEW.total_amount THEN
     RAISE EXCEPTION 'Expense allocation batch does not reconcile to its source amount';
   END IF;
   NEW.posted_at := now();
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_validate_expense_allocation_batch ON expense_allocation_batches;
CREATE TRIGGER trg_validate_expense_allocation_batch
 BEFORE UPDATE OF status ON expense_allocation_batches
 FOR EACH ROW EXECUTE FUNCTION validate_expense_allocation_batch();

CREATE OR REPLACE FUNCTION prevent_posted_allocation_mutation() RETURNS trigger AS $$
DECLARE current_status TEXT;
DECLARE target_batch UUID;
BEGIN
 IF TG_OP = 'DELETE' THEN
   target_batch := OLD.batch_id;
 ELSE
   target_batch := NEW.batch_id;
 END IF;
 SELECT status INTO current_status FROM expense_allocation_batches WHERE id = target_batch;
 IF current_status IN ('POSTED','REPLACED') THEN
   RAISE EXCEPTION 'Posted expense allocations are immutable';
 END IF;
 IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_expense_allocation_immutable ON expense_allocations;
CREATE TRIGGER trg_expense_allocation_immutable
 BEFORE INSERT OR UPDATE OR DELETE ON expense_allocations
 FOR EACH ROW EXECUTE FUNCTION prevent_posted_allocation_mutation();

CREATE OR REPLACE FUNCTION prevent_posted_allocation_batch_mutation() RETURNS trigger AS $$
BEGIN
 IF OLD.status = 'POSTED' THEN
   IF TG_OP = 'DELETE' THEN
     RAISE EXCEPTION 'Posted expense allocation batches cannot be deleted';
   END IF;
   IF NEW.status = 'REPLACED'
      AND NEW.id = OLD.id
      AND NEW.business_id = OLD.business_id
      AND NEW.source_record_id = OLD.source_record_id
      AND NEW.total_amount = OLD.total_amount
      AND NEW.method = OLD.method
      AND NEW.cycle_count = OLD.cycle_count
      AND NEW.supersedes_batch_id IS NOT DISTINCT FROM OLD.supersedes_batch_id
      AND NEW.created_by IS NOT DISTINCT FROM OLD.created_by
      AND NEW.created_at = OLD.created_at
      AND NEW.posted_at = OLD.posted_at THEN
     RETURN NEW;
   END IF;
   RAISE EXCEPTION 'Posted expense allocation batches are immutable';
 END IF;
 IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_expense_allocation_batch_immutable ON expense_allocation_batches;
CREATE TRIGGER trg_expense_allocation_batch_immutable
 BEFORE UPDATE OR DELETE ON expense_allocation_batches
 FOR EACH ROW EXECUTE FUNCTION prevent_posted_allocation_batch_mutation();
