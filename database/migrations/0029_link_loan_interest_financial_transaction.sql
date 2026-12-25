-- 0029: link loan interest expense recognition to its originating loan payment.
-- This makes historical accounts-payable reconstruction aware of loan interest
-- even though the cash ledger stores the full principal + interest payment.
ALTER TABLE simple_loan_payments
  ADD COLUMN financial_transaction_id UUID
  REFERENCES financial_transactions(id) ON DELETE RESTRICT;

WITH matched_transactions AS (
  SELECT
    lp.id AS payment_id,
    (ARRAY_AGG(ft.id))[1] AS transaction_id
  FROM simple_loan_payments lp
  JOIN simple_loans l ON l.id = lp.loan_id
  JOIN financial_transactions ft
    ON ft.business_id = l.business_id
   AND ft.transaction_type = 'EXPENSE'
   AND ft.description = 'Intereses del préstamo: ' || l.description
   AND ft.transaction_date = lp.payment_date
   AND ft.amount = lp.interest_amount + lp.grace_interest_amount
  WHERE lp.interest_amount + lp.grace_interest_amount > 0
  GROUP BY lp.id
  HAVING COUNT(ft.id) = 1
)
UPDATE simple_loan_payments lp
SET financial_transaction_id = matched_transactions.transaction_id
FROM matched_transactions
WHERE lp.id = matched_transactions.payment_id;

CREATE UNIQUE INDEX uq_simple_loan_payments_financial_transaction
  ON simple_loan_payments(financial_transaction_id)
  WHERE financial_transaction_id IS NOT NULL;

INSERT INTO schema_migrations(version, name)
VALUES ('0029', 'link_loan_interest_financial_transaction')
ON CONFLICT (version) DO NOTHING;
