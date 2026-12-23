-- 0013: separate financing interest from bank fees in the management chart.
-- Existing business charts receive the new posting account without changing balances.
UPDATE chart_accounts
SET name='Comisiones y gastos bancarios'
WHERE code='6120' AND nature='EXPENSE';

INSERT INTO chart_accounts(business_id,code,name,nature,parent_id,is_control,allow_posting)
SELECT b.id,'6125','Intereses de obligaciones financieras','EXPENSE',parent.id,FALSE,TRUE
FROM businesses b
JOIN chart_accounts parent ON parent.business_id=b.id AND parent.code='61'
WHERE NOT EXISTS (
  SELECT 1 FROM chart_accounts existing
  WHERE existing.business_id=b.id AND existing.code='6125'
);

INSERT INTO account_templates(template_version,code,name,nature,parent_code,allow_posting,display_order)
VALUES ('AQUA-1','6125','Intereses de obligaciones financieras','EXPENSE','61',TRUE,370)
ON CONFLICT (template_version,code) DO UPDATE
SET name=EXCLUDED.name,nature=EXCLUDED.nature,parent_code=EXCLUDED.parent_code,
    allow_posting=EXCLUDED.allow_posting,display_order=EXCLUDED.display_order;

UPDATE account_templates
SET name='Comisiones y gastos bancarios'
WHERE template_version='AQUA-1' AND code='6120';

INSERT INTO schema_migrations(version,name)
VALUES ('0013','separate_loan_interest_account')
ON CONFLICT (version) DO NOTHING;
