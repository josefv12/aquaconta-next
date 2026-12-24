-- 0023: enforce same-business references at the database boundary.
-- These checks complement the existing API scoping and prevent cross-tenant
-- references even when a write bypasses the application layer.

CREATE OR REPLACE FUNCTION validate_financial_tenant_references()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
  related_business UUID;
BEGIN
  IF TG_TABLE_NAME = 'simple_cash_movements' THEN
    IF NEW.transaction_id IS NOT NULL THEN
      SELECT business_id INTO related_business
      FROM financial_transactions WHERE id = NEW.transaction_id;
      IF related_business IS DISTINCT FROM NEW.business_id THEN
        RAISE EXCEPTION 'Cash movement transaction must belong to the same business';
      END IF;
    END IF;
    IF NEW.reversal_of_movement_id IS NOT NULL THEN
      SELECT business_id INTO related_business
      FROM simple_cash_movements WHERE id = NEW.reversal_of_movement_id;
      IF related_business IS DISTINCT FROM NEW.business_id THEN
        RAISE EXCEPTION 'Reversed cash movement must belong to the same business';
      END IF;
    END IF;

  ELSIF TG_TABLE_NAME = 'simple_budget_lines' THEN
    SELECT b.business_id INTO related_business
    FROM simple_budgets b
    JOIN financial_categories c ON c.id = NEW.category_id
    WHERE b.id = NEW.budget_id AND c.business_id = b.business_id;
    IF related_business IS NULL THEN
      RAISE EXCEPTION 'Budget and category must belong to the same business';
    END IF;

  ELSIF TG_TABLE_NAME = 'integration_source_records' THEN
    IF NEW.last_seen_sync_run_id IS NOT NULL THEN
      SELECT business_id INTO related_business
      FROM integration_sync_runs WHERE id = NEW.last_seen_sync_run_id;
      IF related_business IS DISTINCT FROM NEW.business_id THEN
        RAISE EXCEPTION 'Sync run must belong to the same business as its source record';
      END IF;
    END IF;

  ELSIF TG_TABLE_NAME = 'loans' THEN
    IF NEW.third_party_id IS NOT NULL THEN
      SELECT business_id INTO related_business
      FROM third_parties WHERE id = NEW.third_party_id;
      IF related_business IS DISTINCT FROM NEW.business_id THEN
        RAISE EXCEPTION 'Loan lender must belong to the same business';
      END IF;
    END IF;

  ELSIF TG_TABLE_NAME = 'payment_applications' THEN
    SELECT p.business_id INTO related_business
    FROM payments p
    JOIN financial_documents d ON d.id = NEW.financial_document_id
    WHERE p.id = NEW.payment_id AND p.business_id = d.business_id;
    IF related_business IS NULL THEN
      RAISE EXCEPTION 'Payment and financial document must belong to the same business';
    END IF;

  ELSIF TG_TABLE_NAME = 'budget_lines' THEN
    SELECT b.business_id INTO related_business
    FROM budgets b
    JOIN chart_accounts a ON a.id = NEW.account_id
    WHERE b.id = NEW.budget_id AND a.business_id = b.business_id;
    IF related_business IS NULL THEN
      RAISE EXCEPTION 'Budget and account must belong to the same business';
    END IF;

  ELSIF TG_TABLE_NAME = 'cash_accounts' THEN
    IF NEW.ledger_account_id IS NOT NULL THEN
      SELECT business_id INTO related_business
      FROM chart_accounts WHERE id = NEW.ledger_account_id;
      IF related_business IS DISTINCT FROM NEW.business_id THEN
        RAISE EXCEPTION 'Cash account ledger account must belong to the same business';
      END IF;
    END IF;

  ELSIF TG_TABLE_NAME = 'chart_accounts' THEN
    IF NEW.parent_id IS NOT NULL THEN
      SELECT business_id INTO related_business
      FROM chart_accounts WHERE id = NEW.parent_id;
      IF related_business IS DISTINCT FROM NEW.business_id THEN
        RAISE EXCEPTION 'Parent account must belong to the same business';
      END IF;
    END IF;

  ELSIF TG_TABLE_NAME = 'financial_transactions' THEN
    SELECT business_id INTO related_business
    FROM financial_categories WHERE id = NEW.category_id;
    IF related_business IS DISTINCT FROM NEW.business_id THEN
      RAISE EXCEPTION 'Transaction category must belong to the same business';
    END IF;
  END IF;

  RETURN NEW;
