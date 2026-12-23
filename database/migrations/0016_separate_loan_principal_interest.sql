-- 0016: track loan principal and interest separately.
ALTER TABLE simple_loan_payments
 ADD COLUMN IF NOT EXISTS interest_amount numeric NOT NULL DEFAULT 0
 CHECK (interest_amount >= 0);

INSERT INTO schema_migrations(version,name)
VALUES ('0016','separate_loan_principal_and_interest')
ON CONFLICT (version) DO NOTHING;
