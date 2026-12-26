""""PostgreSQL migration smoke test.

Runs the complete schema history against the disposable PostgreSQL service in CI.
It is intentionally skipped in local/unit-only runs without TEST_DATABASE_URL.
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

import psycopg
import pytest


TEST_DATABASE_URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(
    not TEST_DATABASE_URL,
    reason="TEST_DATABASE_URL is only provided by the PostgreSQL CI service",
)


def test_all_migrations_apply_to_clean_postgres_and_install_tenant_guards():
    repo_root = Path(__file__).resolve().parents[2]
    migration_dir = repo_root / "database" / "migrations"
    migrations = sorted(migration_dir.glob("[0-9][0-9][0-9][0-9]_*.sql"))
    assert len(migrations) == 34, "Update this smoke test when adding a migration"

    for migration in migrations:
        subprocess.run(
            ["psql", TEST_DATABASE_URL, "-v", "ON_ERROR_STOP=1", "-f", str(migration)],
            check=True,
            capture_output=True,
            text=True,
        )

    with psycopg.connect(TEST_DATABASE_URL) as connection:
        applied = connection.execute(
            "SELECT version FROM schema_migrations ORDER BY version"
        ).fetchall()
        applied_versions = {row[0] for row in applied}
        assert {"0001", "0002", "0005", "0006", "0020", "0021", "0022", "0023", "0024", "0025", "0026", "0027", "0028"} <= applied_versions
        assert applied[-1][0] == "0034"

        columns = connection.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='simple_cash_movements'
            """
        ).fetchall()
        column_names = {row[0] for row in columns}
        assert {"idempotency_key", "reversal_of_movement_id", "loan_id", "loan_payment_id"} <= column_names
        source_columns = connection.execute(
            """SELECT column_name FROM information_schema.columns
               WHERE table_schema='public' AND table_name='integration_source_records'"""
        ).fetchall()
        assert {"last_seen_sync_run_id", "source_deleted_at"} <= {row[0] for row in source_columns}

        reversal_constraint = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid='public.simple_cash_movements'::regclass
              AND conname='ck_simple_cash_movement_signed_reversal'
            """
        ).fetchone()
        assert reversal_constraint is not None
        assert "reversal_of_movement_id" in reversal_constraint[0]

        unique_reversal_index = connection.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='uq_simple_cash_movement_reversal'
            """
        ).fetchone()
        assert unique_reversal_index is not None
        assert "UNIQUE" in unique_reversal_index[0]

        idempotency_index = connection.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='uq_simple_cash_movements_business_idempotency'
            """
        ).fetchone()
        assert idempotency_index is not None
        assert "UNIQUE" in idempotency_index[0]
        assert "idempotency_key" in idempotency_index[0]

        cancellation_columns = connection.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='financial_transactions'
              AND column_name IN ('cancelled_at','cancelled_by')
            """
        ).fetchall()
        assert {row[0] for row in cancellation_columns} == {"cancelled_at", "cancelled_by"}

        audit_action_constraint = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid='public.audit_events'::regclass
              AND conname='audit_events_action_check'
            """
        ).fetchone()
        assert audit_action_constraint is not None
        assert "CANCELLED" in audit_action_constraint[0]

        loan_payment_columns = connection.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='simple_loan_payments'
              AND column_name IN ('principal_amount','interest_amount','installment_number','grace_interest_amount')
            """
        ).fetchall()
        assert {row[0] for row in loan_payment_columns} == {
            "principal_amount", "interest_amount", "installment_number", "grace_interest_amount"
        }
        reversal_columns = {
            row[0]
            for row in connection.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema='public' AND table_name='simple_loan_payments'
                  AND column_name IN ('reversed_at','reversed_by','reversal_reason','reversal_cash_movement_id')
                """
            ).fetchall()
        }
        assert reversal_columns == {
            "reversed_at", "reversed_by", "reversal_reason", "reversal_cash_movement_id"
        }

        loan_payment_transaction_column = connection.execute(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema='public'
              AND table_name='simple_loan_payments'
              AND column_name='financial_transaction_id'
            """
        ).fetchone()
        assert loan_payment_transaction_column is not None

        loan_cash_ownership_trigger = connection.execute(
            """
            SELECT tgname FROM pg_trigger
            WHERE NOT tgisinternal
              AND tgname='trg_validate_simple_cash_movement_loan_link'
            """
        ).fetchone()
        assert loan_cash_ownership_trigger is not None

        loan_cash_link_columns = {
            row[0]
            for row in connection.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public'
                  AND table_name='simple_cash_movements'
                  AND column_name IN ('loan_id','loan_payment_id')
                """
            ).fetchall()
        }
        assert loan_cash_link_columns == {"loan_id", "loan_payment_id"}

        loan_cash_link_fks = {
            row[0]
            for row in connection.execute(
                """
                SELECT constraint_name
                FROM information_schema.table_constraints
                WHERE table_schema='public'
                  AND table_name='simple_cash_movements'
                  AND constraint_type='FOREIGN KEY'
                  AND constraint_name IN (
                    'simple_cash_movements_loan_id_fkey',
                    'simple_cash_movements_loan_payment_id_fkey'
                  )
                """
            ).fetchall()
        }
        assert loan_cash_link_fks == {
            "simple_cash_movements_loan_id_fkey",
            "simple_cash_movements_loan_payment_id_fkey",
        }

        loan_cash_link_check = connection.execute(
            """
            SELECT pg_get_constraintdef(oid)
            FROM pg_constraint
            WHERE conrelid='public.simple_cash_movements'::regclass
              AND conname='ck_simple_cash_movement_loan_link'
            """
        ).fetchone()
        assert loan_cash_link_check is not None
        assert "movement_type" in loan_cash_link_check[0]

        for index_name in (
            "uq_simple_cash_movements_loan_disbursement",
            "uq_simple_cash_movements_loan_payment",
        ):
            link_index = connection.execute(
                "SELECT indexdef FROM pg_indexes WHERE schemaname='public' AND indexname=%s",
                (index_name,),
            ).fetchone()
            assert link_index is not None
            assert "UNIQUE" in link_index[0]

        loan_installment_index = connection.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='uq_simple_loan_payments_installment'
            """
        ).fetchone()
        assert loan_installment_index is not None
        assert "UNIQUE" in loan_installment_index[0]

        loan_payment_transaction_index = connection.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='uq_simple_loan_payments_financial_transaction'
            """
        ).fetchone()
        assert loan_payment_transaction_index is not None
        assert "UNIQUE" in loan_payment_transaction_index[0]

        loan_payment_transaction_fk = connection.execute(
            """
            SELECT constraint_type
            FROM information_schema.table_constraints
            WHERE table_schema='public'
              AND table_name='simple_loan_payments'
              AND constraint_name='simple_loan_payments_financial_transaction_id_fkey'
            """
        ).fetchone()
        assert loan_payment_transaction_fk is not None
        assert loan_payment_transaction_fk[0] == "FOREIGN KEY"

        required_tenant_triggers = {
            "trg_tenant_simple_cash_movements",
            "trg_tenant_simple_budget_lines",
            "trg_tenant_integration_source_records",
            "trg_tenant_loans",
            "trg_tenant_payment_applications",
            "trg_tenant_budget_lines",
            "trg_tenant_cash_accounts",
            "trg_tenant_chart_accounts",
            "trg_tenant_financial_transactions",
        }
        tenant_triggers = connection.execute(
            """
            SELECT tgname FROM pg_trigger
            WHERE NOT tgisinternal
              AND tgname = ANY(%s)
            """,
            (list(required_tenant_triggers),),
        ).fetchall()
        assert required_tenant_triggers <= {row[0] for row in tenant_triggers}

        required_audit_triggers = {
            "trg_audit_financial_transactions",
            "trg_audit_simple_cash_movements",
            "trg_audit_simple_cash_accounts",
            "trg_audit_simple_loans",
            "trg_audit_simple_loan_payments",
            "trg_audit_expense_allocations",
        }
        audit_triggers = connection.execute(
            """
            SELECT tgname FROM pg_trigger
            WHERE NOT tgisinternal
              AND tgname = ANY(%s)
            """,
            (list(required_audit_triggers),),
        ).fetchall()
        assert required_audit_triggers <= {row[0] for row in audit_triggers}

        sale_columns = {
            row[0]
            for row in connection.execute(
                """
                SELECT column_name FROM information_schema.columns
                WHERE table_schema='public' AND table_name='financial_transactions'
                  AND column_name IN ('quantity_kg','unit_price_per_kg')
                """
            ).fetchall()
        }
        assert sale_columns == {"quantity_kg", "unit_price_per_kg"}

        business_a = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Tenant A test') RETURNING id"
        ).fetchone()[0]
        business_b = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Tenant B test') RETURNING id"
        ).fetchone()[0]
        foreign_party = connection.execute(
            """
            INSERT INTO third_parties(business_id,party_type,legal_name)
            VALUES (%s,'CUSTOMER','Foreign tenant test')
            RETURNING id
            """,
            (business_b,),
        ).fetchone()[0]

        with pytest.raises(psycopg.errors.RaiseException):
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO financial_documents(
                      business_id,document_type,third_party_id,issue_date,description,
                      original_amount,balance_amount
                    ) VALUES (%s,'RECEIVABLE',%s,'2026-12-24','Tenant isolation test',100,100)
                    """,
                    (business_a, foreign_party),
                )

        with pytest.raises(psycopg.errors.RaiseException):
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO loans(
                      business_id,third_party_id,lender_name,description,
                      principal_amount,start_date
                    ) VALUES (%s,%s,'Foreign lender','Tenant isolation test',100,'2026-12-24')
                    """,
                    (business_a, foreign_party),
                )

        foreign_sync_run = connection.execute(
            """
            INSERT INTO integration_sync_runs(business_id,source_system,status)
            VALUES (%s,'BIOFLOC','RUNNING')
            RETURNING id
            """,
            (business_b,),
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.RaiseException):
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO integration_source_records(
                      business_id,source_system,source_entity,source_external_id,
                      payload,last_seen_sync_run_id
                    ) VALUES (%s,'BIOFLOC','lot','foreign-tenant-test','{}'::jsonb,%s)
                    """,
                    (business_a, foreign_sync_run),
                )

        foreign_cash_movement = connection.execute(
            """
            INSERT INTO simple_cash_movements(
              business_id,movement_type,cash_location,amount,movement_date,description
            ) VALUES (%s,'EXPENSE','CASH',25,'2026-12-24','Tenant isolation original')
            RETURNING id
            """,
            (business_b,),
        ).fetchone()[0]
        with pytest.raises(psycopg.errors.RaiseException):
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO simple_cash_movements(
                      business_id,movement_type,cash_location,amount,movement_date,
                      description,reversal_of_movement_id
                    ) VALUES (%s,'INCOME','CASH',-25,'2026-12-24',
                              'Cross-tenant reversal attempt',%s)
                    """,
                    (business_a, foreign_cash_movement),
                )



def test_postgres_signed_loan_reversal_restores_cash_and_rejects_duplicates():
    """Exercise the real signed-reversal constraint and uniqueness in disposable CI PostgreSQL."""
    with psycopg.connect(TEST_DATABASE_URL) as connection:
        business_id = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Loan reversal integration test') RETURNING id"
        ).fetchone()[0]
        original_id = connection.execute(
            """
            INSERT INTO simple_cash_movements(
                business_id,movement_type,cash_location,amount,movement_date,description
            ) VALUES (%s,'EXPENSE','BANK',51945,'2026-12-20','Loan installment original')
            RETURNING id
            """,
            (business_id,),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO simple_cash_movements(
                business_id,movement_type,cash_location,amount,movement_date,
                description,reversal_of_movement_id
            ) VALUES (%s,'EXPENSE','BANK',-51945,'2026-12-26',
                      'Loan installment reversal',%s)
            """,
            (business_id, original_id),
        )
        balance_delta = connection.execute(
            """
            SELECT COALESCE(SUM(
                CASE WHEN movement_type='INCOME' THEN amount
                     WHEN movement_type='EXPENSE' THEN -amount ELSE 0 END
            ),0)
            FROM simple_cash_movements
            WHERE business_id=%s AND cash_location='BANK'
            """,
            (business_id,),
        ).fetchone()[0]
        assert balance_delta == 0

        with pytest.raises(psycopg.errors.UniqueViolation):
            with connection.transaction():
                connection.execute(
                    """
                    INSERT INTO simple_cash_movements(
                        business_id,movement_type,cash_location,amount,movement_date,
                        description,reversal_of_movement_id
                    ) VALUES (%s,'EXPENSE','BANK',-51945,'2026-12-26',
                              'Duplicate loan installment reversal',%s)
                    """,
                    (business_id, original_id),
                )
