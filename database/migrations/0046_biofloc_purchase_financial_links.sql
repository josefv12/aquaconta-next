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

INSERT INTO schema_migrations(version,name)
VALUES ('0046','biofloc_purchase_financial_links')
ON CONFLICT (version) DO NOTHING;
