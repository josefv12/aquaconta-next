-- 0034: auditable, atomic reversals for simple loan installments.
ALTER TABLE simple_loan_payments
  ADD COLUMN reversed_at TIMESTAMPTZ,
  ADD COLUMN reversed_by UUID REFERENCES app_users(id),
  ADD COLUMN reversal_reason TEXT,
  ADD COLUMN reversal_cash_movement_id UUID REFERENCES simple_cash_movements(id) ON DELETE RESTRICT;

ALTER TABLE simple_loan_payments
  ADD CONSTRAINT ck_simple_loan_payment_reversal_fields
  CHECK (
    (reversed_at IS NULL AND reversed_by IS NULL AND reversal_reason IS NULL AND reversal_cash_movement_id IS NULL)
    OR
    (reversed_at IS NOT NULL AND reversed_by IS NOT NULL
      AND length(btrim(reversal_reason)) BETWEEN 5 AND 240
      AND reversal_cash_movement_id IS NOT NULL)
  );

CREATE UNIQUE INDEX uq_simple_loan_payment_reversal_cash_movement
  ON simple_loan_payments(reversal_cash_movement_id)
  WHERE reversal_cash_movement_id IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0034','auditable_simple_loan_payment_reversals')
ON CONFLICT (version) DO NOTHING;
