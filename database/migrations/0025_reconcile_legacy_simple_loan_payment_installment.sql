-- 0025: reconcile legacy first loan payment rows with their recorded cash and interest entries.
-- Some pre-schedule payment rows were saved without an installment number and with
-- principal_amount incorrectly copied from the original principal. Only backfill a row
-- when its first-payment date, remaining principal, cash outflow and interest expense
-- independently reconcile. Never change the total paid or the loan's outstanding balance.
WITH candidates AS (
    SELECT
        p.id,
        p.loan_id,
        (p.amount - p.interest_amount - p.grace_interest_amount)::numeric(18,2) AS inferred_principal,
        l.principal_amount,
        l.outstanding_balance,
        l.first_payment_date,
        p.payment_date,
        p.cash_location,
        p.amount,
        p.interest_amount,
        p.grace_interest_amount,
        COUNT(*) OVER (PARTITION BY p.loan_id) AS payment_count
    FROM simple_loan_payments p
    JOIN simple_loans l ON l.id = p.loan_id
    WHERE p.installment_number IS NULL
)
UPDATE simple_loan_payments p
SET principal_amount = c.inferred_principal,
    installment_number = 1
FROM candidates c
WHERE p.id = c.id
  AND c.payment_count = 1
  AND c.payment_date = c.first_payment_date
  AND c.inferred_principal > 0
  AND c.inferred_principal = c.principal_amount - c.outstanding_balance
  AND EXISTS (
      SELECT 1
      FROM simple_cash_movements m
      WHERE m.business_id = (SELECT business_id FROM simple_loans WHERE id = c.loan_id)
        AND m.movement_type = 'EXPENSE'
        AND m.cash_location = c.cash_location
        AND m.amount = c.amount
        AND m.movement_date = c.payment_date
        AND m.description = 'Pago de préstamo (capital e intereses)'
  )
  AND (
      c.interest_amount + c.grace_interest_amount = 0
      OR EXISTS (
          SELECT 1
          FROM financial_transactions t
          JOIN financial_categories fc ON fc.id = t.category_id
          JOIN simple_loans l ON l.id = c.loan_id
          WHERE t.business_id = l.business_id
            AND t.transaction_type = 'EXPENSE'
            AND t.amount = c.interest_amount + c.grace_interest_amount
            AND t.transaction_date = c.payment_date
            AND t.description = 'Intereses del préstamo: ' || l.description
            AND fc.name = 'Intereses y financiación'
      )
  );

INSERT INTO schema_migrations(version,name)
VALUES ('0025','reconcile_legacy_simple_loan_payment_installment')
ON CONFLICT (version) DO NOTHING;
