-- 0047: AquaConta-owned financial detail for inventory purchases.
-- Existing Biofloc purchases are linked to their already-recorded AquaConta expense;
-- future purchases are created directly in AquaConta with product lines. Biofloc
-- remains the sole owner of physical stock and stock movements.

CREATE TABLE IF NOT EXISTS inventory_purchase_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE RESTRICT,
    transaction_id UUID NOT NULL REFERENCES financial_transactions(id) ON DELETE RESTRICT,
    source_product_id TEXT NOT NULL,
    product_code TEXT NOT NULL,
    product_name TEXT NOT NULL,
    unit TEXT NOT NULL,
    quantity NUMERIC(18,4) NOT NULL CHECK (quantity > 0),
    unit_cost NUMERIC(18,4) NOT NULL CHECK (unit_cost >= 0),
    line_total NUMERIC(18,2) NOT NULL CHECK (line_total >= 0),
    source_purchase_id TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT uq_inventory_purchase_item_product
        UNIQUE (business_id, transaction_id, source_product_id)
);

CREATE INDEX IF NOT EXISTS ix_inventory_purchase_items_business_product
    ON inventory_purchase_items (business_id, source_product_id);

CREATE OR REPLACE FUNCTION validate_inventory_purchase_item_business()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM financial_transactions t
        WHERE t.id=NEW.transaction_id
          AND t.business_id=NEW.business_id
          AND t.transaction_type='EXPENSE'
    ) THEN
        RAISE EXCEPTION 'Inventory purchase item must reference an expense from the same business'
            USING ERRCODE='23514';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_validate_inventory_purchase_item_business
    ON inventory_purchase_items;
CREATE TRIGGER trg_validate_inventory_purchase_item_business
BEFORE INSERT OR UPDATE ON inventory_purchase_items
FOR EACH ROW EXECUTE FUNCTION validate_inventory_purchase_item_business();

CREATE OR REPLACE FUNCTION prevent_inventory_purchase_transaction_change()
RETURNS trigger
LANGUAGE plpgsql
AS $$
BEGIN
    IF EXISTS (
        SELECT 1 FROM inventory_purchase_items i
        WHERE i.business_id=OLD.business_id AND i.transaction_id=OLD.id
    ) AND (
        NEW.category_id IS DISTINCT FROM OLD.category_id
        OR NEW.transaction_type IS DISTINCT FROM OLD.transaction_type
        OR NEW.amount IS DISTINCT FROM OLD.amount
        OR NEW.transaction_date IS DISTINCT FROM OLD.transaction_date
        OR (NEW.status='CANCELLED' AND OLD.status<>'CANCELLED')
    ) THEN
        RAISE EXCEPTION 'Inventory purchase financial details cannot be changed or cancelled before inventory reconciliation'
            USING ERRCODE='55000';
    END IF;
    RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_prevent_inventory_purchase_transaction_change
    ON financial_transactions;
CREATE TRIGGER trg_prevent_inventory_purchase_transaction_change
BEFORE UPDATE OF category_id,transaction_type,amount,transaction_date,status
ON financial_transactions
FOR EACH ROW EXECUTE FUNCTION prevent_inventory_purchase_transaction_change();

