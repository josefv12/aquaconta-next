-- 0012: link treasury disbursements to loan installments
ALTER TABLE payments
 ADD COLUMN IF NOT EXISTS loan_installment_id UUID REFERENCES loan_installments(id);

CREATE INDEX IF NOT EXISTS idx_payments_loan_installment
 ON payments(loan_installment_id) WHERE loan_installment_id IS NOT NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0012','loan_payment_link')
ON CONFLICT (version) DO NOTHING;
