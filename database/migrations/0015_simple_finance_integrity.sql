-- 0015: enforce consistency in simple finance balances and budget lines.
CREATE UNIQUE INDEX IF NOT EXISTS uq_simple_budget_line_scope
 ON simple_budget_lines(budget_id,category_id,month,COALESCE(cycle_external_id,''));
ALTER TABLE financial_transactions
 ADD CONSTRAINT ck_simple_transaction_settlement_state
 CHECK (
   (status='PENDING' AND paid_amount=0) OR
   (status='PARTIAL' AND paid_amount>0 AND paid_amount<amount) OR
   (status='PAID' AND paid_amount=amount) OR
   status='CANCELLED'
 );
ALTER TABLE simple_loans
 ADD CONSTRAINT ck_simple_loan_balance_state
 CHECK ((status='ACTIVE' AND outstanding_balance>0) OR (status='PAID' AND outstanding_balance=0));
INSERT INTO schema_migrations(version,name)
VALUES ('0015','simple_finance_integrity_constraints')
ON CONFLICT (version) DO NOTHING;
