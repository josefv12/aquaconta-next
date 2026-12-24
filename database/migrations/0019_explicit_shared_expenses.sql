ALTER TABLE financial_transactions
    ADD COLUMN IF NOT EXISTS is_shared_expense BOOLEAN NOT NULL DEFAULT FALSE;
