-- 0046: explicit, auditable one-to-one links between Biofloc purchases and AquaConta expenses.
CREATE TABLE IF NOT EXISTS biofloc_purchase_financial_links (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE RESTRICT,
    biofloc_purchase_id TEXT NOT NULL,
    financial_transaction_id UUID NOT NULL REFERENCES financial_transactions(id) ON DELETE RESTRICT,
    linked_by UUID REFERENCES app_users(id) ON DELETE RESTRICT,
    linked_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_biofloc_purchase_financial_links_purchase
        UNIQUE (business_id, biofloc_purchase_id),
    CONSTRAINT uq_biofloc_purchase_financial_links_transaction
        UNIQUE (business_id, financial_transaction_id)
);

CREATE INDEX IF NOT EXISTS ix_biofloc_purchase_financial_links_transaction
    ON biofloc_purchase_financial_links(financial_transaction_id);

CREATE OR REPLACE FUNCTION validate_biofloc_purchase_financial_link()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM financial_transactions t
        WHERE t.id=NEW.financial_transaction_id
          AND t.business_id=NEW.business_id
          AND t.transaction_type='EXPENSE'
    ) THEN
        RAISE EXCEPTION 'Biofloc purchase link must reference an expense from the same business'
            USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_biofloc_purchase_financial_link
    ON biofloc_purchase_financial_links;
CREATE TRIGGER trg_validate_biofloc_purchase_financial_link
BEFORE INSERT OR UPDATE ON biofloc_purchase_financial_links
FOR EACH ROW EXECUTE FUNCTION validate_biofloc_purchase_financial_link();


CREATE OR REPLACE FUNCTION prevent_linked_biofloc_purchase_financial_change()
RETURNS trigger
LANGUAGE plpgsql
AS $function$
BEGIN
    IF EXISTS (
        SELECT 1 FROM biofloc_purchase_financial_links l
        WHERE l.business_id=OLD.business_id
          AND l.financial_transaction_id=OLD.id
    ) AND (
        NEW.category_id IS DISTINCT FROM OLD.category_id
        OR NEW.transaction_type IS DISTINCT FROM OLD.transaction_type
        OR NEW.amount IS DISTINCT FROM OLD.amount
        OR NEW.transaction_date IS DISTINCT FROM OLD.transaction_date
    ) THEN
        RAISE EXCEPTION 'A financial transaction linked to a Biofloc purchase cannot change its category, type, amount or date'
            USING ERRCODE='55000';
    END IF;
    RETURN NEW;
END;
$function$;

DROP TRIGGER IF EXISTS trg_prevent_linked_biofloc_purchase_financial_change
    ON financial_transactions;
CREATE TRIGGER trg_prevent_linked_biofloc_purchase_financial_change
BEFORE UPDATE OF category_id,transaction_type,amount,transaction_date
ON financial_transactions
FOR EACH ROW EXECUTE FUNCTION prevent_linked_biofloc_purchase_financial_change();

INSERT INTO schema_migrations(version,name)
VALUES ('0046','biofloc_purchase_financial_links')
ON CONFLICT (version) DO NOTHING;
