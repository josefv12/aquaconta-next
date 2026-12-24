-- 0026: extend immutable audit coverage to the active simplified finance model.
-- Keep the existing audit event schema and append-only protection. The loan-payment
-- table has no business_id column, so resolve its tenant through simple_loans.

CREATE OR REPLACE FUNCTION write_audit_event() RETURNS trigger AS $$
DECLARE before_row JSONB;
DECLARE after_row JSONB;
DECLARE row_data JSONB;
DECLARE row_id UUID;
DECLARE tenant_id UUID;
DECLARE action_name TEXT;
BEGIN
 IF TG_OP = 'INSERT' THEN
   after_row := to_jsonb(NEW);
   row_data := after_row;
   action_name := 'INSERT';
 ELSIF TG_OP = 'UPDATE' THEN
   before_row := to_jsonb(OLD);
   after_row := to_jsonb(NEW);
   row_data := after_row;
   action_name := 'UPDATE';
 ELSE
   before_row := to_jsonb(OLD);
   row_data := before_row;
   action_name := 'DELETE';
 END IF;

 row_id := NULLIF(row_data->>'id','')::uuid;
 tenant_id := NULLIF(row_data->>'business_id','')::uuid;

 IF tenant_id IS NULL AND TG_TABLE_NAME = 'simple_loan_payments' THEN
   SELECT business_id INTO tenant_id
   FROM simple_loans
   WHERE id = NULLIF(row_data->>'loan_id','')::uuid;
 END IF;

 INSERT INTO audit_events(
   business_id, actor_user_id, entity_type, entity_id, action,
   before_data, after_data, request_id
 ) VALUES (
   tenant_id,
   NULLIF(current_setting('app.user_id',true),'')::uuid,
   TG_TABLE_NAME,
   row_id,
   action_name,
   before_row,
   after_row,
   NULLIF(current_setting('app.request_id',true),'')
 );

 IF TG_OP = 'DELETE' THEN RETURN OLD; END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DO $$
DECLARE table_name TEXT;
BEGIN
 FOREACH table_name IN ARRAY ARRAY[
   'financial_transactions',
   'simple_cash_movements',
   'simple_cash_accounts',
   'simple_loans',
   'simple_loan_payments'
 ] LOOP
   EXECUTE format('DROP TRIGGER IF EXISTS trg_audit_%I ON %I', table_name, table_name);
   EXECUTE format(
     'CREATE TRIGGER trg_audit_%I AFTER INSERT OR UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION write_audit_event()',
     table_name, table_name
   );
 END LOOP;
END;
$$;

INSERT INTO schema_migrations(version,name)
VALUES ('0026','simple_finance_audit_coverage')
ON CONFLICT (version) DO NOTHING;
