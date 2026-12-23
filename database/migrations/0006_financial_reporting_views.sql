-- 0006: read models for accounting ledger and cycle reporting
CREATE OR REPLACE VIEW v_financial_ledger AS
SELECT
 v.business_id,
 v.id AS voucher_id,
 v.voucher_number,
 v.voucher_type,
 v.voucher_date,
 date_trunc('month', v.voucher_date)::date AS period_month,
 v.description AS voucher_description,
 v.status AS voucher_status,
 jl.id AS journal_line_id,
 jl.line_number,
 ca.id AS account_id,
 ca.code AS account_code,
 ca.name AS account_name,
 ca.nature AS account_nature,
 tp.id AS third_party_id,
 tp.legal_name AS third_party_name,
 jl.description AS line_description,
 jl.cycle_external_id,
 jl.tank_external_id,
 jl.debit,
 jl.credit
FROM vouchers v
JOIN journal_lines jl ON jl.voucher_id = v.id
JOIN chart_accounts ca ON ca.id = jl.account_id
LEFT JOIN third_parties tp ON tp.id = jl.third_party_id
WHERE v.status = 'POSTED';

CREATE OR REPLACE VIEW v_monthly_account_balances AS
SELECT
 business_id,
 date_trunc('month', voucher_date)::date AS period_month,
 account_id,
 account_code,
 account_name,
 account_nature,
 SUM(debit)::numeric(18,2) AS total_debit,
 SUM(credit)::numeric(18,2) AS total_credit,
 CASE
   WHEN account_nature IN ('ASSET','COST','EXPENSE') THEN SUM(debit-credit)
   ELSE SUM(credit-debit)
 END::numeric(18,2) AS closing_balance
FROM v_financial_ledger
GROUP BY business_id,date_trunc('month',voucher_date)::date,account_id,account_code,account_name,account_nature;

CREATE OR REPLACE VIEW v_cycle_monthly_results AS
SELECT
 business_id,
 cycle_external_id,
 date_trunc('month', voucher_date)::date AS period_month,
 SUM(CASE WHEN account_nature='INCOME' THEN credit-debit ELSE 0 END)::numeric(18,2) AS income,
 SUM(CASE WHEN account_nature='COST' THEN debit-credit ELSE 0 END)::numeric(18,2) AS production_cost,
 SUM(CASE WHEN account_nature='EXPENSE' THEN debit-credit ELSE 0 END)::numeric(18,2) AS operating_expenses,
 SUM(CASE
   WHEN account_nature='INCOME' THEN credit-debit
   WHEN account_nature IN ('COST','EXPENSE') THEN -(debit-credit)
   ELSE 0
 END)::numeric(18,2) AS operating_result
FROM v_financial_ledger
WHERE cycle_external_id IS NOT NULL
GROUP BY business_id,cycle_external_id,date_trunc('month',voucher_date)::date;

CREATE OR REPLACE VIEW v_monthly_cash_flow AS
SELECT
 business_id,
 date_trunc('month', payment_date)::date AS period_month,
 SUM(CASE WHEN payment_type='COLLECTION' THEN amount ELSE 0 END)::numeric(18,2) AS cash_collections,
 SUM(CASE WHEN payment_type='DISBURSEMENT' THEN amount ELSE 0 END)::numeric(18,2) AS cash_disbursements,
 SUM(CASE WHEN payment_type='COLLECTION' THEN amount ELSE -amount END)::numeric(18,2) AS net_cash_flow
FROM payments
GROUP BY business_id,date_trunc('month',payment_date)::date;

INSERT INTO schema_migrations(version,name)
VALUES ('0006','financial_reporting_views')
ON CONFLICT (version) DO NOTHING;
