-- 0032: reconcile historical loan cash movements only when the match is one-to-one.
-- Every candidate must be unique from both directions; ambiguous rows remain untouched.
WITH candidates AS (
  SELECT
    m.id AS movement_id,
    l.id AS loan_id,
    COUNT(*) OVER (PARTITION BY m.id) AS movement_matches,
    COUNT(*) OVER (PARTITION BY l.id) AS loan_matches
  FROM simple_cash_movements m
  JOIN simple_loans l
    ON l.business_id = m.business_id
   AND m.movement_type = 'INCOME'
   AND m.movement_date = l.start_date
   AND m.amount = l.principal_amount
   AND m.description = 'Desembolso de préstamo: ' || l.description
  WHERE m.loan_id IS NULL
    AND m.loan_payment_id IS NULL
)
UPDATE simple_cash_movements m
SET loan_id = c.loan_id
FROM candidates c
WHERE m.id = c.movement_id
  AND c.movement_matches = 1
  AND c.loan_matches = 1;

WITH candidates AS (
  SELECT
    m.id AS movement_id,
    lp.id AS payment_id,
    COUNT(*) OVER (PARTITION BY m.id) AS movement_matches,
    COUNT(*) OVER (PARTITION BY lp.id) AS payment_matches
  FROM simple_cash_movements m
  JOIN simple_loan_payments lp
    ON m.business_id = (SELECT l.business_id FROM simple_loans l WHERE l.id = lp.loan_id)
   AND m.movement_type = 'EXPENSE'
   AND m.movement_date = lp.payment_date
   AND m.amount = lp.principal_amount + lp.interest_amount + lp.grace_interest_amount
   AND m.cash_location = lp.cash_location
   AND m.description IN ('Pago de préstamo (capital e intereses)', 'Pago de préstamo')
  WHERE m.loan_id IS NULL
    AND m.loan_payment_id IS NULL
)
UPDATE simple_cash_movements m
SET loan_payment_id = c.payment_id
FROM candidates c
WHERE m.id = c.movement_id
  AND c.movement_matches = 1
  AND c.payment_matches = 1;

INSERT INTO schema_migrations(version, name)
VALUES ('0032', 'reconcile_unambiguous_loan_cash_movements')
ON CONFLICT (version) DO NOTHING;
