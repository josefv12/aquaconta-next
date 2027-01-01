""""PostgreSQL migration smoke test.

Runs the complete schema history against the disposable PostgreSQL service in CI.
It is intentionally skipped in local/unit-only runs without TEST_DATABASE_URL.
"""
from __future__ import annotations

import os
from decimal import Decimal
from pathlib import Path
import subprocess
from uuid import uuid4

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
    assert len(migrations) == 47, "Update this smoke test when adding a migration"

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
        assert applied[-1][0] == "0047"

        login_limit_columns = {
            row[0]
            for row in connection.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public' AND table_name='auth_login_attempts'
                """
            ).fetchall()
        }
        assert {"email_hash", "client_hash", "attempted_at"} <= login_limit_columns
        login_limit_indexes = {
            row[0]
            for row in connection.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE schemaname='public' AND tablename='auth_login_attempts'
                """
            ).fetchall()
        }
        assert {"idx_auth_login_attempts_email_time", "idx_auth_login_attempts_email_client_time", "idx_auth_login_attempts_time"} <= login_limit_indexes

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


        purchase_link_columns = {
            row[0]
            for row in connection.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public'
                  AND table_name='biofloc_purchase_financial_links'
                """
            ).fetchall()
        }
        assert {
            "business_id", "biofloc_purchase_id", "financial_transaction_id",
            "linked_by", "linked_at",
        } <= purchase_link_columns
        purchase_link_indexes = {
            row[0]
            for row in connection.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE schemaname='public'
                  AND tablename='biofloc_purchase_financial_links'
                """
            ).fetchall()
        }
        assert {
            "uq_biofloc_purchase_financial_links_purchase",
            "uq_biofloc_purchase_financial_links_transaction",
        } <= purchase_link_indexes

        linked_purchase_trigger = connection.execute(
            """
            SELECT tgname FROM pg_trigger
            WHERE tgrelid='public.financial_transactions'::regclass
              AND NOT tgisinternal
            """
        ).fetchall()
        assert ("trg_prevent_linked_biofloc_purchase_financial_change",) in linked_purchase_trigger

        inventory_purchase_columns = {
            row[0] for row in connection.execute(
                """SELECT column_name FROM information_schema.columns
                   WHERE table_schema='public' AND table_name='inventory_purchase_items'"""
            ).fetchall()
        }
        assert {"business_id","transaction_id","source_product_id","quantity","unit_cost","line_total","source_purchase_id"} <= inventory_purchase_columns
        inventory_purchase_index = connection.execute(
            "SELECT indexdef FROM pg_indexes WHERE schemaname='public' AND indexname='ix_inventory_purchase_items_business_product'"
        ).fetchone()
        assert inventory_purchase_index is not None
        assert "source_product_id" in inventory_purchase_index[0]
        inventory_purchase_trigger = connection.execute(
            "SELECT tgname FROM pg_trigger WHERE tgrelid='public.inventory_purchase_items'::regclass AND NOT tgisinternal"
        ).fetchall()
        assert ("trg_validate_inventory_purchase_item_business",) in inventory_purchase_trigger
        inventory_purchase_financial_trigger = connection.execute(
            "SELECT tgname FROM pg_trigger WHERE tgrelid='public.financial_transactions'::regclass AND NOT tgisinternal"
        ).fetchall()
        assert ("trg_prevent_inventory_purchase_transaction_change",) in inventory_purchase_financial_trigger

        fixed_asset_indexes = connection.execute(
            """SELECT indexname, indexdef FROM pg_indexes
               WHERE schemaname='public' AND tablename='simple_fixed_assets'"""
        ).fetchall()
        fixed_asset_index_defs = {row[0]: row[1] for row in fixed_asset_indexes}
        assert "uq_simple_fixed_assets_source_transaction" not in fixed_asset_index_defs
        assert "ix_simple_fixed_assets_business_source_transaction" in fixed_asset_index_defs
        hard_delete_trigger = connection.execute(
            """SELECT tgname FROM pg_trigger
               WHERE tgrelid='public.simple_fixed_assets'::regclass
                 AND NOT tgisinternal"""
        ).fetchall()
        assert ("trg_prevent_simple_fixed_asset_hard_delete",) in hard_delete_trigger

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

        accrued_interest_columns = {
            row[0]
            for row in connection.execute(
                """
                SELECT column_name
                FROM information_schema.columns
                WHERE table_schema='public'
                  AND table_name='financial_transactions'
                  AND column_name IN ('simple_loan_id','simple_loan_installment_number')
                """
            ).fetchall()
        }
        assert accrued_interest_columns == {"simple_loan_id", "simple_loan_installment_number"}

        accrued_interest_index = connection.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='uq_financial_transactions_simple_loan_installment'
            """
        ).fetchone()
        assert accrued_interest_index is not None
        assert "UNIQUE" in accrued_interest_index[0]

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

        active_installment_index = connection.execute(
            """
            SELECT indexdef FROM pg_indexes
            WHERE schemaname='public'
              AND indexname='uq_simple_loan_payments_installment'
            """
        ).fetchone()
        assert active_installment_index is not None
        assert "UNIQUE" in active_installment_index[0]
        assert "reversed_at IS NULL" in active_installment_index[0]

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


def test_budget_performance_respects_month_end_cancellation_date(monkeypatch):
    from fastapi.testclient import TestClient
    from app import main as main_module

    with psycopg.connect(TEST_DATABASE_URL) as connection:
        user_id = connection.execute(
            """
            INSERT INTO app_users(external_auth_id,email,full_name)
            VALUES ('budget-period-test-' || gen_random_uuid()::text,
                    'budget-period-' || gen_random_uuid()::text || '@example.test',
                    'Budget integration test')
            RETURNING id
            """
        ).fetchone()[0]
        business_id = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Budget cancellation period test') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO business_memberships(business_id,user_id,role) VALUES (%s,%s,'OWNER')",
            (business_id,user_id),
        )
        category_id = connection.execute(
            """
            INSERT INTO financial_categories(business_id,name,category_type)
            VALUES (%s,'Energía','EXPENSE') RETURNING id
            """,
            (business_id,),
        ).fetchone()[0]
        budget_id = connection.execute(
            "INSERT INTO simple_budgets(business_id,name,year) VALUES (%s,'Presupuesto prueba',2026) RETURNING id",
            (business_id,),
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO simple_budget_lines(budget_id,category_id,month,amount) VALUES (%s,%s,11,2000)",
            (budget_id,category_id),
        )
        connection.execute(
            """
            INSERT INTO financial_transactions(
                business_id,category_id,transaction_type,description,amount,transaction_date,
                status,paid_amount,cancelled_at,cancelled_by
            ) VALUES
                (%s,%s,'EXPENSE','Cancelado después del cierre',1000,'2026-11-15','CANCELLED',0,'2026-12-01',%s),
                (%s,%s,'EXPENSE','Cancelado dentro del mes',500,'2026-11-20','CANCELLED',0,'2026-11-25',%s)
            """,
            (business_id,category_id,user_id,business_id,category_id,user_id),
        )

    identity={"user_id":str(user_id),"business_id":str(business_id),"role":"OWNER"}
    monkeypatch.setattr(main_module,"database_url",lambda:TEST_DATABASE_URL)
    main_module.app.dependency_overrides[main_module.current_identity]=lambda:identity
    client=TestClient(main_module.app)
    try:
        response=client.get(f"/api/v1/finance/budgets/{budget_id}/performance")
        assert response.status_code==200,response.text
        row=response.json()["performance"][0]
        assert row["actual_amount"]=="1000.00"
        assert row["remaining_amount"]=="1000.00"
    finally:
        main_module.app.dependency_overrides.pop(main_module.current_identity,None)
        client.close()
        # This integration test uses an isolated disposable PostgreSQL database.
        # Audit events are append-only, so its fixture rows intentionally remain
        # until the CI database container is discarded.


def test_login_is_rate_limited_across_requests_on_disposable_postgres(monkeypatch):
    import bcrypt
    import hmac
    from fastapi.testclient import TestClient
    from app import main as main_module

    monkeypatch.setenv("JWT_SECRET", "test-only-jwt-secret-with-more-than-forty-eight-characters")
    monkeypatch.setattr(main_module, "database_url", lambda: TEST_DATABASE_URL)

    email = "login-throttle-" + str(uuid4()) + "@example.test"
    password_hash = bcrypt.hashpw(b"correct-password", bcrypt.gensalt(rounds=4)).decode("utf-8")
    with psycopg.connect(TEST_DATABASE_URL) as connection:
        user_id = connection.execute(
            """
            INSERT INTO app_users(external_auth_id,email,full_name,password_hash)
            VALUES (%s,%s,'Login throttle test user',%s) RETURNING id
            """,
            ("login-throttle:" + str(uuid4()), email, password_hash),
        ).fetchone()[0]
        business_id = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Login throttle test') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO business_memberships(business_id,user_id,role) VALUES (%s,%s,'OWNER')",
            (business_id, user_id),
        )
        connection.execute(
            """
            INSERT INTO simple_cash_accounts(
                business_id,account_type,name,opening_balance,opening_balance_configured
            ) VALUES (%s,'BANK','Banco de prueba',0,FALSE)
            """,
            (business_id,),
        )

    client = TestClient(main_module.app)
    try:
        for _ in range(5):
            response = client.post(
                "/api/v1/auth/login",
                json={"email": email, "password": "wrong-password"},
            )
            assert response.status_code == 401, response.text

        blocked = client.post(
            "/api/v1/auth/login",
            json={"email": email, "password": "wrong-password"},
        )
        assert blocked.status_code == 429, blocked.text
        assert int(blocked.headers["Retry-After"]) > 0
    finally:
        client.close()
        email_hash = hmac.new(
            b"test-only-jwt-secret-with-more-than-forty-eight-characters",
            f"login-email:{email}".encode("utf-8"),
            "sha256",
        ).hexdigest()
        with psycopg.connect(TEST_DATABASE_URL) as connection:
            connection.execute("DELETE FROM auth_login_attempts WHERE email_hash=%s", (email_hash,))
            # Audit history is append-only and references its business. This test
            # runs on a disposable CI database, so retain the test business,
            # membership and user rather than deleting referenced audit history.


def test_loan_payment_reversal_endpoint_round_trip_on_disposable_postgres(monkeypatch):
    """Exercise the real FastAPI route and its transaction against CI's disposable PostgreSQL."""
    from fastapi.testclient import TestClient
    from app import main as main_module

    business_id = None
    user_id = None
    loan_id = None
    payment_id = None
    transaction_id = None
    original_movement_id = None
    with psycopg.connect(TEST_DATABASE_URL) as connection:
        user_id = connection.execute(
            """
            INSERT INTO app_users(external_auth_id,email,full_name)
            VALUES ('loan-reversal-integration-' || gen_random_uuid()::text,
                    'loan-reversal-' || gen_random_uuid()::text || '@example.test',
                    'Integration test')
            RETURNING id
            """
        ).fetchone()[0]
        business_id = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Loan reversal route integration') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO business_memberships(business_id,user_id,role) VALUES (%s,%s,'OWNER')",
            (business_id, user_id),
        )
        connection.execute(
            """
            INSERT INTO simple_cash_accounts(business_id,account_type,name,opening_balance,opening_balance_configured)
            VALUES (%s,'BANK','Banco de prueba',0,FALSE)
            """,
            (business_id,),
        )
        category_id = connection.execute(
            """
            INSERT INTO financial_categories(business_id,name,category_type)
            VALUES (%s,'Loan interest integration','EXPENSE') RETURNING id
            """,
            (business_id,),
        ).fetchone()[0]
        loan_id = connection.execute(
            """
            INSERT INTO simple_loans(
                business_id,lender_name,description,principal_amount,annual_interest_rate,
                start_date,installments_count,has_grace_period,grace_period_months,
                first_payment_date,grace_interest_pending,outstanding_balance,status
            ) VALUES (%s,'Test lender','Route reversal test',100000,26,'2026-07-01',
                      2,TRUE,1,'2026-09-01',0,50000,'ACTIVE')
            RETURNING id
            """,
            (business_id,),
        ).fetchone()[0]
        transaction_id = connection.execute(
            """
            INSERT INTO financial_transactions(
                business_id,category_id,transaction_type,description,amount,transaction_date,
                status,paid_amount
            ) VALUES (%s,%s,'EXPENSE','Intereses del préstamo: Route reversal test',
                      1500,'2026-12-20','PAID',1500)
            RETURNING id
            """,
            (business_id, category_id),
        ).fetchone()[0]
        payment_id = connection.execute(
            """
            INSERT INTO simple_loan_payments(
                loan_id,amount,principal_amount,interest_amount,grace_interest_amount,
                installment_number,payment_date,cash_location,description,financial_transaction_id
            ) VALUES (%s,51500,50000,1000,500,2,'2026-12-20','BANK',
                      'Integration test installment',%s)
            RETURNING id
            """,
            (loan_id, transaction_id),
        ).fetchone()[0]
        original_movement_id = connection.execute(
            """
            INSERT INTO simple_cash_movements(
                business_id,loan_payment_id,movement_type,cash_location,amount,
                movement_date,description
            ) VALUES (%s,%s,'EXPENSE','BANK',51500,'2026-12-20','Original installment')
            RETURNING id
            """,
            (business_id, payment_id),
        ).fetchone()[0]

    identity = {
        "user_id": str(user_id),
        "business_id": str(business_id),
        "role": "OWNER",
    }
    monkeypatch.setattr(main_module, "database_url", lambda: TEST_DATABASE_URL)
    main_module.app.dependency_overrides[main_module.current_identity] = lambda: identity
    client = TestClient(main_module.app)
    payload = {
        "idempotency_key": "f5d8fcb4-ae0d-4f35-91a5-0d7d4d5b6a11",
        "reversal_date": "2026-12-26",
        "reason": "Prueba integral aislada",
    }
    try:
        # Owner contributions are financing inflows, not operating collections.
        with psycopg.connect(TEST_DATABASE_URL) as connection:
            contribution_category_id = connection.execute(
                """
                INSERT INTO financial_categories(business_id,name,category_type)
                VALUES (%s,'Aportes del propietario','INCOME') RETURNING id
                """,
                (business_id,),
            ).fetchone()[0]
            contribution_transaction_id = connection.execute(
                """
                INSERT INTO financial_transactions(
                    business_id,category_id,transaction_type,description,amount,transaction_date,
                    status,paid_amount
                ) VALUES (%s,%s,'INCOME','Owner contribution test',2000,'2026-12-10','PAID',2000)
                RETURNING id
                """,
                (business_id, contribution_category_id),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO simple_cash_movements(
                    business_id,transaction_id,movement_type,cash_location,amount,movement_date,description
                ) VALUES (%s,%s,'INCOME','BANK',2000,'2026-12-10','Owner contribution test')
                """,
                (business_id, contribution_transaction_id),
            )
            connection.execute(
                """
                INSERT INTO financial_transactions(
                    business_id,category_id,transaction_type,description,amount,transaction_date
                ) VALUES (%s,%s,'INCOME','Unpaid owner contribution test',3000,'2026-12-11')
                """,
                (business_id, contribution_category_id),
            )
            income_category_id = connection.execute(
                """
                INSERT INTO financial_categories(business_id,name,category_type)
                VALUES (%s,'Otros ingresos','INCOME') RETURNING id
                """,
                (business_id,),
            ).fetchone()[0]
            expense_category_id = connection.execute(
                """
                INSERT INTO financial_categories(business_id,name,category_type)
                VALUES (%s,'Mano de obra','EXPENSE') RETURNING id
                """,
                (business_id,),
            ).fetchone()[0]
            sales_category_id = connection.execute(
                """
                INSERT INTO financial_categories(business_id,name,category_type)
                VALUES (%s,'Venta de pescado','INCOME') RETURNING id
                """,
                (business_id,),
            ).fetchone()[0]
            income_transaction_id = connection.execute(
                """
                INSERT INTO financial_transactions(
                    business_id,category_id,transaction_type,description,amount,transaction_date,
                    status,paid_amount
                ) VALUES (%s,%s,'INCOME','Other income test',30000,'2026-12-12','PARTIAL',10000)
                RETURNING id
                """,
                (business_id,income_category_id),
            ).fetchone()[0]
            expense_transaction_id = connection.execute(
                """
                INSERT INTO financial_transactions(
                    business_id,category_id,transaction_type,description,amount,transaction_date,
                    status,paid_amount
                ) VALUES (%s,%s,'EXPENSE','Labor test',30000,'2026-12-12','PARTIAL',10000)
                RETURNING id
                """,
                (business_id,expense_category_id),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO simple_cash_movements(
                    business_id,transaction_id,movement_type,cash_location,amount,movement_date,description
                ) VALUES (%s,%s,'INCOME','BANK',10000,'2026-12-12','Other income settlement'),
                       (%s,%s,'EXPENSE','BANK',10000,'2026-12-12','Labor settlement')
                """,
                (business_id,income_transaction_id,business_id,expense_transaction_id),
            )
        cash_summary = client.get("/api/v1/finance/summary?month=2026-12")
        assert cash_summary.status_code == 200, cash_summary.text
        cash_summary_data = cash_summary.json()["summary"]
        assert cash_summary_data["cash_collections"] == "10000.00"
        assert cash_summary_data["cash_owner_contributions"] == "2000.00"
        assert cash_summary_data["receivable"] == "20000.00"
        assert cash_summary_data["payable"] == "20000.00"
        assert cash_summary_data["net_cash_flow"] == "-49500.00"

        receivables = client.get("/api/v1/finance/transactions?transaction_type=INCOME&open_only=true&exclude_owner_contributions=true")
        assert receivables.status_code == 200, receivables.text
        assert [row["category_name"] for row in receivables.json()["transactions"]] == ["Otros ingresos"]
        assert receivables.json()["transactions"][0]["pending_amount"] == "20000.00"
        payables = client.get("/api/v1/finance/transactions?transaction_type=EXPENSE&open_only=true")
        assert payables.status_code == 200, payables.text
        assert [row["category_name"] for row in payables.json()["transactions"]] == ["Mano de obra"]
        assert payables.json()["transactions"][0]["pending_amount"] == "20000.00"
        sales = client.get("/api/v1/finance/transactions?transaction_type=INCOME&category_name=Venta%20de%20pescado")
        assert sales.status_code == 200, sales.text
        assert sales.json()["transactions"] == []

        # Loan-interest payments are linked through simple_loan_payments, not transaction_id.
        # They must not appear as unpaid in the payable aging report.
        aging_before_reversal = client.get("/api/v1/financial-documents/aging?as_of=2026-12-25")
        assert aging_before_reversal.status_code == 200, aging_before_reversal.text
        assert aging_before_reversal.json()["payable"]["total_balance"] == "20000.00"
        assert aging_before_reversal.json()["receivable"]["total_balance"] == "20000.00"

        response = client.post(
            f"/api/v1/finance/loans/{loan_id}/payments/{payment_id}/reverse",
            json=payload,
        )
        assert response.status_code == 201, response.text
        body = response.json()
        assert body["replayed"] is False
        assert body["outstanding_balance"] == "100000.00"
        assert body["grace_interest_pending"] == "500.00"
        assert body["status"] == "ACTIVE"
        assert Decimal(str(body["reversal"]["amount"])) == Decimal("-51500.00")
        assert body["reversal"]["reversal_of_movement_id"] == str(original_movement_id)

        detail = client.get(f"/api/v1/finance/loans/{loan_id}")
        assert detail.status_code == 200, detail.text
        # The reversed installment remains in payment history, but is available again in the schedule.
        assert [item["installment_number"] for item in detail.json()["schedule"]] == [1, 2]
        loan_list = client.get("/api/v1/finance/loans")
        assert loan_list.status_code == 200, loan_list.text
        listed_loan = next(item for item in loan_list.json()["loans"] if item["id"] == str(loan_id))
        assert listed_loan["overdue_installments_count"] == 2
        aging_after_reversal = client.get("/api/v1/financial-documents/aging?as_of=2026-12-26")
        assert aging_after_reversal.status_code == 200, aging_after_reversal.text
        # The legacy paid-interest row is reused as the reopened installment obligation;
        # it must not be counted again as a separate pending payable.
        assert aging_after_reversal.json()["payable"]["total_balance"] == "23426.26"
        assert aging_after_reversal.json()["receivable"]["total_balance"] == "20000.00"

        with psycopg.connect(TEST_DATABASE_URL) as connection:
            loan = connection.execute(
                "SELECT outstanding_balance,grace_interest_pending,status FROM simple_loans WHERE id=%s",
                (loan_id,),
            ).fetchone()
            payment = connection.execute(
                """SELECT reversed_at,reversed_by,reversal_reason,reversal_cash_movement_id
                   FROM simple_loan_payments WHERE id=%s""",
                (payment_id,),
            ).fetchone()
            transaction = connection.execute(
                """SELECT status,paid_amount,cancelled_at,cancelled_by,
                          simple_loan_id,simple_loan_installment_number
                   FROM financial_transactions WHERE id=%s""",
                (transaction_id,),
            ).fetchone()
            movements = connection.execute(
                """SELECT movement_type,amount,reversal_of_movement_id
                   FROM simple_cash_movements WHERE business_id=%s AND loan_payment_id=%s
                      OR business_id=%s AND reversal_of_movement_id=%s
                   ORDER BY created_at,id""",
                (business_id, payment_id, business_id, original_movement_id),
            ).fetchall()
            assert tuple(loan) == (Decimal("100000.00"), Decimal("500.00"), "ACTIVE")
            assert payment[0] is not None
            assert payment[1] == user_id
            assert payment[2] == "Prueba integral aislada"
            assert str(payment[3]) == body["reversal"]["id"]
            assert tuple(transaction[:2]) == ("PENDING", Decimal("0.00"))
            assert transaction[2] is None and transaction[3] is None
            assert transaction[4] == loan_id
            assert transaction[5] == 2
            assert len(movements) == 2
            assert sum((row[1] if row[0] == "INCOME" else -row[1] for row in movements), Decimal("0")) == 0

        replay = client.post(
            f"/api/v1/finance/loans/{loan_id}/payments/{payment_id}/reverse",
            json=payload,
        )
        assert replay.status_code == 201, replay.text
        assert replay.json()["replayed"] is True

        with psycopg.connect(TEST_DATABASE_URL) as connection:
            extra_loan_id = connection.execute(
                """
                INSERT INTO simple_loans(
                    business_id,lender_name,description,principal_amount,annual_interest_rate,
                    start_date,installments_count,has_grace_period,grace_period_months,
                    first_payment_date,grace_interest_pending,outstanding_balance,status
                ) VALUES (%s,'Test lender','Extra principal payment test',200000,0,'2026-10-01',
                          2,FALSE,0,'2026-11-01',0,200000,'ACTIVE')
                RETURNING id
                """,
                (business_id,),
            ).fetchone()[0]
            # The payment route enforces available cash; seed sufficient test-only
            # bank liquidity without weakening that production validation.
            connection.execute(
                """
                INSERT INTO simple_cash_movements(
                    business_id,movement_type,cash_location,amount,movement_date,description
                ) VALUES (%s,'INCOME','BANK',20000,'2026-11-05','Test-only opening liquidity')
                """,
                (business_id,),
            )
        extra_payment = client.post(
            f"/api/v1/finance/loans/{extra_loan_id}/payments",
            json={
                "idempotency_key": "f4a9b82e-8a2d-4d7c-a27e-0e6a9f30c501",
                "principal_amount": "20000",
                "installment_number": None,
                "interest_amount": "0",
                "grace_interest_amount": "0",
                "payment_date": "2026-11-05",
                "cash_location": "BANK",
                "description": "Abono extraordinario de prueba",
            },
        )
        assert extra_payment.status_code == 201, extra_payment.text
        assert extra_payment.json()["outstanding_balance"] == "180000.00"
        repeated_extra_payment = client.post(
            f"/api/v1/finance/loans/{extra_loan_id}/payments",
            json={
                "idempotency_key": "f4a9b82e-8a2d-4d7c-a27e-0e6a9f30c501",
                "principal_amount": "20000",
                "installment_number": None,
                "interest_amount": "0",
                "grace_interest_amount": "0",
                "payment_date": "2026-11-05",
                "cash_location": "BANK",
                "description": "Abono extraordinario de prueba",
            },
        )
        assert repeated_extra_payment.status_code == 201, repeated_extra_payment.text
        assert repeated_extra_payment.json()["replayed"] is True
        assert repeated_extra_payment.json()["outstanding_balance"] == "180000.00"
        extra_detail = client.get(f"/api/v1/finance/loans/{extra_loan_id}")
        assert extra_detail.status_code == 200, extra_detail.text
        assert len(extra_detail.json()["schedule"]) == 2
        extra_history = extra_detail.json()["payments"]
        assert len(extra_history) == 1, "A repeated idempotency key must not create a second payment"
        assert extra_history[0]["installment_number"] is None
        assert extra_history[0]["principal_amount"] == "20000.00"
        extra_reversal = client.post(
            f"/api/v1/finance/loans/{extra_loan_id}/payments/{extra_history[0]['id']}/reverse",
            json={
                "idempotency_key": "6a3b4c1d-8f20-4b5a-9c70-1e2d3f4a5b6c",
                "reversal_date": "2026-11-06",
                "reason": "Reversión de abono extraordinario",
            },
        )
        assert extra_reversal.status_code == 201, extra_reversal.text
        assert extra_reversal.json()["outstanding_balance"] == "200000.00"
        extra_detail_after_reversal = client.get(f"/api/v1/finance/loans/{extra_loan_id}")
        assert extra_detail_after_reversal.status_code == 200, extra_detail_after_reversal.text
        assert extra_detail_after_reversal.json()["payments"][0]["reversed_at"] is not None

        with psycopg.connect(TEST_DATABASE_URL) as connection:
            later_guard_loan_id = connection.execute(
                """
                INSERT INTO simple_loans(
                    business_id,lender_name,description,principal_amount,annual_interest_rate,
                    start_date,installments_count,has_grace_period,grace_period_months,
                    first_payment_date,grace_interest_pending,outstanding_balance,status
                ) VALUES (%s,'Test lender','Later installment guard',200,0,'2026-10-01',
                          2,FALSE,0,'2026-11-01',0,200,'ACTIVE')
                RETURNING id
                """,
                (business_id,),
            ).fetchone()[0]
            earlier_payment_id = connection.execute(
                """
                INSERT INTO simple_loan_payments(
                    loan_id,amount,principal_amount,interest_amount,grace_interest_amount,
                    installment_number,payment_date,cash_location,description
                ) VALUES (%s,100,100,0,0,1,'2026-11-20','BANK','Earlier test installment')
                RETURNING id
                """,
                (later_guard_loan_id,),
            ).fetchone()[0]
            later_payment_id = connection.execute(
                """
                INSERT INTO simple_loan_payments(
                    loan_id,amount,principal_amount,interest_amount,grace_interest_amount,
                    installment_number,payment_date,cash_location,description
                ) VALUES (%s,100,100,0,0,2,'2026-12-20','BANK','Later test installment')
                RETURNING id
                """,
                (later_guard_loan_id,),
            ).fetchone()[0]
            connection.execute(
                """
                INSERT INTO simple_cash_movements(
                    business_id,loan_payment_id,movement_type,cash_location,amount,
                    movement_date,description
                ) VALUES (%s,%s,'EXPENSE','BANK',100,'2026-12-20','Later installment movement')
                """,
                (business_id, later_payment_id),
            )
        earlier = client.post(
            f"/api/v1/finance/loans/{later_guard_loan_id}/payments/{earlier_payment_id}/reverse",
            json={
                "idempotency_key": "3f4a18c1-cb5a-4a37-bf2f-99c73e7b55e2",
                "reversal_date": "2026-12-26",
                "reason": "Intento de revertir cuota anterior",
            },
        )
        assert earlier.status_code == 409
        assert "último pago vigente" in earlier.json()["detail"]
    finally:
        main_module.app.dependency_overrides.pop(main_module.current_identity, None)


