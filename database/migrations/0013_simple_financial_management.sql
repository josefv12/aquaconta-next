-- 0013: simple financial management without accounting codes or double-entry screens.
CREATE TABLE IF NOT EXISTS financial_categories (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
 name TEXT NOT NULL,
 category_type TEXT NOT NULL CHECK (category_type IN ('INCOME','EXPENSE')),
 is_default BOOLEAN NOT NULL DEFAULT FALSE,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id, category_type, name)
);
CREATE TABLE IF NOT EXISTS financial_transactions (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
 category_id UUID NOT NULL REFERENCES financial_categories(id),
 transaction_type TEXT NOT NULL CHECK (transaction_type IN ('INCOME','EXPENSE')),
 description TEXT NOT NULL,
 amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
 transaction_date DATE NOT NULL,
 due_date DATE,
 cycle_external_id TEXT,
 tank_external_id TEXT,
 third_party_name TEXT,
 status TEXT NOT NULL DEFAULT 'PENDING' CHECK (status IN ('PENDING','PARTIAL','PAID','CANCELLED')),
 paid_amount NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (paid_amount >= 0 AND paid_amount <= amount),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 updated_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 CHECK ((transaction_type='INCOME' AND (SELECT 1) IS NOT NULL) OR transaction_type='EXPENSE')
);
CREATE INDEX IF NOT EXISTS idx_financial_transactions_business_date
 ON financial_transactions(business_id,transaction_date DESC);
CREATE INDEX IF NOT EXISTS idx_financial_transactions_cycle
 ON financial_transactions(business_id,cycle_external_id,transaction_date DESC);
CREATE INDEX IF NOT EXISTS idx_financial_transactions_status
 ON financial_transactions(business_id,status,due_date);
CREATE TABLE IF NOT EXISTS simple_cash_movements (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
 transaction_id UUID REFERENCES financial_transactions(id),
 movement_type TEXT NOT NULL CHECK (movement_type IN ('INCOME','EXPENSE')),
 cash_location TEXT NOT NULL CHECK (cash_location IN ('CASH','BANK')),
 amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
 movement_date DATE NOT NULL,
 description TEXT NOT NULL,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS idx_simple_cash_movements_business_date
 ON simple_cash_movements(business_id,movement_date DESC);
INSERT INTO schema_migrations(version,name)
VALUES ('0013','simple_financial_management_without_account_codes')
ON CONFLICT (version) DO NOTHING;
