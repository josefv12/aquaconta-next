-- 0020: make simple cash settlements idempotent across client retries.
ALTER TABLE simple_cash_movements
  ADD COLUMN IF NOT EXISTS idempotency_key UUID;

CREATE UNIQUE INDEX IF NOT EXISTS uq_simple_cash_movements_business_idempotency
  ON simple_cash_movements(business_id,idempotency_key)
  WHERE idempotency_key IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0020','simple_cash_settlement_idempotency')
ON CONFLICT (version) DO NOTHING;
