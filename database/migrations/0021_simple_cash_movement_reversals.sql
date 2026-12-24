-- 0021: preserve settlement history while allowing signed reversal movements.
ALTER TABLE simple_cash_movements
  ADD COLUMN IF NOT EXISTS reversal_of_movement_id UUID
    REFERENCES simple_cash_movements(id);

ALTER TABLE simple_cash_movements
  DROP CONSTRAINT IF EXISTS simple_cash_movements_amount_check;

ALTER TABLE simple_cash_movements
  ADD CONSTRAINT ck_simple_cash_movement_signed_reversal
  CHECK (
    (reversal_of_movement_id IS NULL AND amount > 0)
    OR (reversal_of_movement_id IS NOT NULL AND amount < 0)
  );

CREATE UNIQUE INDEX IF NOT EXISTS uq_simple_cash_movement_reversal
  ON simple_cash_movements(business_id,reversal_of_movement_id)
  WHERE reversal_of_movement_id IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0021','simple_cash_movement_reversals')
ON CONFLICT (version) DO NOTHING;
