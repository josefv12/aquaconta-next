-- Backfill installment-level interest accruals for loans created before migration 0040.
-- Preserve existing payments and only create missing obligations for unpaid installments.

UPDATE financial_transactions t
SET simple_loan_id = p.loan_id,
    simple_loan_installment_number = p.installment_number,
    updated_at = now()
FROM simple_loan_payments p
JOIN simple_loans l ON l.id = p.loan_id
WHERE p.financial_transaction_id = t.id
  AND p.installment_number IS NOT NULL
  AND p.reversed_at IS NULL
  AND t.business_id = l.business_id
  AND t.transaction_type = 'EXPENSE'
  AND t.status = 'PAID'
  AND t.simple_loan_id IS NULL
  AND t.amount = (p.interest_amount + p.grace_interest_amount);

DO $$
DECLARE
    loan_row RECORD;
    category_id UUID;
    paid_numbers INTEGER[];
    remaining_numbers INTEGER[];
    remaining_count INTEGER;
    installment_number INTEGER;
    item_index INTEGER;
    monthly_rate NUMERIC;
    factor NUMERIC;
    installment_amount NUMERIC;
    principal_balance NUMERIC;
    interest_amount NUMERIC;
    calc_principal_amount NUMERIC;
    deferred_interest NUMERIC;
    interest_due NUMERIC;
    due_on DATE;
BEGIN
    FOR loan_row IN
        SELECT id, business_id, lender_name, description, principal_amount,
               outstanding_balance, annual_interest_rate, start_date,
               installments_count, grace_period_months, grace_interest_pending
        FROM simple_loans
        WHERE status = 'ACTIVE'
          AND (outstanding_balance > 0 OR grace_interest_pending > 0)
        ORDER BY start_date, id
    LOOP
        SELECT COALESCE(
            array_agg(DISTINCT p.installment_number ORDER BY p.installment_number)
                FILTER (WHERE p.installment_number IS NOT NULL),
            ARRAY[]::INTEGER[]
        )
        INTO paid_numbers
        FROM simple_loan_payments p
        WHERE p.loan_id = loan_row.id AND p.reversed_at IS NULL;

        remaining_numbers := ARRAY[]::INTEGER[];
        FOR installment_number IN 1..loan_row.installments_count LOOP
            IF NOT (installment_number = ANY(paid_numbers)) THEN
                remaining_numbers := array_append(remaining_numbers, installment_number);
            END IF;
        END LOOP;

        remaining_count := cardinality(remaining_numbers);
        IF remaining_count = 0 THEN
            CONTINUE;
        END IF;

        SELECT id INTO category_id
        FROM financial_categories
        WHERE business_id = loan_row.business_id
          AND name = 'Intereses y financiación'
          AND category_type = 'EXPENSE'
          AND is_active = TRUE
        ORDER BY created_at, id
        LIMIT 1;

        IF category_id IS NULL THEN
            INSERT INTO financial_categories(business_id, name, category_type, is_default)
            VALUES (loan_row.business_id, 'Intereses y financiación', 'EXPENSE', TRUE)
            RETURNING id INTO category_id;
        END IF;

        monthly_rate := CASE
            WHEN loan_row.annual_interest_rate = 0 THEN 0
            ELSE power(1 + loan_row.annual_interest_rate / 100, 1.0 / 12.0) - 1
        END;
        principal_balance := round(loan_row.outstanding_balance, 2);

        IF monthly_rate = 0 THEN
            installment_amount := round(principal_balance / remaining_count, 2);
        ELSE
            factor := power(1 + monthly_rate, remaining_count);
            installment_amount := round(
                principal_balance * monthly_rate * factor / (factor - 1),
                2
            );
        END IF;

        FOR item_index IN 1..remaining_count LOOP
            installment_number := remaining_numbers[item_index];
            interest_amount := round(principal_balance * monthly_rate, 2);
            calc_principal_amount := round(installment_amount - interest_amount, 2);

            IF item_index = remaining_count OR calc_principal_amount > principal_balance THEN
                calc_principal_amount := principal_balance;
            END IF;

            deferred_interest := 0;
            IF item_index = 1 THEN
                deferred_interest := round(loan_row.grace_interest_pending, 2);
            END IF;

            interest_due := round(interest_amount + deferred_interest, 2);
            due_on := (
                loan_row.start_date
                + make_interval(months => loan_row.grace_period_months + installment_number)
            )::DATE;

            IF interest_due > 0 THEN
                INSERT INTO financial_transactions(
                    business_id, category_id, transaction_type, description,
                    amount, transaction_date, due_date, third_party_name,
                    status, paid_amount, simple_loan_id, simple_loan_installment_number
                )
                VALUES (
                    loan_row.business_id, category_id, 'EXPENSE',
                    'Intereses del préstamo: ' || loan_row.description,
                    interest_due, due_on, due_on, loan_row.lender_name,
                    'PENDING', 0, loan_row.id, installment_number
                )
                ON CONFLICT (simple_loan_id, simple_loan_installment_number)
                    WHERE simple_loan_id IS NOT NULL
                DO NOTHING;
            END IF;

            principal_balance := greatest(0, round(principal_balance - calc_principal_amount, 2));
        END LOOP;

        category_id := NULL;
    END LOOP;
END $$;

INSERT INTO schema_migrations(version, name)
VALUES ('0045', 'backfill_legacy_loan_interest_accruals')
ON CONFLICT (version) DO NOTHING;
