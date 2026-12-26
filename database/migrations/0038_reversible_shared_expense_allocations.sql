-- 0038: support controlled reversal of posted shared-expense allocations.
-- The allocation rows and original batch remain immutable; only the batch state
-- changes, preserving the full allocation history when the source expense is cancelled.

ALTER TABLE expense_allocation_batches
    DROP CONSTRAINT expense_allocation_batches_status_check;

ALTER TABLE expense_allocation_batches
    ADD CONSTRAINT expense_allocation_batches_status_check
    CHECK (status = ANY (ARRAY['DRAFT'::text,'POSTED'::text,'REPLACED'::text,'REVERSED'::text]));

CREATE OR REPLACE FUNCTION public.prevent_posted_allocation_batch_mutation()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    IF OLD.status IN ('POSTED','REPLACED','REVERSED') THEN
        IF TG_OP='DELETE' THEN
            RAISE EXCEPTION 'Posted expense allocation batches cannot be deleted';
        END IF;
        IF OLD.status='POSTED'
           AND NEW.status IN ('REPLACED','REVERSED')
           AND NEW.id=OLD.id
           AND NEW.business_id=OLD.business_id
           AND NEW.source_record_id=OLD.source_record_id
           AND NEW.total_amount=OLD.total_amount
           AND NEW.method=OLD.method
           AND NEW.cycle_count=OLD.cycle_count
           AND NEW.supersedes_batch_id IS NOT DISTINCT FROM OLD.supersedes_batch_id
           AND NEW.created_by IS NOT DISTINCT FROM OLD.created_by
           AND NEW.created_at=OLD.created_at
           AND NEW.posted_at=OLD.posted_at THEN
            RETURN NEW;
        END IF;
        RAISE EXCEPTION 'Posted expense allocation batches are immutable';
    END IF;
    IF TG_OP='DELETE' THEN
        RETURN OLD;
    END IF;
    RETURN NEW;
END;
$function$;

INSERT INTO schema_migrations(version,name)
VALUES ('0038','reversible_shared_expense_allocations')
ON CONFLICT (version) DO NOTHING;
