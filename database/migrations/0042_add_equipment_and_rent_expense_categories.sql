INSERT INTO financial_categories (business_id, name, category_type, is_default, is_active)
SELECT b.id, v.name, 'EXPENSE', true, true
FROM businesses b
CROSS JOIN (VALUES ('Equipos'), ('Arriendo')) AS v(name)
WHERE NOT EXISTS (
    SELECT 1
    FROM financial_categories c
    WHERE c.business_id = b.id
      AND c.category_type = 'EXPENSE'
      AND lower(c.name) = lower(v.name)
);
