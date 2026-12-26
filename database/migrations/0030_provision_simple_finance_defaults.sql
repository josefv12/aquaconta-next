-- Provision simple-finance defaults once for existing businesses.
-- Runtime GET endpoints remain read-only; new businesses are provisioned by the API.
INSERT INTO financial_categories(business_id,name,category_type,is_default)
SELECT b.id, defaults.name, defaults.category_type, TRUE
FROM businesses b
CROSS JOIN (VALUES
  ('Venta de pescado','INCOME'),
  ('Otros ingresos','INCOME'),
  ('Alimento','EXPENSE'),
  ('Alevinos','EXPENSE'),
  ('Insumos de biofloc','EXPENSE'),
  ('Energía','EXPENSE'),
  ('Mano de obra','EXPENSE'),
  ('Sanidad y manejo','EXPENSE'),
  ('Mantenimiento','EXPENSE'),
  ('Transporte','EXPENSE'),
  ('Administración','EXPENSE'),
  ('Intereses y financiación','EXPENSE'),
  ('Otros gastos','EXPENSE')
) AS defaults(name,category_type)
ON CONFLICT (business_id,category_type,name) DO NOTHING;

INSERT INTO simple_cash_accounts(business_id,account_type,name)
SELECT b.id, defaults.account_type, defaults.name
FROM businesses b
CROSS JOIN (VALUES
  ('CASH','Caja principal'),
  ('BANK','Cuenta bancaria principal')
) AS defaults(account_type,name)
ON CONFLICT (business_id,account_type) DO NOTHING;

INSERT INTO schema_migrations(version, name)
VALUES ('0030', 'provision_simple_finance_defaults')
ON CONFLICT (version) DO NOTHING;
