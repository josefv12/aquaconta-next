-- 0008: append-only audit trail for financial changes
CREATE TABLE IF NOT EXISTS audit_events (
 id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 business_id UUID REFERENCES businesses(id),
 actor_user_id UUID REFERENCES app_users(id),
 entity_type TEXT NOT NULL,
 entity_id UUID,
 action TEXT NOT NULL CHECK (action IN ('INSERT','UPDATE','DELETE')),
 before_data JSONB,
 after_data JSONB,
 request_id TEXT,
 occurred_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_audit_business_time ON audit_events(business_id,occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_entity ON audit_events(entity_type,entity_id,occurred_at DESC);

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

CREATE OR REPLACE FUNCTION prevent_audit_event_mutation() RETURNS trigger AS $$
BEGIN
 RAISE EXCEPTION 'Audit events are append-only';
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_audit_events_immutable ON audit_events;
CREATE TRIGGER trg_audit_events_immutable
 BEFORE UPDATE OR DELETE ON audit_events
 FOR EACH ROW EXECUTE FUNCTION prevent_audit_event_mutation();

DO $$
DECLARE table_name TEXT;
BEGIN
 FOREACH table_name IN ARRAY ARRAY[
   'third_parties','chart_accounts','cash_accounts','vouchers',
   'financial_documents','payments','loans','budgets',
   'expense_allocation_batches'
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
VALUES ('0008','append_only_audit_trail')
ON CONFLICT (version) DO NOTHING;
