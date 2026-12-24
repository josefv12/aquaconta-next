-- 0022: retain tombstones for records removed from the Biofloc source.
ALTER TABLE integration_source_records
  ADD COLUMN IF NOT EXISTS last_seen_sync_run_id UUID
    REFERENCES integration_sync_runs(id),
  ADD COLUMN IF NOT EXISTS source_deleted_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS idx_integration_source_active
  ON integration_source_records(business_id,source_system,source_entity)
  WHERE source_deleted_at IS NULL;

INSERT INTO schema_migrations(version,name)
VALUES ('0022','biofloc_source_record_tombstones')
ON CONFLICT (version) DO NOTHING;
