-- 0024: persist cancellation metadata and permit its explicit audit action.
ALTER TABLE financial_transactions
  ADD COLUMN IF NOT EXISTS cancelled_at TIMESTAMPTZ,
  ADD COLUMN IF NOT EXISTS cancelled_by UUID REFERENCES app_users(id);

ALTER TABLE audit_events
  DROP CONSTRAINT IF EXISTS audit_events_action_check;

ALTER TABLE audit_events
  ADD CONSTRAINT audit_events_action_check
  CHECK (action IN ('INSERT','UPDATE','DELETE','CANCELLED'));

-- Recover cancellation timestamps and actors from the existing immutable audit trail.
WITH latest_cancellations AS (
  SELECT DISTINCT ON (entity_id)
         entity_id, occurred_at, actor_user_id
  FROM audit_events
  WHERE entity_type='financial_transaction'
    AND action='CANCELLED'
    AND entity_id IS NOT NULL
  ORDER BY entity_id, occurred_at DESC
)
UPDATE financial_transactions t
SET cancelled_at=c.occurred_at,
    cancelled_by=c.actor_user_id
FROM latest_cancellations c
WHERE t.id=c.entity_id
  AND t.status='CANCELLED'
  AND t.cancelled_at IS NULL;

CREATE INDEX IF NOT EXISTS idx_financial_transactions_cancelled_at
  ON financial_transactions(business_id,cancelled_at)
  WHERE status='CANCELLED';

INSERT INTO schema_migrations(version,name)
VALUES ('0024','financial_transaction_cancellation_history')
ON CONFLICT (version) DO NOTHING;
