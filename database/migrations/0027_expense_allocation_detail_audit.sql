-- 0027: audit allocation detail rows and resolve their tenant through the batch.
CREATE OR REPLACE FUNCTION write_audit_event() RETURNS trigger AS $$
DECLARE before_row JSONB;
DECLARE after_row JSONB;
DECLARE row_data JSONB;
DECLARE row_id UUID;
DECLARE tenant_id UUID;
DECLARE action_name TEXT;
BEGIN
 IF TG_OP = 'INSERT' THEN after_row := to_jsonb(NEW); row_data := after_row; action_name := 'INSERT';
 ELSIF TG_OP = 'UPDATE' THEN before_row := to_jsonb(OLD); after_row := to_jsonb(NEW); row_data := after_row; action_name := 'UPDATE';
 ELSE before_row := to_jsonb(OLD); row_data := before_row; action_name := 'DELETE'; END IF;
 row_id := NULLIF(row_data->>'id','')::uuid;
 tenant_id := NULLIF(row_data->>'business_id','')::uuid;
 IF tenant_id IS NULL AND TG_TABLE_NAME = 'simple_loan_payments' THEN
   SELECT business_id INTO tenant_id FROM simple_loans WHERE id = NULLIF(row_data->>'loan_id','')::uuid;
 ELSIF tenant_id IS NULL AND TG_TABLE_NAME = 'expense_allocations' THEN
   SELECT business_id INTO tenant_id FROM expense_allocation_batches WHERE id = NULLIF(row_data->>'batch_id','')::uuid;
 END IF;
 INSERT INTO audit_events(business_id,actor_user_id,entity_type,entity_id,action,before_data,after_data,request_id)
 VALUES (tenant_id,NULLIF(current_setting('app.user_id',true),'')::uuid,TG_TABLE_NAME,row_id,action_name,before_row,after_row,NULLIF(current_setting('app.request_id',true),''));
 IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_audit_expense_allocations ON expense_allocations;
CREATE TRIGGER trg_audit_expense_allocations
 AFTER INSERT OR UPDATE OR DELETE ON expense_allocations
 FOR EACH ROW EXECUTE FUNCTION write_audit_event();

INSERT INTO schema_migrations(version,name)
VALUES ('0027','expense_allocation_detail_audit')
ON CONFLICT (version) DO NOTHING;