END;
$$;

CREATE OR REPLACE FUNCTION validate_payment_business()
RETURNS TRIGGER
LANGUAGE plpgsql
AS $$
DECLARE
  related_business UUID;
BEGIN
  SELECT business_id INTO related_business
  FROM cash_accounts WHERE id = NEW.cash_account_id;
  IF related_business IS DISTINCT FROM NEW.business_id THEN
    RAISE EXCEPTION 'Payment cash account must belong to the same business';
  END IF;

  IF NEW.third_party_id IS NOT NULL THEN
    SELECT business_id INTO related_business
    FROM third_parties WHERE id = NEW.third_party_id;
    IF related_business IS DISTINCT FROM NEW.business_id THEN
      RAISE EXCEPTION 'Payment third party must belong to the same business';
    END IF;
  END IF;

  IF NEW.loan_installment_id IS NOT NULL THEN
    SELECT l.business_id INTO related_business
    FROM loan_installments i
    JOIN loans l ON l.id = i.loan_id
    WHERE i.id = NEW.loan_installment_id;
    IF related_business IS DISTINCT FROM NEW.business_id THEN
      RAISE EXCEPTION 'Payment loan installment must belong to the same business';
    END IF;
  END IF;

  IF NEW.voucher_id IS NOT NULL THEN
    SELECT business_id INTO related_business
    FROM vouchers WHERE id = NEW.voucher_id;
    IF related_business IS DISTINCT FROM NEW.business_id THEN
      RAISE EXCEPTION 'Payment voucher must belong to the same business';
    END IF;
  END IF;

  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_tenant_simple_cash_movements ON simple_cash_movements;
CREATE TRIGGER trg_tenant_simple_cash_movements
BEFORE INSERT OR UPDATE ON simple_cash_movements
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_simple_budget_lines ON simple_budget_lines;
CREATE TRIGGER trg_tenant_simple_budget_lines
BEFORE INSERT OR UPDATE ON simple_budget_lines
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_integration_source_records ON integration_source_records;
CREATE TRIGGER trg_tenant_integration_source_records
BEFORE INSERT OR UPDATE ON integration_source_records
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_loans ON loans;
CREATE TRIGGER trg_tenant_loans
BEFORE INSERT OR UPDATE ON loans
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_payment_applications ON payment_applications;
CREATE TRIGGER trg_tenant_payment_applications
BEFORE INSERT OR UPDATE ON payment_applications
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_budget_lines ON budget_lines;
CREATE TRIGGER trg_tenant_budget_lines
BEFORE INSERT OR UPDATE ON budget_lines
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_cash_accounts ON cash_accounts;
CREATE TRIGGER trg_tenant_cash_accounts
BEFORE INSERT OR UPDATE ON cash_accounts
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_chart_accounts ON chart_accounts;
CREATE TRIGGER trg_tenant_chart_accounts
BEFORE INSERT OR UPDATE ON chart_accounts
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

DROP TRIGGER IF EXISTS trg_tenant_financial_transactions ON financial_transactions;
CREATE TRIGGER trg_tenant_financial_transactions
BEFORE INSERT OR UPDATE ON financial_transactions
FOR EACH ROW EXECUTE FUNCTION validate_financial_tenant_references();

INSERT INTO schema_migrations(version,name)
VALUES ('0023','financial_tenant_reference_integrity')
ON CONFLICT (version) DO NOTHING;
