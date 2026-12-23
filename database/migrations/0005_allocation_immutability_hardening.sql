-- 0005: harden immutability for posted and superseded allocations
CREATE OR REPLACE FUNCTION prevent_posted_allocation_mutation() RETURNS trigger AS $$
DECLARE old_status TEXT;
DECLARE new_status TEXT;
BEGIN
 IF TG_OP = 'DELETE' THEN
   SELECT status INTO old_status FROM expense_allocation_batches WHERE id = OLD.batch_id;
   IF old_status IN ('POSTED','REPLACED') THEN
     RAISE EXCEPTION 'Posted expense allocations are immutable';
   END IF;
   RETURN OLD;
 END IF;
 IF TG_OP = 'UPDATE' THEN
   SELECT status INTO old_status FROM expense_allocation_batches WHERE id = OLD.batch_id;
   IF old_status IN ('POSTED','REPLACED') THEN
     RAISE EXCEPTION 'Posted expense allocations are immutable';
   END IF;
 END IF;
 SELECT status INTO new_status FROM expense_allocation_batches WHERE id = NEW.batch_id;
 IF new_status IN ('POSTED','REPLACED') THEN
   RAISE EXCEPTION 'Posted expense allocations are immutable';
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE OR REPLACE FUNCTION prevent_posted_allocation_batch_mutation() RETURNS trigger AS $$
BEGIN
 IF OLD.status IN ('POSTED','REPLACED') THEN
   IF TG_OP = 'DELETE' THEN
     RAISE EXCEPTION 'Posted expense allocation batches cannot be deleted';
   END IF;
   IF OLD.status = 'POSTED'
      AND NEW.status = 'REPLACED'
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

INSERT INTO schema_migrations(version,name)
VALUES ('0005','allocation_immutability_hardening')
ON CONFLICT (version) DO NOTHING;
