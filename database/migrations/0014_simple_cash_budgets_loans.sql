-- 0014: simple cash opening balances, budgets and loans.
CREATE TABLE IF NOT EXISTS simple_cash_accounts (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
 account_type TEXT NOT NULL CHECK (account_type IN ('CASH','BANK')),
 name TEXT NOT NULL,
 opening_balance NUMERIC(18,2) NOT NULL DEFAULT 0 CHECK (opening_balance >= 0),
 opening_date DATE NOT NULL DEFAULT CURRENT_DATE,
 is_active BOOLEAN NOT NULL DEFAULT TRUE,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id,account_type)
);
CREATE TABLE IF NOT EXISTS simple_budgets (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
 name TEXT NOT NULL,
 year SMALLINT NOT NULL CHECK (year BETWEEN 2000 AND 2200),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 UNIQUE (business_id,name,year)
);
CREATE TABLE IF NOT EXISTS simple_budget_lines (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 budget_id UUID NOT NULL REFERENCES simple_budgets(id) ON DELETE CASCADE,
 category_id UUID NOT NULL REFERENCES financial_categories(id),
 month SMALLINT NOT NULL CHECK (month BETWEEN 1 AND 12),
 amount NUMERIC(18,2) NOT NULL CHECK (amount >= 0),
 cycle_external_id TEXT,
 UNIQUE (budget_id,category_id,month,cycle_external_id)
);
CREATE TABLE IF NOT EXISTS simple_loans (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
 lender_name TEXT NOT NULL,
 description TEXT NOT NULL,
 principal_amount NUMERIC(18,2) NOT NULL CHECK (principal_amount > 0),
 annual_interest_rate NUMERIC(8,5) NOT NULL DEFAULT 0 CHECK (annual_interest_rate >= 0),
 start_date DATE NOT NULL,
 maturity_date DATE,
 outstanding_balance NUMERIC(18,2) NOT NULL CHECK (outstanding_balance >= 0),
 status TEXT NOT NULL DEFAULT 'ACTIVE' CHECK (status IN ('ACTIVE','PAID')),
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE TABLE IF NOT EXISTS simple_loan_payments (
 id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
 loan_id UUID NOT NULL REFERENCES simple_loans(id),
 amount NUMERIC(18,2) NOT NULL CHECK (amount > 0),
 payment_date DATE NOT NULL,
 cash_location TEXT NOT NULL CHECK (cash_location IN ('CASH','BANK')),
 description TEXT,
 created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
INSERT INTO schema_migrations(version,name)
VALUES ('0014','simple_cash_budgets_and_loans')
ON CONFLICT (version) DO NOTHING;
