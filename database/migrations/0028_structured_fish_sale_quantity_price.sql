-- 0028: structured fish-sale quantity and unit price on simple finance transactions.
ALTER TABLE financial_transactions
  ADD COLUMN quantity_kg NUMERIC(14,3),
  ADD COLUMN unit_price_per_kg NUMERIC(14,2);

ALTER TABLE financial_transactions
  ADD CONSTRAINT ck_financial_transaction_sale_quantity_price
  CHECK (
    (quantity_kg IS NULL AND unit_price_per_kg IS NULL)
    OR (
      quantity_kg IS NOT NULL AND quantity_kg > 0
      AND unit_price_per_kg IS NOT NULL AND unit_price_per_kg > 0
      AND ROUND(quantity_kg * unit_price_per_kg, 2) = amount
    )
  );

INSERT INTO schema_migrations(version,name)
VALUES ('0028','structured_fish_sale_quantity_price')
ON CONFLICT (version) DO NOTHING;
