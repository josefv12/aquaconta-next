-- 0002: core financial and accounting domain
CREATE TABLE IF NOT EXISTS third_parties (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 party_type TEXT NOT NULL CHECK (party_type IN ('CUSTOMER','SUPPLIER','BOTH','OTHER')),
 document_type TEXT,
 document_number TEXT,
 legal_name TEXT NOT NULL,
 email TEXT,
 phone TEXT,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id, document_type, document_number)
);
CREATE INDEX IF NOT EXISTS idx_third_parties_business_name ON third_parties(business_id, legal_name);

CREATE TABLE IF NOT EXISTS chart_accounts (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 code TEXT NOT NULL,
 name TEXT NOT NULL,
 nature TEXT NOT NULL CHECK (nature IN ('ASSET','LIABILITY','EQUITY','INCOME','COST','EXPENSE')),
 parent_id UUID REFERENCES chart_accounts(id),
 is_control BOOLEAN NOT NULL DEFAULT FALSE,
 allow_posting BOOLEAN NOT NULL DEFAULT TRUE,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id, code)
);
CREATE INDEX IF NOT EXISTS idx_chart_accounts_parent ON chart_accounts(parent_id);

CREATE TABLE IF NOT EXISTS cash_accounts (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 account_type TEXT NOT NULL CHECK (account_type IN ('CASH','BANK')),
 name TEXT NOT NULL,
 bank_name TEXT,
 account_reference TEXT,
 currency CHAR(3) NOT NULL DEFAULT 'COP' CHECK (currency='COP'),
 ledger_account_id UUID REFERENCES chart_accounts(id),
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS vouchers (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 period_id UUID NOT NULL REFERENCES accounting_periods(id),
 voucher_number BIGINT NOT NULL,
 voucher_type TEXT NOT NULL CHECK (voucher_type IN ('GENERAL','INCOME','EXPENSE','RECEIPT','PAYMENT','TRANSFER','OPENING','REVERSAL')),
 voucher_date DATE NOT NULL,
 description TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','POSTED')),
 external_reference TEXT,
 reversal_of_id UUID REFERENCES vouchers(id),
 created_by UUID REFERENCES app_users(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 posted_at TIMESTAMPTZ,
 UNIQUE (business_id, voucher_number)
);
CREATE INDEX IF NOT EXISTS idx_vouchers_business_date ON vouchers(business_id, voucher_date DESC);

CREATE TABLE IF NOT EXISTS journal_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 voucher_id UUID NOT NULL REFERENCES vouchers(id) ON DELETE RESTRICT,
 line_number SMALLINT NOT NULL,
 account_id UUID NOT NULL REFERENCES chart_accounts(id),
 third_party_id UUID REFERENCES third_parties(id),
 description TEXT,
 debit NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (debit >= 0),
 credit NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (credit >= 0),
 cycle_external_id TEXT,
 tank_external_id TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK ((debit > 0 AND credit = 0) OR (credit > 0 AND debit = 0)),
 UNIQUE (voucher_id, line_number)
);
CREATE INDEX IF NOT EXISTS idx_journal_lines_account ON journal_lines(account_id);
CREATE INDEX IF NOT EXISTS idx_journal_lines_cycle ON journal_lines(cycle_external_id);

CREATE OR REPLACE FUNCTION prevent_posted_voucher_mutation() RETURNS trigger AS $$
BEGIN
 IF OLD.status = 'POSTED' THEN
   RAISE EXCEPTION 'Posted vouchers are immutable; create a reversal voucher instead';
 END IF;
 IF TG_OP = 'DELETE' THEN
   RETURN OLD;
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_voucher_immutable ON vouchers;
CREATE TRIGGER trg_voucher_immutable BEFORE UPDATE OR DELETE ON vouchers
 FOR EACH ROW EXECUTE FUNCTION prevent_posted_voucher_mutation();

CREATE OR REPLACE FUNCTION prevent_posted_journal_line_mutation() RETURNS trigger AS $$
DECLARE current_status TEXT;
DECLARE target_voucher UUID;
BEGIN
 IF TG_OP = 'DELETE' THEN
   target_voucher := OLD.voucher_id;
 ELSE
   target_voucher := NEW.voucher_id;
 END IF;
 SELECT status INTO current_status FROM vouchers WHERE id = target_voucher;
 IF current_status = 'POSTED' THEN
   RAISE EXCEPTION 'Journal lines for posted vouchers are immutable';
 END IF;
 IF TG_OP = 'DELETE' THEN
   RETURN OLD;
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_journal_line_immutable ON journal_lines;
CREATE TRIGGER trg_journal_line_immutable BEFORE UPDATE OR DELETE ON journal_lines
 FOR EACH ROW EXECUTE FUNCTION prevent_posted_journal_line_mutation();

CREATE OR REPLACE FUNCTION validate_voucher_posting() RETURNS trigger AS $$
DECLARE line_count INTEGER;
DECLARE total_debit NUMERIC(18,2);
DECLARE total_credit NUMERIC(18,2);
BEGIN
 IF NEW.status = 'POSTED' AND OLD.status = 'DRAFT' THEN
   SELECT COUNT(*), COALESCE(SUM(debit),0), COALESCE(SUM(credit),0)
     INTO line_count, total_debit, total_credit
     FROM journal_lines WHERE voucher_id = NEW.id;
   IF line_count < 2 OR total_debit <= 0 OR total_debit <> total_credit THEN
     RAISE EXCEPTION 'Voucher must have at least two balanced journal lines before posting';
   END IF;
   NEW.posted_at := now();
 END IF;
 RETURN NEW;
END;
$$ LANGUAGE plpgsql;
DROP TRIGGER IF EXISTS trg_validate_voucher_posting ON vouchers;
CREATE TRIGGER trg_validate_voucher_posting BEFORE UPDATE OF status ON vouchers
 FOR EACH ROW EXECUTE FUNCTION validate_voucher_posting();

CREATE TABLE IF NOT EXISTS financial_documents (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 document_type TEXT NOT NULL CHECK (document_type IN ('RECEIVABLE','PAYABLE')),
 third_party_id UUID NOT NULL REFERENCES third_parties(id),
 document_number TEXT,
 issue_date DATE NOT NULL,
 due_date DATE,
 description TEXT NOT NULL,
 original_amount NUMERIC(18,2) NOT NULL CHECK (original_amount > 0),
 balance_amount NUMERIC(18,2) NOT NULL CHECK (balance_amount >= 0 AND balance_amount <= original_amount),
 status TEXT NOT NULL DEFAULT 'OPEN' CHECK (status IN ('OPEN','PARTIAL','PAID','VOID')),
 cycle_external_id TEXT,
 source_system TEXT,
 source_external_id TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id, source_system, source_external_id)
);
CREATE INDEX IF NOT EXISTS idx_financial_docs_due ON financial_documents(business_id, document_type, status, due_date);