def test_cancelling_shared_expense_reverses_allocation_and_preserves_history(monkeypatch):
    """Cancelling an unpaid shared expense reverses, but never deletes, its posted allocation."""
    from fastapi.testclient import TestClient
    from app import main as main_module

    business_id = None
    user_id = None
    transaction_id = None
    batch_id = None
    with psycopg.connect(TEST_DATABASE_URL) as connection:
        user_id = connection.execute(
            """
            INSERT INTO app_users(external_auth_id,email,full_name)
            VALUES ('shared-expense-reversal-' || gen_random_uuid()::text,
                    'shared-expense-reversal-' || gen_random_uuid()::text || '@example.test',
                    'Shared expense reversal test')
            RETURNING id
            """
        ).fetchone()[0]
        business_id = connection.execute(
            "INSERT INTO businesses(name) VALUES ('Shared expense reversal integration') RETURNING id"
        ).fetchone()[0]
        connection.execute(
            "INSERT INTO business_memberships(business_id,user_id,role) VALUES (%s,%s,'OWNER')",
            (business_id,user_id),
        )
        category_id = connection.execute(
            """
            INSERT INTO financial_categories(business_id,name,category_type)
            VALUES (%s,'Shared expense test','EXPENSE') RETURNING id
            """,
            (business_id,),
        ).fetchone()[0]
        transaction_id = connection.execute(
            """
            INSERT INTO financial_transactions(
                business_id,category_id,transaction_type,description,amount,transaction_date,is_shared_expense
            ) VALUES (%s,%s,'EXPENSE','Shared expense to cancel',1000,'2026-12-20',TRUE)
            RETURNING id
            """,
            (business_id,category_id),
        ).fetchone()[0]
        source_id = connection.execute(
            """
            INSERT INTO integration_source_records(
                business_id,source_system,source_entity,source_external_id,payload
            ) VALUES (%s,'AQUACONTA','expenses',%s,
                      '{"fecha":"2026-12-20","descripcion":"Shared expense to cancel","valor":"1000.00"}'::jsonb)
            RETURNING id
            """,
            (business_id,str(transaction_id)),
        ).fetchone()[0]
        batch_id = connection.execute(
            """
            INSERT INTO expense_allocation_batches(
                business_id,source_record_id,total_amount,method,cycle_count,status,created_by
            ) VALUES (%s,%s,1000,'EQUAL',1,'DRAFT',%s) RETURNING id
            """,
            (business_id,source_id,user_id),
        ).fetchone()[0]
        connection.execute(
            """
            INSERT INTO expense_allocations(batch_id,cycle_external_id,amount,percentage)
            VALUES (%s,'LT-TEST-0001',1000,100)
            """,
            (batch_id,),
        )
        connection.execute(
            "UPDATE expense_allocation_batches SET status='POSTED' WHERE id=%s",
            (batch_id,),
        )

    identity = {"user_id":str(user_id),"business_id":str(business_id),"role":"OWNER"}
    monkeypatch.setattr(main_module,"database_url",lambda:TEST_DATABASE_URL)
    main_module.app.dependency_overrides[main_module.current_identity]=lambda:identity
    client=TestClient(main_module.app)
    try:
        response=client.post(f"/api/v1/finance/transactions/{transaction_id}/cancel")
        assert response.status_code==200,response.text
        assert response.json()["status"]=="CANCELLED"
        assert response.json()["reversed_allocation_batches"]==[str(batch_id)]
        with psycopg.connect(TEST_DATABASE_URL) as connection:
            transaction=connection.execute(
                "SELECT status,cancelled_at FROM financial_transactions WHERE id=%s",
                (transaction_id,),
            ).fetchone()
            batch=connection.execute(
                "SELECT status,total_amount,cycle_count FROM expense_allocation_batches WHERE id=%s",
                (batch_id,),
            ).fetchone()
            allocation=connection.execute(
                "SELECT cycle_external_id,amount,percentage FROM expense_allocations WHERE batch_id=%s",
                (batch_id,),
            ).fetchone()
            assert transaction[0]=="CANCELLED" and transaction[1] is not None
            assert tuple(batch)==("REVERSED",Decimal("1000.00"),1)
            assert tuple(allocation)==("LT-TEST-0001",Decimal("1000.00"),Decimal("100.000000"))
        replay=client.post(f"/api/v1/finance/transactions/{transaction_id}/cancel")
        assert replay.status_code==200,replay.text
        assert replay.json()["already_cancelled"] is True
    finally:
        main_module.app.dependency_overrides.pop(main_module.current_identity,None)
        # CI uses a disposable database; retain immutable audit/allocation history.
