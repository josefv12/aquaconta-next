-- 0039: prevent duplicate loan-payment creation when a client retries a request.
ALTER TABLE simple_loan_payments
    ADD COLUMN idempotency_key uuid;

CREATE UNIQUE INDEX uq_simple_loan_payments_idempotency
    ON simple_loan_payments (loan_id, idempotency_key)
    WHERE idempotency_key IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0039','idempotent_loan_payments')
ON CONFLICT (version) DO NOTHING;
