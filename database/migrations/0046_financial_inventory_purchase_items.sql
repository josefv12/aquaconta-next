-- Financial purchase detail for AquaConta inventory.
-- This table records only the financial purchase detail; physical stock remains in Biofloc.

CREATE TABLE IF NOT EXISTS inventory_purchase_items (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    business_id UUID NOT NULL REFERENCES businesses(id) ON DELETE CASCADE,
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
    UNIQUE (business_id, transaction_id, source_product_id)
);

CREATE INDEX IF NOT EXISTS ix_inventory_purchase_items_business_product
    ON inventory_purchase_items (business_id, source_product_id);

-- Reconstruct the three existing purchase details from the already-synchronized
-- Biofloc purchase records. No financial transaction, payment, cash movement,
-- stock movement, or production cost is inserted or changed.
INSERT INTO inventory_purchase_items (
    business_id, transaction_id, source_product_id, product_code, product_name,
    unit, quantity, unit_cost, line_total, source_purchase_id, created_at
)
SELECT
    r.business_id,
    t.id,
    detail->>'producto_id',
    COALESCE(stock.payload->>'codigo', 'BIOFLOC-' || (detail->>'producto_id')),
    COALESCE(stock.payload->>'nombre', 'Producto Biofloc ' || (detail->>'producto_id')),
    COALESCE(stock.payload->>'unidad_comercial', stock.payload->>'unidad', 'und'),
    (detail->>'cantidad')::numeric,
    (detail->>'precio_unitario')::numeric,
    (detail->>'subtotal')::numeric,
    r.source_external_id,
    t.created_at
FROM integration_source_records r
CROSS JOIN LATERAL jsonb_array_elements(COALESCE(r.payload->'detalles', '[]'::jsonb)) detail
JOIN financial_transactions t
  ON t.business_id = r.business_id
 AND t.transaction_date = (r.payload->>'fecha')::date
 AND t.amount = (r.payload->>'total')::numeric
 AND t.transaction_type = 'EXPENSE'
JOIN financial_categories c
  ON c.id = t.category_id
 AND c.business_id = t.business_id
 AND c.name = CASE r.source_external_id
     WHEN '4' THEN 'Insumos de biofloc'
     WHEN '5' THEN 'Alimento'
     WHEN '6' THEN 'Alevinos'
     ELSE '__NO_MATCH__'
 END
LEFT JOIN integration_source_records stock
  ON stock.business_id = r.business_id
 AND stock.source_system = 'BIOFLOC_ERP'
 AND stock.source_entity = 'inventory_stock'
 AND stock.source_external_id = detail->>'producto_id'
 AND stock.source_deleted_at IS NULL
WHERE r.source_system = 'BIOFLOC_ERP'
  AND r.source_entity = 'purchases'
  AND r.source_deleted_at IS NULL
  AND r.source_external_id IN ('4','5','6')
ON CONFLICT (business_id, transaction_id, source_product_id) DO NOTHING;

INSERT INTO schema_migrations(version, name)
VALUES ('0046', 'financial_inventory_purchase_items')
ON CONFLICT (version) DO NOTHING;
