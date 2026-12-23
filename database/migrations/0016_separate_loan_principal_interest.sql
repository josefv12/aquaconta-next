-- 0016: track loan principal and interest separately.
ALTER TABLE simple_loan_payments
 ADD COLUMN IF NOT EXISTS principal_amount numeric NOT NULL DEFAULT 0
 CHECK (principal_amount >= 0);

ALTER TABLE simple_loan_payments
 ADD COLUMN IF NOT EXISTS interest_amount numeric NOT NULL DEFAULT 0
 CHECK (interest_amount >= 0);

-- Existing payment rows predate the split and represented principal-only payments.
UPDATE simple_loan_payments
 SET principal_amount=amount
 WHERE principal_amount=0 AND interest_amount=0;

INSERT INTO schema_migrations(version,name)
VALUES ('0016','separate_loan_principal_and_interest')
ON CONFLICT (version) DO NOTHING;