CREATE TABLE IF NOT EXISTS payments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 payment_type TEXT NOT NULL CHECK (payment_type IN ('COLLECTION','DISBURSEMENT')),
 cash_account_id UUID NOT NULL REFERENCES cash_accounts(id),
 third_party_id UUID REFERENCES third_parties(id),
 payment_date DATE NOT NULL,
 amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
 reference TEXT,
 description TEXT,
 voucher_id UUID REFERENCES vouchers(id),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_payments_business_date ON payments(business_id, payment_date DESC);

CREATE TABLE IF NOT EXISTS payment_applications (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 payment_id UUID NOT NULL REFERENCES payments(id),
 financial_document_id UUID NOT NULL REFERENCES financial_documents(id),
 applied_amount NUMERIC(18,2) NOT NULL CHECK (applied_amount > 0),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (payment_id, financial_document_id)
);

CREATE TABLE IF NOT EXISTS loans (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 third_party_id UUID REFERENCES third_parties(id),
 lender_name TEXT NOT NULL,
 description TEXT NOT NULL,
 principal_amount NUMERIC(18,2) NOT NULL CHECK (principal_amount > 0),
 annual_interest_rate NUMERIC(8,5) NOT NULL DEFAULT 0 CHECK (annual_interest_rate >= 0),
 start_date DATE NOT NULL,
 maturity_date DATE,
 status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PAID','CANCELLED')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS loan_installments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 loan_id UUID NOT NULL REFERENCES loans(id),
 installment_number INTEGER NOT NULL,
 due_date DATE NOT NULL,
 principal_amount NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (principal_amount >= 0),
 interest_amount NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (interest_amount >= 0),
 paid_amount NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (paid_amount >= 0),
 status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PARTIAL','PAID')),
 UNIQUE (loan_id, installment_number)
);

CREATE TABLE IF NOT EXISTS budgets (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 name TEXT NOT NULL,
 year SMALLINT NOT NULL CHECK (year BETWEEN 2000 AND 2200),
 status TEXT NOT NULL DEFAULT 'DRAFT' CHECK (status IN ('DRAFT','ACTIVE','CLOSED')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id, name, year)
);
CREATE TABLE IF NOT EXISTS budget_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 budget_id UUID NOT NULL REFERENCES budgets(id) ON DELETE CASCADE,
 account_id UUID NOT NULL REFERENCES chart_accounts(id),
 month SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
 amount NUMERIC(18,2) NOT NULL CHECK (amount >= 0),
 cycle_external_id TEXT,
 UNIQUE (budget_id, account_id, month, cycle_external_id)
);

CREATE TABLE IF NOT EXISTS integration_sync_runs (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 source_system TEXT NOT NULL,
 started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 finished_at TIMESTAMPTZ,
 status TEXT NOT NULL CHECK (status IN ('RUNNING','SUCCEEDED','PARTIAL','FAILED')),
 records_read INTEGER NOT NULL DEFAULT 0,
 records_written INTEGER NOT NULL DEFAULT 0,
 error_summary TEXT
);
CREATE TABLE IF NOT EXISTS integration_source_records (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id),
 source_system TEXT NOT NULL,
 source_entity TEXT NOT NULL,
 source_external_id TEXT NOT NULL,
 payload JSONB NOT NULL,
 source_updated_at TIMESTAMPTZ,
 synced_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id, source_system, source_entity, source_external_id)
);
CREATE INDEX IF NOT EXISTS idx_integration_source_entity ON integration_source_records(business_id, source_entity);
