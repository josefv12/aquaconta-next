-- 0007: enforce tenant and period consistency across financial records
CREATE OR REPLACE FUNCTION validate_voucher_period_business() RETURNS trigger AS $$
DECLARE p_business UUID;
DECLARE p_year SMALLINT;
DECLARE p_month SMALLINT;
DECLARE p_status TEXT;
BEGIN
 SELECT business_id,year,month,status INTO p_business,p_year,p_month,p_status
 FROM accounting_periods WHERE id=NEW.period_id;
 IF p_business IS NULL OR p_business<>NEW.business_id
    OR p_year<>EXTRACT(YEAR FROM NEW.voucher_date)::smallint
    OR p_month<>EXTRACT(MONTH FROM NEW.voucher_date)::smallint THEN
   RAISE EXCEPTION 'Voucher period must belong to the same business and match its date';
 END IF;
 IF p_status<>'OPEN' THEN
   RAISE EXCEPTION 'Cannot create or post vouchers in a closed accounting period';
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_voucher_period_business ON vouchers;
CREATE TRIGGER trg_voucher_period_business
 BEFORE INSERT OR UPDATE OF business_id,period_id,voucher_date,status ON vouchers
 FOR EACH ROW EXECUTE FUNCTION validate_voucher_period_business();

CREATE OR REPLACE FUNCTION validate_journal_line_business() RETURNS trigger AS $$
DECLARE voucher_business UUID;
DECLARE account_business UUID;
DECLARE party_business UUID;
BEGIN
 SELECT business_id INTO voucher_business FROM vouchers WHERE id=NEW.voucher_id;
 SELECT business_id INTO account_business FROM chart_accounts WHERE id=NEW.account_id;
 IF voucher_business IS NULL OR account_business IS NULL OR voucher_business<>account_business THEN
   RAISE EXCEPTION 'Journal line account and voucher must belong to the same business';
 END IF;
 IF NEW.third_party_id IS NOT NULL THEN
   SELECT business_id INTO party_business FROM third_parties WHERE id=NEW.third_party_id;
   IF party_business IS NULL OR party_business<>voucher_business THEN
     RAISE EXCEPTION 'Journal line third party must belong to the same business';
   END IF;
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_journal_line_business ON journal_lines;
CREATE TRIGGER trg_journal_line_business
 BEFORE INSERT OR UPDATE ON journal_lines
 FOR EACH ROW EXECUTE FUNCTION validate_journal_line_business();

CREATE OR REPLACE FUNCTION validate_financial_document_business() RETURNS trigger AS $$
DECLARE party_business UUID;
BEGIN
 SELECT business_id INTO party_business FROM third_parties WHERE id=NEW.third_party_id;
 IF party_business IS NULL OR party_business<>NEW.business_id THEN
   RAISE EXCEPTION 'Financial document third party must belong to the same business';
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_financial_document_business ON financial_documents;
CREATE TRIGGER trg_financial_document_business
 BEFORE INSERT OR UPDATE ON financial_documents
 FOR EACH ROW EXECUTE FUNCTION validate_financial_document_business();

CREATE OR REPLACE FUNCTION validate_payment_business() RETURNS trigger AS $$
DECLARE cash_business UUID;
DECLARE party_business UUID;
BEGIN
 SELECT business_id INTO cash_business FROM cash_accounts WHERE id=NEW.cash_account_id;
 IF cash_business IS NULL OR cash_business<>NEW.business_id THEN
   RAISE EXCEPTION 'Payment cash account must belong to the same business';
 END IF;
 IF NEW.third_party_id IS NOT NULL THEN
   SELECT business_id INTO party_business FROM third_parties WHERE id=NEW.third_party_id;
   IF party_business IS NULL OR party_business<>NEW.business_id THEN
     RAISE EXCEPTION 'Payment third party must belong to the same business';
   END IF;
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_payment_business ON payments;
CREATE TRIGGER trg_payment_business
 BEFORE INSERT OR UPDATE ON payments
 FOR EACH ROW EXECUTE FUNCTION validate_payment_business();

CREATE OR REPLACE FUNCTION validate_expense_allocation_source_business() RETURNS trigger AS $$
DECLARE source_business UUID;
BEGIN
 SELECT business_id INTO source_business FROM integration_source_records WHERE id=NEW.source_record_id;
 IF source_business IS NULL OR source_business<>NEW.business_id THEN
   RAISE EXCEPTION 'Expense source record must belong to the same business';
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_expense_allocation_source_business ON expense_allocation_batches;
CREATE TRIGGER trg_expense_allocation_source_business
 BEFORE INSERT OR UPDATE ON expense_allocation_batches
 FOR EACH ROW EXECUTE FUNCTION validate_expense_allocation_source_business();

INSERT INTO schema_migrations(version,name)
VALUES ('0007','tenant_period_integrity')
ON CONFLICT (version) DO NOTHING;
