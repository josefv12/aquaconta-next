-- 0033: enforce tenant and ownership consistency for loan-linked cash movements.
CREATE OR REPLACE FUNCTION validate_simple_cash_movement_loan_link()
RETURNS trigger
LANGUAGE plpgsql
AS $$
DECLARE
  linked_business_id UUID;
BEGIN
  IF NEW.loan_id IS NOT NULL THEN
    SELECT business_id INTO linked_business_id
    FROM simple_loans
    WHERE id = NEW.loan_id;

    IF linked_business_id IS NULL OR linked_business_id <> NEW.business_id THEN
      RAISE EXCEPTION 'Loan cash movement must belong to the same business as its loan'
        USING ERRCODE = '23514';
    END IF;
  END IF;

  IF NEW.loan_payment_id IS NOT NULL THEN
    SELECT l.business_id INTO linked_business_id
    FROM simple_loan_payments lp
    JOIN simple_loans l ON l.id = lp.loan_id
    WHERE lp.id = NEW.loan_payment_id;

    IF linked_business_id IS NULL OR linked_business_id <> NEW.business_id THEN
      RAISE EXCEPTION 'Loan payment cash movement must belong to the same business as its loan'
        USING ERRCODE = '23514';
    END IF;
  END IF;

  RETURN NEW;
END;
$$;

CREATE TRIGGER trg_validate_simple_cash_movement_loan_link
BEFORE INSERT OR UPDATE OF business_id, loan_id, loan_payment_id
ON simple_cash_movements
FOR EACH ROW
EXECUTE FUNCTION validate_simple_cash_movement_loan_link();

INSERT INTO schema_migrations(version, name)
VALUES ('0033', 'validate_loan_cash_movement_business_ownership')
ON CONFLICT (version) DO NOTHING;
