-- 0035: a reversed installment is historical, not an active paid installment.
-- Keep the original row for audit, but allow the same installment number to be paid again.
DROP INDEX IF EXISTS uq_simple_loan_payments_installment;

CREATE UNIQUE INDEX uq_simple_loan_payments_installment
  ON simple_loan_payments(loan_id, installment_number)
  WHERE installment_number IS NOT NULL AND reversed_at IS NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0035','allow_repayment_after_loan_payment_reversal')
ON CONFLICT (version) DO NOTHING;
