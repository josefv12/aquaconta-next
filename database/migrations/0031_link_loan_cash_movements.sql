-- 0031: make loan disbursements and repayments traceable from the cash ledger.
-- Historical cash movements are intentionally left unlinked: matching by description/date
-- is ambiguous when two loans or installments share the same values.
ALTER TABLE simple_cash_movements
  ADD COLUMN loan_id UUID REFERENCES simple_loans(id) ON DELETE RESTRICT,
  ADD COLUMN loan_payment_id UUID REFERENCES simple_loan_payments(id) ON DELETE RESTRICT;

CREATE UNIQUE INDEX uq_simple_cash_movements_loan_disbursement
  ON simple_cash_movements(loan_id)
  WHERE loan_id IS NOT NULL;

CREATE UNIQUE INDEX uq_simple_cash_movements_loan_payment
  ON simple_cash_movements(loan_payment_id)
  WHERE loan_payment_id IS NOT NULL;

ALTER TABLE simple_cash_movements
  ADD CONSTRAINT ck_simple_cash_movement_loan_link
  CHECK (
    (loan_id IS NOT NULL AND loan_payment_id IS NULL AND movement_type = 'INCOME')
    OR
    (loan_id IS NULL AND loan_payment_id IS NOT NULL AND movement_type = 'EXPENSE')
    OR
    (loan_id IS NULL AND loan_payment_id IS NULL)
  );

INSERT INTO schema_migrations(version, name)
VALUES ('0031', 'link_loan_cash_movements')
ON CONFLICT (version) DO NOTHING;