-- Automatically link unambiguous historical Biofloc purchases to their existing
-- AquaConta expense. The transaction must match date, total and product category.
WITH purchase_info AS (
    SELECT
        p.business_id,
        p.source_external_id,
        (p.payload->>'fecha')::date AS purchase_date,
        (p.payload->>'total')::numeric AS purchase_total,
        MIN(CASE
            WHEN upper(product.payload->>'codigo') LIKE 'AL-%' THEN 'Alimento'
            WHEN upper(product.payload->>'codigo') LIKE 'A-%' THEN 'Alevinos'
            WHEN upper(product.payload->>'codigo') LIKE 'BF-%' THEN 'Insumos de biofloc'
        END) AS category_name,
        COUNT(DISTINCT CASE
            WHEN upper(product.payload->>'codigo') LIKE 'AL-%' THEN 'Alimento'
            WHEN upper(product.payload->>'codigo') LIKE 'A-%' THEN 'Alevinos'
            WHEN upper(product.payload->>'codigo') LIKE 'BF-%' THEN 'Insumos de biofloc'
        END) AS category_count
    FROM integration_source_records p
    CROSS JOIN LATERAL jsonb_array_elements(COALESCE(p.payload->'detalles','[]'::jsonb)) detail
    JOIN integration_source_records product
      ON product.business_id=p.business_id
     AND product.source_system='BIOFLOC_ERP'
     AND product.source_entity='inventory_stock'
     AND product.source_external_id=detail->>'producto_id'
     AND product.source_deleted_at IS NULL
    WHERE p.source_system='BIOFLOC_ERP'
      AND p.source_entity='purchases'
      AND p.source_deleted_at IS NULL
    GROUP BY p.business_id,p.source_external_id,p.payload->>'fecha',p.payload->>'total'
),
candidates AS (
    SELECT
        p.business_id,
        p.source_external_id,
        t.id AS financial_transaction_id,
        COUNT(*) OVER (PARTITION BY p.business_id,p.source_external_id) AS purchase_match_count,
        COUNT(*) OVER (PARTITION BY t.business_id,t.id) AS transaction_match_count
    FROM purchase_info p
    JOIN financial_transactions t
      ON t.business_id=p.business_id
     AND t.transaction_type='EXPENSE'
     AND t.status<>'CANCELLED'
     AND t.transaction_date=p.purchase_date
     AND t.amount=p.purchase_total
    JOIN financial_categories c
      ON c.id=t.category_id
     AND c.business_id=t.business_id
     AND c.name=p.category_name
    WHERE p.category_count=1
)
INSERT INTO biofloc_purchase_financial_links(
    business_id,biofloc_purchase_id,financial_transaction_id
)
SELECT business_id,source_external_id,financial_transaction_id
FROM candidates
WHERE purchase_match_count=1 AND transaction_match_count=1
ON CONFLICT DO NOTHING;

-- Store the historical product detail in AquaConta so the same model is used
-- for both old and future purchases. Preserve the original transaction creation
-- date to keep historical report cutoffs stable.
INSERT INTO inventory_purchase_items(
    business_id,transaction_id,source_product_id,product_code,product_name,
    unit,quantity,unit_cost,line_total,source_purchase_id,created_at
)
SELECT
    l.business_id,
    l.financial_transaction_id,
    detail->>'producto_id',
    COALESCE(product.payload->>'codigo','BIOFLOC-'||(detail->>'producto_id')),
    COALESCE(product.payload->>'nombre','Producto Biofloc '||(detail->>'producto_id')),
    COALESCE(product.payload->>'unidad_comercial',product.payload->>'unidad','und'),
    (detail->>'cantidad')::numeric,
    (detail->>'precio_unitario')::numeric,
    (detail->>'subtotal')::numeric,
    p.source_external_id,
    t.created_at
FROM biofloc_purchase_financial_links l
JOIN integration_source_records p
  ON p.business_id=l.business_id
 AND p.source_system='BIOFLOC_ERP'
 AND p.source_entity='purchases'
 AND p.source_external_id=l.biofloc_purchase_id
 AND p.source_deleted_at IS NULL
JOIN financial_transactions t
  ON t.id=l.financial_transaction_id
 AND t.business_id=l.business_id
CROSS JOIN LATERAL jsonb_array_elements(COALESCE(p.payload->'detalles','[]'::jsonb)) detail
JOIN integration_source_records product
  ON product.business_id=l.business_id
 AND product.source_system='BIOFLOC_ERP'
 AND product.source_entity='inventory_stock'
 AND product.source_external_id=detail->>'producto_id'
 AND product.source_deleted_at IS NULL
ON CONFLICT (business_id,transaction_id,source_product_id) DO NOTHING;

INSERT INTO schema_migrations(version,name)
VALUES ('0047','financial_inventory_purchase_items')
ON CONFLICT (version) DO NOTHING;
