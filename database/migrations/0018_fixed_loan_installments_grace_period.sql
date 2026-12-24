-- 0018: fixed loan terms, no-payment grace period and deferred grace interest.
ALTER TABLE simple_loans
  ADD COLUMN IF NOT EXISTS installments_count INTEGER NOT NULL DEFAULT 12
    CHECK (installments_count BETWEEN 1 AND 360),
  ADD COLUMN IF NOT EXISTS has_grace_period BOOLEAN NOT NULL DEFAULT FALSE,
  ADD COLUMN IF NOT EXISTS grace_period_months INTEGER NOT NULL DEFAULT 0
    CHECK (grace_period_months BETWEEN 0 AND 120),
  ADD COLUMN IF NOT EXISTS first_payment_date DATE,
  ADD COLUMN IF NOT EXISTS grace_interest_pending NUMERIC(18,2) NOT NULL DEFAULT 0
    CHECK (grace_interest_pending >= 0);

-- Preserve existing obligations: approximate their original installment count from
-- the old maturity date, without changing outstanding capital or cash movements.
UPDATE simple_loans
SET installments_count = GREATEST(1, LEAST(360,
      (EXTRACT(YEAR FROM maturity_date)::int - EXTRACT(YEAR FROM start_date)::int) * 12
      + EXTRACT(MONTH FROM maturity_date)::int - EXTRACT(MONTH FROM start_date)::int)),
    first_payment_date = COALESCE(first_payment_date, start_date + INTERVAL '1 month')
WHERE maturity_date IS NOT NULL;

-- No maturity date existed for some rows; keep a 12-installment default.
UPDATE simple_loans
SET first_payment_date = COALESCE(first_payment_date, start_date + INTERVAL '1 month')
WHERE first_payment_date IS NULL;

ALTER TABLE simple_loans
  ALTER COLUMN first_payment_date SET NOT NULL;

ALTER TABLE simple_loans
  ADD CONSTRAINT simple_loans_grace_period_consistency
  CHECK (
    (has_grace_period = TRUE AND grace_period_months > 0 AND grace_period_months < installments_count)
    OR
    (has_grace_period = FALSE AND grace_period_months = 0)
  );


-- A loan can have zero principal but still owe deferred grace interest.
-- It remains ACTIVE until both capital and deferred interest reach zero.
ALTER TABLE simple_loans
  DROP CONSTRAINT IF EXISTS ck_simple_loan_balance_state;

ALTER TABLE simple_loans
  ADD CONSTRAINT ck_simple_loan_balance_state
  CHECK (
    (status = 'ACTIVE' AND (outstanding_balance > 0 OR grace_interest_pending > 0))
    OR
    (status = 'PAID' AND outstanding_balance = 0 AND grace_interest_pending = 0)
  );


INSERT INTO schema_migrations(version,name)
VALUES ('0018','fixed_loan_installments_and_deferred_grace_interest')
ON CONFLICT (version) DO NOTHING;

-- Keep each scheduled payment linked to its quota and preserve grace interest separately.
ALTER TABLE simple_loan_payments
  ADD COLUMN IF NOT EXISTS installment_number INTEGER
    CHECK (installment_number BETWEEN 1 AND 360),
  ADD COLUMN IF NOT EXISTS grace_interest_amount NUMERIC(18,2) NOT NULL DEFAULT 0
    CHECK (grace_interest_amount >= 0);

CREATE UNIQUE INDEX IF NOT EXISTS uq_simple_loan_payments_installment
  ON simple_loan_payments(loan_id,installment_number)
  WHERE installment_number IS NOT NULL;
