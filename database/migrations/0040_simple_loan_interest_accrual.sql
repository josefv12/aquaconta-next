-- Recognize simple-loan interest as an accrued payable by installment.
ALTER TABLE financial_transactions
  ADD COLUMN IF NOT EXISTS simple_loan_id uuid REFERENCES simple_loans(id) ON DELETE RESTRICT,
  ADD COLUMN IF NOT EXISTS simple_loan_installment_number integer;

DO $$
BEGIN
  IF NOT EXISTS (
    SELECT 1 FROM pg_constraint
    WHERE conname='financial_transactions_simple_loan_installment_check'
      AND conrelid='financial_transactions'::regclass
  ) THEN
    ALTER TABLE financial_transactions
      ADD CONSTRAINT financial_transactions_simple_loan_installment_check
      CHECK (
        (simple_loan_id IS NULL AND simple_loan_installment_number IS NULL)
        OR (simple_loan_id IS NOT NULL AND simple_loan_installment_number BETWEEN 1 AND 360)
      );
  END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_financial_transactions_simple_loan_installment
  ON financial_transactions(simple_loan_id, simple_loan_installment_number)
  WHERE simple_loan_id IS NOT NULL;

CREATE INDEX IF NOT EXISTS ix_financial_transactions_loan_due
  ON financial_transactions(business_id, simple_loan_id, transaction_date)
  WHERE simple_loan_id IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0040','simple_loan_interest_accrual')
ON CONFLICT (version) DO NOTHING;
