from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError
from fastapi import HTTPException

from app.domain.accounting import cycles_active_for_expense, split_amount_equally

import app.main as main_module

from app.main import (
    SimpleBudgetInput,
    SimpleBudgetLineInput,
    SimpleCashAccountRequest,
    SimpleCashTransferRequest,
    SimpleLoanInput,
    SimpleLoanPaymentInput,
    SimpleSettlementRequest,
    SimpleTransactionRequest,
    require_write_role,
    sync_biofloc,
    validate_opening_balance_update,
    validate_cash_movement_date,
    build_loan_schedule,
)


def test_simple_income_transaction_accepts_valid_values():
    transaction = SimpleTransactionRequest(
        category_id=uuid4(),
        transaction_type="INCOME",
        description="Venta de tilapia",
        amount=Decimal("450000"),
        transaction_date=date(2026, 12, 20),
        due_date=date(2026, 12, 28),
        cycle_external_id="LT-0001",
    )

    assert transaction.transaction_type == "INCOME"
    assert transaction.amount == Decimal("450000")
    assert transaction.cycle_external_id == "LT-0001"


def test_immediate_transaction_requires_a_cash_account():
    payload = {
        "category_id": uuid4(),
        "transaction_type": "EXPENSE",
        "description": "Compra de alimento",
        "amount": Decimal("120000"),
        "transaction_date": date(2026, 12, 20),
        "record_immediately": True,
        "cash_location": "CASH",
    }
    transaction = SimpleTransactionRequest(**payload)
    assert transaction.record_immediately is True
    assert transaction.cash_location == "CASH"

    payload["cash_location"] = None
    with pytest.raises(ValidationError, match="Selecciona Caja o Banco"):
        SimpleTransactionRequest(**payload)


def test_shared_expenses_must_be_registered_as_immediately_paid():
    import inspect
    from app.main import create_simple_finance_transaction

    source = inspect.getsource(create_simple_finance_transaction)
    assert "request.is_shared_expense and not request.record_immediately" in source
    assert "Los gastos compartidos se registran como pagados" in source


def test_paid_shared_expense_correction_requires_valid_cash_account_and_amount():
    from app.main import SharedExpenseCorrectionRequest

    valid = SharedExpenseCorrectionRequest(
        category_id=uuid4(),
        description="Corrección energía",
        amount=Decimal("100000"),
        transaction_date=date(2026, 12, 29),
        third_party_name="Proveedor",
        cash_location="BANK",
    )
    assert valid.cash_location == "BANK"
    assert valid.amount == Decimal("100000")

    with pytest.raises(ValidationError):
        SharedExpenseCorrectionRequest(
            category_id=uuid4(),
            description="Corrección energía",
            amount=Decimal("0"),
            transaction_date=date(2026, 12, 29),
            cash_location="BANK",
        )

    with pytest.raises(ValidationError):
        SharedExpenseCorrectionRequest(
            category_id=uuid4(),
            description="Corrección energía",
            amount=Decimal("100000"),
            transaction_date=date(2026, 12, 29),
            cash_location="WALLET",
        )


def test_shared_expense_list_labels_mixed_cash_and_bank_payments():
    import inspect
    from app.main import shared_expenses

    source = inspect.getsource(shared_expenses)
    assert "'cash_location_label'" in source
    assert "COUNT(DISTINCT m.cash_location)" in source
    assert "AND b.status='POSTED'" in source
    assert "reversal.reversal_of_movement_id=m.id" in source


def test_paid_shared_expense_correction_reverses_original_and_replaces_payment():
    import inspect
    from app.main import correct_paid_shared_expense

    source = inspect.getsource(correct_paid_shared_expense)
    assert "reversal_of_movement_id" in source
    assert "original_total" in source
    assert '"cash_locations": sorted({item["cash_location"] for item in original_movements})' in source
    assert "for original in original_movements:" in source
    assert "ANY(%s)" in source
    assert "NOT EXISTS (" in source
    assert "reversal.reversal_of_movement_id=simple_cash_movements.id" in source
    assert "lock_and_get_cash_balance" in source
    assert "status='REVERSED'" in source
    assert "'UPDATE'" in source
    assert '"operation": "CORRECTED_PAID_SHARED_EXPENSE"' in source
    assert "logger.exception" in source
    assert 'SELECT id,name FROM financial_categories' in source
    assert 'category["name"]' in source


def test_pending_obligation_cannot_select_cash_account():
    payload = {
        "category_id": uuid4(),
        "transaction_type": "EXPENSE",
        "description": "Compra a crédito",
        "amount": Decimal("120000"),
        "transaction_date": date(2026, 12, 20),
        "record_immediately": False,
        "cash_location": "BANK",
    }
    with pytest.raises(ValidationError, match="solo se indica para movimientos ya realizados"):
        SimpleTransactionRequest(**payload)


@pytest.mark.parametrize(
    "overrides",
    [
        {"amount": Decimal("0")},
        {"amount": Decimal("-1")},
        {"transaction_type": "TRANSFER"},
        {"description": "ab"},
    ],
)
def test_simple_transaction_rejects_invalid_values(overrides):
    payload = {
        "category_id": uuid4(),
        "transaction_type": "EXPENSE",
        "description": "Compra de alimento",
        "amount": Decimal("120000"),
        "transaction_date": date(2026, 12, 20),
    }
    payload.update(overrides)

    with pytest.raises(ValidationError):
        SimpleTransactionRequest(**payload)


def test_cash_transfer_rejects_same_source_and_destination():
    with pytest.raises(ValidationError):
        SimpleCashTransferRequest(
            source="CASH",
            destination="CASH",
            amount=Decimal("10000"),
            movement_date=date(2026, 12, 25),
            idempotency_key=uuid4(),
        )


def test_cash_transfer_accepts_distinct_accounts():
    transfer = SimpleCashTransferRequest(
        source="CASH",
        destination="BANK",
        amount=Decimal("10000"),
        movement_date=date(2026, 12, 25),
        idempotency_key=uuid4(),
    )
    assert transfer.source != transfer.destination


def test_settlement_requires_positive_amount_and_known_cash_location():
    settlement = SimpleSettlementRequest(
        idempotency_key=uuid4(),
        amount=Decimal("50000"),
        movement_date=date(2026, 12, 22),
        cash_location="BANK",
    )

    assert settlement.cash_location == "BANK"

    with pytest.raises(ValidationError):
        SimpleSettlementRequest(
            idempotency_key=uuid4(),
            amount=Decimal("0"),
            movement_date=date(2026, 12, 22),
            cash_location="BANK",
        )

    with pytest.raises(ValidationError):
        SimpleSettlementRequest(
            idempotency_key=uuid4(),
            amount=Decimal("50000"),
            movement_date=date(2026, 12, 22),
            cash_location="WALLET",
        )



def test_settlement_requires_idempotency_key():
    with pytest.raises(ValidationError):
        SimpleSettlementRequest(
            amount=Decimal("50000"),
            movement_date=date(2026, 12, 22),
            cash_location="BANK",
        )


def test_settlement_preserves_supplied_idempotency_key():
    key=uuid4()
    settlement=SimpleSettlementRequest(
        idempotency_key=key,
        amount=Decimal("50000"),
        movement_date=date(2026, 12, 22),
        cash_location="BANK",
    )
    assert settlement.idempotency_key==key


def test_cash_movement_before_configured_opening_date_is_rejected():
    with pytest.raises(HTTPException, match="anterior a la fecha de inicio de caja"):
        validate_cash_movement_date(
            date(2026, 10, 1),
            date(2026, 10, 14),
            True,
            "CASH",
        )


def test_cash_movement_on_or_after_opening_date_is_accepted():
    validate_cash_movement_date(
        date(2026, 10, 14),
        date(2026, 10, 14),
        True,
        "CASH",
    )
    validate_cash_movement_date(
        date(2026, 10, 1),
        date(2026, 10, 14),
        False,
        "CASH",
    )

def test_cash_account_opening_balance_cannot_be_negative():
    account = SimpleCashAccountRequest(
        name="Caja principal",
        opening_balance=Decimal("250000"),
        opening_date=date(2026, 12, 1),
    )

    assert account.opening_balance == Decimal("250000")

    with pytest.raises(ValidationError):
        SimpleCashAccountRequest(
            name="Caja principal",
            opening_balance=Decimal("-1"),
            opening_date=date(2026, 12, 1),
        )


def test_budget_lines_enforce_month_and_nonnegative_amount():
    line = SimpleBudgetLineInput(
        category_id=uuid4(),
        month=12,
        amount=Decimal("800000"),
        cycle_external_id="LT-0001",
    )

    assert line.month == 12

    with pytest.raises(ValidationError):
        SimpleBudgetLineInput(
            category_id=uuid4(),
            month=13,
            amount=Decimal("800000"),
        )

    with pytest.raises(ValidationError):
        SimpleBudgetLineInput(
            category_id=uuid4(),
            month=12,
            amount=Decimal("-1"),
        )


def test_budget_requires_at_least_one_line():
    with pytest.raises(ValidationError):
        SimpleBudgetInput(name="Presupuesto 2026", year=2026, lines=[])


def test_loan_rejects_invalid_principal_and_interest_rate():
    valid = SimpleLoanInput(
        lender_name="Banco",
        description="Capital de trabajo",
        principal_amount=Decimal("10000000"),
        annual_interest_rate=Decimal("18.5"),
        start_date=date(2026, 12, 1),
        installments_count=12,
    )

    assert valid.annual_interest_rate == Decimal("18.5")
    assert valid.cash_location == "BANK"
    assert valid.installments_count == 12
    assert valid.grace_period_months == 0

    cash_loan = SimpleLoanInput(
        lender_name="Cooperativa",
        description="Capital de trabajo",
        principal_amount=Decimal("5000000"),
        start_date=date(2026, 12, 1),
        installments_count=6,
        cash_location="CASH",
    )
    assert cash_loan.cash_location == "CASH"

    with pytest.raises(ValidationError):
        SimpleLoanInput(
            lender_name="Banco",
            description="Capital de trabajo",
            principal_amount=Decimal("0"),
            start_date=date(2026, 12, 1),
            installments_count=12,
        )

    with pytest.raises(ValidationError):
        SimpleLoanInput(
            lender_name="Banco",
            description="Capital de trabajo",
            principal_amount=Decimal("10000000"),
            annual_interest_rate=Decimal("101"),
            start_date=date(2026, 12, 1),
        )


def test_loan_payment_requires_positive_amount_and_cash_or_bank():
    payment = SimpleLoanPaymentInput(
        principal_amount=Decimal("250000"),
        interest_amount=Decimal("15000"),
        grace_interest_amount=Decimal("5000"),
        installment_number=1,
        payment_date=date(2026, 12, 22),
        cash_location="CASH",
    )
    interest_only = SimpleLoanPaymentInput(
        principal_amount=Decimal("0"),
        interest_amount=Decimal("15000"),
        installment_number=1,
        payment_date=date(2026, 12, 22),
        cash_location="CASH",
    )

    assert payment.cash_location == "CASH"
    assert payment.interest_amount == Decimal("15000")
    assert payment.grace_interest_amount == Decimal("5000")
    assert interest_only.principal_amount == Decimal("0")

    with pytest.raises(ValidationError):
        SimpleLoanPaymentInput(
            principal_amount=Decimal("250000"),
            interest_amount=Decimal("-1"),
            installment_number=1,
            payment_date=date(2026, 12, 22),
            cash_location="CASH",
        )

    with pytest.raises(ValidationError):
        SimpleLoanPaymentInput(
            principal_amount=Decimal("0"),
            interest_amount=Decimal("0"),
            installment_number=1,
            payment_date=date(2026, 12, 22),
            cash_location="CASH",
        )

    with pytest.raises(ValidationError):
        SimpleLoanPaymentInput(
            amount=Decimal("0"),
            payment_date=date(2026, 12, 22),
            cash_location="CASH",
        )

    with pytest.raises(ValidationError):
        SimpleLoanPaymentInput(
            amount=Decimal("250000"),
            payment_date=date(2026, 12, 22),
            cash_location="CARD",
        )




def test_cycle_summary_settlement_query_parameters_match_sql_placeholder_order():
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    settlement_query = source.split("SELECT t.cycle_external_id,t.transaction_type,", 1)[1].split(
        'settlement_rows=cursor.fetchall()', 1
    )[0]
    assert "m.movement_date<=%s" in settlement_query
    assert '(period_end,period_end,period_end,identity["business_id"],period_end,period_end)' in settlement_query


def test_finance_transaction_list_supports_page_specific_filters():
    import inspect
    from app.main import list_simple_finance_transactions

    source = inspect.getsource(list_simple_finance_transactions)
    assert 'transaction_type: Literal["INCOME", "EXPENSE"] | None = None' in source
    assert "category_name: str | None = None" in source
    assert "open_only: bool = False" in source
    assert "exclude_owner_contributions: bool = False" in source
    assert "c.name<>'Aportes del propietario'" in source
    assert "t.transaction_type=%s" in source
    assert "c.name=%s" in source
    assert "t.status NOT IN ('PAID','CANCELLED') AND t.amount>t.paid_amount" in source

def test_cycle_summary_uses_aquaconta_allocation_completeness_rule():
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    assert "_biofloc_costs_complete_with_aquaconta_allocations(" in source


def test_biofloc_missing_prorations_are_resolved_by_aquaconta_allocations():
    finances = {
        "costos_completos": False,
        "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_PRORRATEOS",
    }
    assert main_module._biofloc_costs_complete_with_aquaconta_allocations(
        finances, Decimal("180000.00"), True, Decimal("0.00")
    )


def test_biofloc_missing_prorations_remain_incomplete_if_expenses_are_unassigned():
    finances = {
        "costos_completos": False,
        "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_PRORRATEOS",
    }
    assert not main_module._biofloc_costs_complete_with_aquaconta_allocations(
        finances, Decimal("180000.00"), True, Decimal("25000.00")
    )


def test_biofloc_missing_prorations_remain_incomplete_when_shared_expenses_are_partially_allocated():
    finances = {
        "costos_completos": False,
        "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_PRORRATEOS",
    }
    assert not main_module._biofloc_costs_complete_with_aquaconta_allocations(
        finances, Decimal("180000.00"), False, Decimal("0.00")
    )


def test_biofloc_missing_prorations_remain_incomplete_when_no_shared_expenses_exist():
    finances = {
        "costos_completos": False,
        "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_PRORRATEOS",
    }
    assert not main_module._biofloc_costs_complete_with_aquaconta_allocations(
        finances, Decimal("0.00"), True, Decimal("0.00")
    )


def test_biofloc_other_incomplete_reasons_are_not_overridden_by_allocations():
    finances = {
        "costos_completos": False,
        "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_CONCILIACION",
    }
    assert not main_module._biofloc_costs_complete_with_aquaconta_allocations(
        finances, Decimal("180000.00"), True, Decimal("0.00")
    )


def test_shared_expense_is_split_equally_and_reconciles_to_one_hundred_percent():
    shares = split_amount_equally(Decimal("100.00"), 3)

    assert shares == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert sum(shares) == Decimal("100.00")


def test_shared_expense_uses_cycles_active_on_its_date_and_respects_tank():
    expense = {"fecha": "2026-12-10", "valor": "100000", "estanque_id": 2}
    lots = [
        {
            "source_external_id": "1",
            "payload": {
                "codigo": "LT-1",
                "estanque_id": 2,
                "fecha_siembra": "2026-10-01",
                "fecha_cierre": None,
                "estado": {"nombre": "ACTIVO"},
            },
        },
        {
            "source_external_id": "2",
            "payload": {
                "codigo": "LT-2",
                "estanque_id": 2,
                "fecha_siembra": "2026-11-01",
                "fecha_cierre": "2026-12-05",
                "estado": {"nombre": "FINALIZADO"},
            },
        },
        {
            "source_external_id": "3",
            "payload": {
                "codigo": "LT-3",
                "estanque_id": 3,
                "fecha_siembra": "2026-10-01",
                "fecha_cierre": None,
                "estado": {"nombre": "ACTIVO"},
            },
        },
        {
            "source_external_id": "4",
            "payload": {
                "codigo": "LT-4",
                "estanque_id": 2,
                "fecha_siembra": "2026-12-15",
                "fecha_cierre": None,
                "estado": {"nombre": "ACTIVO"},
            },
        },
    ]

    eligible = cycles_active_for_expense(expense, lots)

    assert [cycle["cycle_external_id"] for cycle in eligible] == ["LT-1"]


def test_general_expense_includes_closed_cycle_if_it_was_active_on_expense_date():
    expense = {"fecha": "2026-11-20", "valor": "90000"}
    lots = [
        {
            "source_external_id": "1",
            "payload": {
                "codigo": "LT-OLD",
                "estanque_id": 1,
                "fecha_siembra": "2026-09-01",
                "fecha_cierre": "2026-12-01",
                "estado": {"nombre": "FINALIZADO"},
            },
        },
        {
            "source_external_id": "2",
            "payload": {
                "codigo": "LT-NEW",
                "estanque_id": 2,
                "fecha_siembra": "2026-12-01",
                "fecha_cierre": None,
                "estado": {"nombre": "ACTIVO"},
            },
        },
    ]

    eligible = cycles_active_for_expense(expense, lots)

    assert [cycle["cycle_external_id"] for cycle in eligible] == ["LT-OLD"]


def test_direct_cycle_expense_is_not_allocated_as_shared():
    expense = {"fecha": "2026-12-10", "valor": "100000", "lote_id": 99}
    lots = [
        {
            "source_external_id": "1",
            "payload": {
                "codigo": "LT-1",
                "estanque_id": 2,
                "fecha_siembra": "2026-10-01",
                "fecha_cierre": None,
                "estado": {"nombre": "ACTIVO"},
            },
        }
    ]

    assert cycles_active_for_expense(expense, lots) == []



def test_loan_rejects_unknown_disbursement_location():
    with pytest.raises(ValidationError):
        SimpleLoanInput(
            lender_name="Banco",
            description="Capital de trabajo",
            principal_amount=Decimal("1000000"),
            start_date=date(2026, 12, 1),
            cash_location="CARD",
        )



def test_budget_shared_expense_allocation_matches_only_its_source_category():
    category_source = {"categoria_id": 7, "nombre": "Energía"}
    finance_category = {"id": 4, "name": "Energía"}
    assert str(category_source["nombre"]).casefold() == finance_category["name"].casefold()


def test_budget_shared_expense_allocation_is_cycle_scoped_when_requested():
    allocations = [
        {"cycle_external_id": "LT-1", "amount": Decimal("50.00")},
        {"cycle_external_id": "LT-2", "amount": Decimal("50.00")},
    ]
    selected_cycle = "LT-2"
    actual = sum(
        (row["amount"] for row in allocations if row["cycle_external_id"] == selected_cycle),
        Decimal("0.00"),
    )
    assert actual == Decimal("50.00")


def test_cycle_summary_allocation_cutoff_includes_entire_selected_month():
    # Regression: filtering the raw expense date against the month's first day
    # excluded shared expenses recorded after day one of the selected month.
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    assert "date_trunc('month',(r.payload->>'fecha')::date)::date<=%s" in source
    assert "AND (r.payload->>'fecha')::date<=%s" in source
    assert "period_end=min(month_end,as_of)" in source


def test_simple_finance_summary_supports_historical_cutoff_without_current_paid_amounts():
    import inspect
    from app.main import simple_finance_summary

    source=inspect.getsource(simple_finance_summary)
    assert "as_of: date | None = None" in source
    assert "m.movement_date<=%s::date" in source
    assert "a.opening_date<=%s::date" in source
    assert "opening_balance_configured=TRUE" in source
    assert "fecha')::date<=%s::date" in source
    assert "fecha efectiva registrada en el historial" in source


def test_simple_finance_summary_excludes_reversed_loan_interest_after_reversal_cutoff():
    import inspect
    from app.main import simple_finance_summary

    source = inspect.getsource(simple_finance_summary)
    assert "LEFT JOIN simple_cash_movements reversal" in source
    assert "lp.reversal_cash_movement_id IS NULL OR reversal.movement_date>%s::date" in source


def test_write_permissions_reject_read_only_roles():
    with pytest.raises(HTTPException) as error:
        require_write_role({"role": "VIEWER"})

    assert error.value.status_code == 403


@pytest.mark.parametrize("role", ["OWNER", "ADMIN", "ACCOUNTANT"])
def test_write_permissions_allow_authorized_roles(role):
    require_write_role({"role": role})


def test_cash_balance_includes_all_movements_until_an_initial_balance_is_configured():
    import inspect
    from app.main import simple_finance_summary

    source = inspect.getsource(simple_finance_summary)
    assert "a.opening_balance_configured=FALSE OR m.movement_date>=a.opening_date" in source


def test_cash_account_endpoint_exposes_initial_balance_configuration_state():
    import inspect
    from app.main import get_simple_cash_accounts

    source = inspect.getsource(get_simple_cash_accounts)
    assert "opening_balance_configured" in source



def test_loan_grace_period_is_optional_and_requires_month_count():
    no_grace = SimpleLoanInput(
        lender_name="Banco",
        description="Capital de trabajo",
        principal_amount=Decimal("1000000"),
        annual_interest_rate=Decimal("12"),
        start_date=date(2026, 12, 1),
        installments_count=12,
        has_grace_period=False,
        grace_period_months=0,
    )
    assert not no_grace.has_grace_period

    with_grace = SimpleLoanInput(
        lender_name="Banco",
        description="Capital de trabajo",
        principal_amount=Decimal("1000000"),
        annual_interest_rate=Decimal("12"),
        start_date=date(2026, 12, 1),
        installments_count=12,
        has_grace_period=True,
        grace_period_months=3,
    )
    assert with_grace.grace_period_months == 3

    with pytest.raises(ValidationError):
        SimpleLoanInput(
            lender_name="Banco",
            description="Capital de trabajo",
            principal_amount=Decimal("1000000"),
            start_date=date(2026, 12, 1),
            installments_count=12,
            has_grace_period=True,
            grace_period_months=0,
        )

    # The grace period is independent from the number of repayment installments.
    # Three grace months followed by three monthly installments is valid.
    longer_grace = SimpleLoanInput(
        lender_name="Banco",
        description="Capital de trabajo",
        principal_amount=Decimal("1000000"),
        start_date=date(2026, 12, 1),
        installments_count=3,
        has_grace_period=True,
        grace_period_months=3,
    )
    assert longer_grace.grace_period_months == 3
    assert longer_grace.installments_count == 3


def test_loan_monthly_rate_converts_effective_annual_rate():
    from app.main import loan_monthly_rate

    monthly = loan_monthly_rate(Decimal("26"))
    assert monthly.quantize(Decimal("0.000001")) == Decimal("0.019446")


def test_grace_interest_is_deferred_without_capitalizing_principal():
    from app.main import build_loan_schedule

    loan = {
        "principal_amount": Decimal("1000000"),
        "outstanding_balance": Decimal("1000000"),
        "annual_interest_rate": Decimal("0"),
        "installments_count": 2,
        "grace_period_months": 1,
        "start_date": date(2026, 12, 1),
    }
    rows = build_loan_schedule(loan)
    assert len(rows) == 2
    assert rows[0]["opening_balance"] == "1000000.00"
    assert rows[0]["grace_interest_amount"] == "0.00"
    assert rows[0]["due_date"] == "2027-02-01"
    assert rows[0]["closing_balance"] == "500000.00"
    assert rows[1]["closing_balance"] == "0.00"



def test_first_payment_happens_after_all_grace_months_without_consuming_them():
    from app.main import build_loan_schedule

    loan = {
        "principal_amount": Decimal("1000000"),
        "outstanding_balance": Decimal("1000000"),
        "annual_interest_rate": Decimal("0"),
        "installments_count": 4,
        "grace_period_months": 2,
        "grace_interest_pending": Decimal("0"),
        "start_date": date(2026, 12, 1),
    }
    rows = build_loan_schedule(loan)
    assert len(rows) == 4
    assert [row["installment_number"] for row in rows] == [1, 2, 3, 4]

def test_transaction_cancellation_is_non_destructive_and_reverses_shared_allocations():
    import inspect
    from app.main import cancel_simple_finance_transaction

    source = inspect.getsource(cancel_simple_finance_transaction)
    assert "FOR UPDATE" in source
    assert "paid_amount" in source
    assert "has_cash_movements" in source
    assert "posted_batches" in source
    assert "SET status='REVERSED'" in source
    assert "SET status='CANCELLED'" in source
    assert "INSERT INTO audit_events" in source
    assert "DELETE FROM" not in source


def test_loan_payment_requires_selected_installment_due_date():
    import inspect
    from app.main import pay_simple_loan

    source = inspect.getsource(pay_simple_loan)
    assert 'expected_due_date=date.fromisoformat(expected["due_date"])' in source
    assert "request.payment_date < expected_due_date" in source
    assert "no se puede registrar antes de esa fecha" in source

def test_loan_cash_movements_are_linked_to_disbursement_and_installment():
    import inspect
    from app.main import create_simple_loan, pay_simple_loan

    disbursement_source = inspect.getsource(create_simple_loan)
    payment_source = inspect.getsource(pay_simple_loan)
    assert "business_id,loan_id,movement_type" in disbursement_source
    assert "row[\"id\"]" in disbursement_source
    assert "business_id,loan_payment_id,movement_type" in payment_source
    assert "loan_payment_id" in payment_source


def test_loan_payment_idempotency_rejects_reused_key_with_different_payload():
    import inspect
    from app.main import pay_simple_loan

    source = inspect.getsource(pay_simple_loan)
    assert 'previous_payment["principal_amount"] == principal_amount' in source
    assert 'previous_payment["payment_date"] == request.payment_date' in source
    assert 'previous_payment["cash_location"] == request.cash_location' in source
    assert "La clave de idempotencia ya fue utilizada para otro pago de préstamo" in source


def test_loan_reversal_idempotency_rejects_changed_request():
    import inspect
    from app.main import reverse_simple_loan_payment

    source = inspect.getsource(reverse_simple_loan_payment)
    assert 'reversal["idempotency_key"] != request.idempotency_key' in source
    assert 'reversal["movement_date"] != request.reversal_date' in source
    assert 'reversal["description"] != "Reversión de cuota: " + reason' in source
    assert "La cuota ya fue revertida con datos diferentes" in source


def test_cash_settlement_reversal_is_append_only_and_updates_paid_balance():
    import inspect
    from app.main import reverse_simple_cash_movement

    source = inspect.getsource(reverse_simple_cash_movement)
    assert "FOR UPDATE" in source
    assert "reversal_of_movement_id" in source
    assert "amount" in source and "-%s" in source
    assert "UPDATE financial_transactions SET paid_amount=%s,status=%s" in source
    assert "INSERT INTO audit_events" in source
    assert "DELETE FROM" not in source


def test_biofloc_sync_marks_removed_source_records_without_deleting_history():
    import inspect
    from app.main import sync_biofloc, _sync_biofloc_impl, biofloc_cycles

    sync_source = inspect.getsource(sync_biofloc)
    implementation_source = inspect.getsource(_sync_biofloc_impl)
    cycles_source = inspect.getsource(biofloc_cycles)
    assert "pg_try_advisory_lock" in sync_source
    assert "pg_advisory_unlock" in sync_source
    assert "last_seen_sync_run_id" in implementation_source
    assert "source_deleted_at=now()" in implementation_source
    assert "source_deleted_at=NULL" in implementation_source
    assert "source_deleted_at IS NULL" in cycles_source
    assert "DELETE FROM integration_source_records" not in implementation_source



class _FakeAdvisoryLockCursor:
    def __init__(self, acquired: bool, statements: list[str]):
        self.acquired = acquired
        self.statements = statements

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def execute(self, statement, params=None):
        self.statements.append(statement)

    def fetchone(self):
        return (self.acquired,)


class _FakeAdvisoryLockConnection:
    def __init__(self, acquired: bool):
        self.acquired = acquired
        self.statements: list[str] = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def cursor(self):
        return _FakeAdvisoryLockCursor(self.acquired, self.statements)


def test_biofloc_sync_acquires_and_releases_business_scoped_lock(monkeypatch):
    connection = _FakeAdvisoryLockConnection(acquired=True)
    calls = []
    monkeypatch.setattr(main_module, "database_url", lambda: "postgresql://test")
    monkeypatch.setattr(main_module.psycopg, "connect", lambda *args, **kwargs: connection)
    monkeypatch.setattr(
        main_module,
        "_sync_biofloc_impl",
        lambda identity: calls.append(identity["business_id"]) or {"status": "SUCCEEDED"},
    )
    identity = {"user_id": str(uuid4()), "business_id": str(uuid4()), "role": "OWNER"}
    monkeypatch.setattr(
        main_module,
        "_resolve_biofloc_integration_owner",
        lambda: {"business_id": identity["business_id"], "user_id": identity["user_id"]},
    )

    result = sync_biofloc(identity)

    assert result == {"status": "SUCCEEDED"}
    assert calls == [identity["business_id"]]
    assert len(connection.statements) == 2
    assert "pg_try_advisory_lock" in connection.statements[0]
    assert "pg_advisory_unlock" in connection.statements[1]


def test_biofloc_sync_rejects_a_business_outside_the_configured_integration_scope(monkeypatch):
    business_id = str(uuid4())
    other_business_id = str(uuid4())
    monkeypatch.setattr(
        main_module,
        "_resolve_biofloc_integration_owner",
        lambda: {"business_id": business_id, "user_id": str(uuid4())},
    )
    identity = {"user_id": str(uuid4()), "business_id": other_business_id, "role": "OWNER"}

    with pytest.raises(HTTPException) as error:
        sync_biofloc(identity)

    assert error.value.status_code == 403


def test_biofloc_sync_rejects_concurrent_run_for_same_business(monkeypatch):
    connection = _FakeAdvisoryLockConnection(acquired=False)
    calls = []
    monkeypatch.setattr(main_module, "database_url", lambda: "postgresql://test")
    monkeypatch.setattr(main_module.psycopg, "connect", lambda *args, **kwargs: connection)
    monkeypatch.setattr(
        main_module,
        "_sync_biofloc_impl",
        lambda identity: calls.append(identity["business_id"]) or {"status": "SUCCEEDED"},
    )
    identity = {"user_id": str(uuid4()), "business_id": str(uuid4()), "role": "OWNER"}
    monkeypatch.setattr(
        main_module,
        "_resolve_biofloc_integration_owner",
        lambda: {"business_id": identity["business_id"], "user_id": identity["user_id"]},
    )

    with pytest.raises(HTTPException) as error:
        sync_biofloc(identity)

    assert error.value.status_code == 409
    assert calls == []
    assert len(connection.statements) == 1
    assert "pg_try_advisory_lock" in connection.statements[0]



def test_first_opening_balance_can_be_configured_after_movements_if_date_covers_them():
    current = {
        "opening_balance": Decimal("0.00"),
        "opening_date": date(2026, 12, 23),
        "opening_balance_configured": False,
    }

    validate_opening_balance_update(
        current,
        date(2026, 10, 14),
        Decimal("250000.00"),
        date(2026, 10, 1),
    )


def test_opening_balance_rejects_date_after_first_existing_movement():
    with pytest.raises(HTTPException) as error:
        validate_opening_balance_update(
            {"opening_balance": Decimal("0.00"), "opening_date": date(2026, 12, 23),
             "opening_balance_configured": False},
            date(2026, 10, 14),
            Decimal("250000.00"),
            date(2026, 10, 15),
        )
    assert error.value.status_code == 409


def test_configured_opening_date_can_be_aligned_earlier_without_changing_balance():
    current = {
        "opening_balance": Decimal("0.00"),
        "opening_date": date(2026, 10, 14),
        "opening_balance_configured": True,
    }

    validate_opening_balance_update(
        current,
        date(2026, 10, 14),
        Decimal("0.00"),
        date(2026, 10, 1),
    )


def test_configured_opening_balance_cannot_be_rewritten_after_movements():
    with pytest.raises(HTTPException) as error:
        validate_opening_balance_update(
            {"opening_balance": Decimal("100000.00"), "opening_date": date(2026, 10, 1),
             "opening_balance_configured": True},
            date(2026, 10, 14),
            Decimal("200000.00"),
            date(2026, 10, 1),
        )
    assert error.value.status_code == 409



def test_biofloc_synchronization_is_manual_only():
    paths = {route.path for route in main_module.app.routes}
    assert "/api/v1/integrations/biofloc/sync" in paths
    assert "/api/v1/internal/integrations/biofloc/sync" not in paths


def test_reconciled_legacy_first_loan_payment_leaves_only_second_installment():
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("50000.00"),
        "annual_interest_rate": Decimal("26.00000"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2026, 10, 14),
    }

    schedule = build_loan_schedule(loan, {1})

    assert len(schedule) == 1
    assert schedule[0]["installment_number"] == 2
    assert schedule[0]["due_date"] == "2026-12-14"
    assert schedule[0]["opening_balance"] == "50000.00"
    assert schedule[0]["closing_balance"] == "0.00"


def test_finance_summary_exposes_cash_flow_separately_from_accrual_totals():
    import inspect
    from app.main import simple_finance_summary

    source = inspect.getsource(simple_finance_summary)
    assert "AS cash_collections" in source
    assert "AS cash_financing_inflows" in source
    assert "m.transaction_id IS NOT NULL" in source
    assert "m.description LIKE 'Desembolso de préstamo:%%'" in source
    assert "AS cash_disbursements" in source
    assert 'totals["net_cash_flow"]' in source
    assert "date_trunc('month',m.movement_date)::date=%s::date" in source
    assert "m.movement_type IN ('INCOME','EXPENSE')" in source


def test_cycle_and_budget_reports_preserve_historical_reversed_allocations():
    import inspect
    from app.main import cycle_financial_summary, simple_budget_performance

    cycle_source = inspect.getsource(cycle_financial_summary)
    budget_source = inspect.getsource(simple_budget_performance)

    assert "b.status='REVERSED'" in cycle_source
    assert "source_transaction.status='CANCELLED'" in cycle_source
    assert "source_transaction.cancelled_at::date>%s" in cycle_source
    assert "batch.status='REVERSED'" in budget_source
    assert "source_transaction.status='CANCELLED'" in budget_source
    assert "date_trunc('month',(expense.payload->>'fecha')::date)::date + INTERVAL '1 month'" in budget_source


def test_finance_summary_preserves_shared_allocations_in_historical_periods_after_reversal():
    import inspect
    from app.main import simple_finance_summary

    source = inspect.getsource(simple_finance_summary)
    assert "JOIN financial_transactions source_transaction" in source
    assert "b.status='REVERSED'" in source
    assert "source_transaction.status='CANCELLED'" in source
    assert "source_transaction.cancelled_at::date>%s::date" in source
    assert "source_transaction.cancelled_at::date >= (%s::date + INTERVAL '1 month')::date" in source
    assert "b.status='POSTED'" in source


def test_loan_schedule_reconciles_principal_and_interest_for_every_installment():
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("100000.00"),
        "annual_interest_rate": Decimal("26"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0"),
        "start_date": date(2026, 10, 14),
    }

    schedule = build_loan_schedule(loan)
    assert len(schedule) == 2
    assert sum(Decimal(row["principal_amount"]) for row in schedule) == Decimal("100000.00")
    assert all(
        Decimal(row["installment_amount"])
        == Decimal(row["principal_amount"]) + Decimal(row["interest_amount"])
        + Decimal(row["grace_interest_amount"])
        for row in schedule
    )
    assert Decimal(schedule[-1]["closing_balance"]) == Decimal("0.00")


def test_biofloc_detail_dates_use_bogota_calendar_day():
    from datetime import date
    from app.main import _biofloc_detail_local_date

    assert _biofloc_detail_local_date("2026-12-03T00:34:00Z") == date(2026, 12, 2)
    assert _biofloc_detail_local_date("2026-12-03T05:00:00Z") == date(2026, 12, 3)


def test_company_budget_does_not_double_count_shared_expense_allocations():
    import inspect
    from app.main import simple_budget_performance

    source = inspect.getsource(simple_budget_performance)
    assert "AND bl.cycle_external_id IS NOT NULL" in source
    assert "SUM(t.amount)" in source
    assert "SUM(a.amount)" in source
    assert "source_transaction.status<>'CANCELLED' OR source_transaction.cancelled_at::date >=" in source
    assert "expense.source_deleted_at IS NULL" in source
    assert "t.cancelled_at::date >=" in source


@pytest.mark.parametrize(
    ("entity", "payload", "expected"),
    [
        ("lots", {"id": 17}, 17),
        ("cycle_costs", {"lote_id": 18}, 18),
        ("cycle_costs", {"lote": {"id": 19}}, 19),
        ("inventory_stock", {"producto_id": 23}, 23),
        ("inventory_stock", {"id": 24, "producto_id": 23}, 24),
    ],
)
def test_biofloc_sync_resolves_stable_source_identifiers(entity, payload, expected):
    assert main_module._biofloc_source_record_id(entity, payload) == expected


def test_biofloc_sync_rejects_inventory_without_product_identifier():
    assert main_module._biofloc_source_record_id("inventory_stock", {"codigo": "ALI-01"}) is None



@pytest.mark.parametrize(
    ("items", "existing_active_count"),
    [
        ([{"producto_id": 1, "stock_actual": 12}], 4),
        ([], 0),
    ],
)
def test_biofloc_inventory_snapshot_accepts_valid_or_initial_empty_snapshot(items, existing_active_count):
    main_module._validate_biofloc_inventory_snapshot(items, existing_active_count)


def test_biofloc_inventory_snapshot_rejects_empty_snapshot_when_active_records_exist():
    with pytest.raises(ValueError, match="empty inventory snapshot"):
        main_module._validate_biofloc_inventory_snapshot([], 3)


def test_finance_trend_rejects_invalid_month_before_database_access(monkeypatch):
    def fail_connect(*args, **kwargs):
        raise AssertionError("Database must not be accessed for an invalid month")

    monkeypatch.setattr(main_module.psycopg, "connect", fail_connect)

    with pytest.raises(HTTPException) as error:
        main_module.simple_finance_trend(
            end_month="2026-13",
            identity={"business_id": str(uuid4()), "user_id": str(uuid4()), "role": "OWNER"},
        )

    assert error.value.status_code == 422


def test_finance_trend_uses_one_query_and_returns_twelve_months(monkeypatch):
    business_id = str(uuid4())
    rows = [
        {"month": "2026-01", "income": Decimal("0"), "expense": Decimal("0")},
        {"month": "2026-12", "income": Decimal("30000"), "expense": Decimal("151945")},
    ]

    class FakeCursor:
        def __init__(self):
            self.query = ""
            self.params = ()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def execute(self, query, params):
            self.query = query
            self.params = params

        def fetchall(self):
            return rows

    class FakeConnection:
        def __init__(self):
            self.cursor_instance = FakeCursor()

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def cursor(self):
            return self.cursor_instance

    connection = FakeConnection()
    calls = []

    def fake_connect(*args, **kwargs):
        calls.append((args, kwargs))
        return connection

    monkeypatch.setattr(main_module, "database_url", lambda: "postgresql://test")
    monkeypatch.setattr(main_module.psycopg, "connect", fake_connect)

    result = main_module.simple_finance_trend(
        end_month="2026-12",
        identity={"business_id": business_id, "user_id": str(uuid4()), "role": "OWNER"},
    )

    assert len(calls) == 1
    assert "generate_series" in connection.cursor_instance.query
    assert "t.transaction_type='INCOME' AND c.name IN ('Venta de pescado','Venta de tilapia')" in connection.cursor_instance.query
    assert connection.cursor_instance.params[2] == business_id
    assert result["periods"][0]["month"] == "2026-01"
    assert result["periods"][-1] == {
        "month": "2026-12",
        "income": "30000",
        "owner_contributions": "0.00",
        "expense": "151945",
        "biofloc_expense": "0.00",
        "biofloc_source_complete": True,
    }

def test_manual_shared_expense_allocation_refreshes_live_source_before_reallocation():
    import inspect
    from app.main import adjust_biofloc_expense_allocation

    source = inspect.getsource(adjust_biofloc_expense_allocation)
    assert "FOR UPDATE OF t" in source
    assert 'transaction["amount"]' in source
    assert 'transaction["transaction_date"].isoformat()' in source
    assert "DO UPDATE SET payload=EXCLUDED.payload,synced_at=now()" in source
    assert 'transaction["status"]=="CANCELLED"' in source

def test_simple_finance_get_endpoints_do_not_create_defaults():
    import inspect
    from app.main import get_simple_cash_accounts, simple_finance_categories, simple_finance_summary

    assert "INSERT INTO" not in inspect.getsource(get_simple_cash_accounts).upper()
    assert "INSERT INTO" not in inspect.getsource(simple_finance_categories).upper()
    assert "INSERT INTO SIMPLE_CASH_ACCOUNTS" not in inspect.getsource(simple_finance_summary).upper()


def test_additional_business_creation_endpoint_is_not_exposed():
    from app.main import app

    paths = {getattr(route, "path", None) for route in app.routes}
    assert "/api/v1/businesses" not in paths
    assert "/api/v1/auth/switch-business" not in paths




def test_loan_payment_reversal_request_requires_reason_and_idempotency_key():
    from app.main import SimpleLoanPaymentReversalRequest

    payload = {
        "idempotency_key": uuid4(),
        "reversal_date": date(2026, 12, 26),
        "reason": "Pago registrado por error",
    }
    request = SimpleLoanPaymentReversalRequest(**payload)
    assert request.reason == "Pago registrado por error"

    with pytest.raises(ValidationError):
        SimpleLoanPaymentReversalRequest(
            reversal_date=date(2026, 12, 26),
            reason="Pago por error",
        )

    with pytest.raises(ValidationError):
        SimpleLoanPaymentReversalRequest(
            idempotency_key=uuid4(),
            reversal_date=date(2026, 12, 26),
            reason="mal",
        )


def test_loan_payment_reversal_endpoint_enforces_atomic_safety_guards():
    import inspect
    from app.main import reverse_simple_loan_payment

    source = inspect.getsource(reverse_simple_loan_payment)
    required_guards = [
        "require_write_role(identity)",
        "pg_advisory_xact_lock",
        "FROM simple_loans WHERE id=%s AND business_id=%s FOR UPDATE",
        "FROM simple_loan_payments WHERE id=%s AND loan_id=%s FOR UPDATE",
        "Solo se puede revertir el último pago vigente",
        "No se encontró el movimiento de caja original de esta cuota",
        "El movimiento de caja no coincide con el importe de la cuota",
        "El movimiento de caja no coincide con la cuenta o fecha del pago",
        "reversal_of_movement_id",
        "reversal_cash_movement_id",
        "reversed_at=now()",
        "except HTTPException:",
    ]
    for guard in required_guards:
        assert guard in source


def test_loan_payment_reversal_preserves_original_payment_and_compensates_cash():
    import inspect
    from app.main import reverse_simple_loan_payment

    source = inspect.getsource(reverse_simple_loan_payment)
    assert "INSERT INTO simple_cash_movements(" in source
    assert "VALUES (%s,'EXPENSE',%s,-%s,%s,%s,%s,%s)" in source
    assert "UPDATE simple_loan_payments" in source
    assert "DELETE FROM simple_loan_payments" not in source
    assert "SET outstanding_balance=%s,grace_interest_pending=%s,status='ACTIVE'" in source



def test_loan_payment_input_allows_extra_principal_payment_without_installment_number():
    from app.main import SimpleLoanPaymentInput

    payment = SimpleLoanPaymentInput(
        principal_amount=Decimal("25000.00"),
        installment_number=None,
        interest_amount=Decimal("0"),
        grace_interest_amount=Decimal("0"),
        payment_date=date(2026, 12, 26),
        cash_location="BANK",
        description="Abono extraordinario a capital",
    )
    assert payment.installment_number is None
    assert payment.principal_amount == Decimal("25000.00")


def test_loan_payment_endpoint_distinguishes_extra_principal_from_scheduled_installment():
    import inspect
    from app.main import pay_simple_loan

    source = inspect.getsource(pay_simple_loan)
    assert 'if request.installment_number is None:' in source
    assert 'Un abono extraordinario debe aplicarse únicamente a capital' in source
    assert 'request.installment_number!=next_installment["installment_number"]' in source
    assert 'installment_number,request.payment_date' in source


def test_loan_payment_reversal_uses_payment_chronology_for_installments_and_extra_payments():
    import inspect
    from app.main import reverse_simple_loan_payment

    source = inspect.getsource(reverse_simple_loan_payment)
    assert 'payment_date,created_at,cash_location' in source
    assert 'payment_date>%s OR (payment_date=%s AND created_at>%s)' in source
    assert 'Solo se puede revertir el último pago vigente' in source
    assert 'No se puede revertir automáticamente una cuota sin número de cuota' not in source


def test_equal_shared_expense_allocation_excludes_deleted_biofloc_cycles():
    import inspect
    from app.main import allocate_biofloc_expense_equally

    source = inspect.getsource(allocate_biofloc_expense_equally)
    assert "source_entity='lots' AND r.source_deleted_at IS NULL" in source


def test_cycle_financial_summary_excludes_shared_allocations_after_source_expense_cancellation():
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    allocation_query = source[source.index("SELECT a.cycle_external_id"):source.index("allocation_rows=cursor.fetchall()")]
    assert "JOIN financial_transactions source_transaction" in allocation_query
    assert "source_transaction.id::text=r.source_external_id" in allocation_query
    assert "source_transaction.status<>'CANCELLED'" in allocation_query
    assert "b.status='REVERSED'" in allocation_query
    assert "source_transaction.cancelled_at::date>%s" in allocation_query

def test_loan_payment_requests_are_idempotent_and_protect_extra_principal_retries():
    import inspect
    from app.main import SimpleLoanPaymentInput, pay_simple_loan

    key = uuid4()
    payment = SimpleLoanPaymentInput(
        idempotency_key=key,
        principal_amount=Decimal("25000.00"),
        installment_number=None,
        payment_date=date(2026, 12, 26),
        cash_location="BANK",
    )
    assert payment.idempotency_key == key

    source = inspect.getsource(pay_simple_loan)
    assert "pg_advisory_xact_lock(hashtext(%s))" in source
    assert "WHERE loan_id=%s AND idempotency_key=%s" in source
    assert "request.idempotency_key,total_amount" in source
    assert '"replayed": True' in source



def test_simple_loan_interest_is_accrued_per_installment_and_not_created_at_payment():
    import inspect
    from app.main import create_simple_loan, pay_simple_loan, sync_simple_loan_interest_accruals

    helper_source = inspect.getsource(sync_simple_loan_interest_accruals)
    create_source = inspect.getsource(create_simple_loan)
    payment_source = inspect.getsource(pay_simple_loan)

    assert "simple_loan_id" in helper_source
    assert "simple_loan_installment_number" in helper_source
    assert "VALUES (%s,%s,'EXPENSE',%s,%s,%s,%s,%s,'PENDING',0,%s,%s)" in helper_source
    assert "initial_schedule=build_loan_schedule(row)" in create_source
    assert "sync_simple_loan_interest_accruals(cursor,identity[\"business_id\"],row,initial_schedule)" in create_source
    assert "SET status='PAID',paid_amount=amount" in payment_source
    assert "INSERT INTO financial_transactions" not in payment_source


def test_simple_loan_payment_reversal_restores_accrued_interest_obligation():
    import inspect
    from app.main import reverse_simple_loan_payment

    source = inspect.getsource(reverse_simple_loan_payment)
    assert "SET status='PENDING',paid_amount=0,cancelled_at=NULL" in source
    assert "sync_simple_loan_interest_accruals(" in source
    assert "build_loan_schedule(restored_loan,restored_paid)" in source


def test_simple_loan_interest_accruals_are_recalculated_after_extra_principal_payment():
    import inspect
    from app.main import pay_simple_loan

    source = inspect.getsource(pay_simple_loan)
    assert "updated_schedule=build_loan_schedule(updated_loan,updated_paid)" in source
    assert "sync_simple_loan_interest_accruals(cursor,identity[\"business_id\"],updated_loan,updated_schedule)" in source


def test_unfiltered_finance_summary_excludes_future_scheduled_loan_interest():
    import inspect
    from app.main import simple_finance_summary

    source = inspect.getsource(simple_finance_summary)
    assert "simple_loan_id IS NULL OR %s::date IS NOT NULL OR %s::date IS NOT NULL" in source
    assert "OR transaction_date<=CURRENT_DATE" in source


def test_legacy_simple_loans_seed_missing_accruals_before_the_first_payment():
    import inspect
    from app.main import pay_simple_loan

    source = inspect.getsource(pay_simple_loan)
    assert "lender_name,outstanding_balance,status,description" in source
    assert "Backfill the current unpaid schedule for loans created before accrual tracking." in source
    assert "sync_simple_loan_interest_accruals(cursor,identity[\"business_id\"],loan,expected_schedule)" in source


def test_dashboard_report_cash_balance_respects_unconfigured_opening_balance():
    import inspect
    from app.main import dashboard_report

    source = inspect.getsource(dashboard_report)
    assert "a.opening_balance_configured=FALSE OR m.movement_date>=a.opening_date" in source


def test_legacy_financial_endpoints_are_not_exposed_in_public_api_schema():
    from app.main import app

    paths = app.openapi()["paths"]
    retired = [
        "/api/v1/financial-documents",
        "/api/v1/payments",
        "/api/v1/cash-accounts",
        "/api/v1/reports/dashboard",
        "/api/v1/reports/cycles",
        "/api/v1/budgets",
        "/api/v1/loans",
        "/api/v1/integrations/biofloc/expenses",
        "/api/v1/integrations/biofloc/expenses/{source_external_id}/allocations/equal",
        "/api/v1/integrations/biofloc/expenses/{source_external_id}/allocations",
    ]
    for path in retired:
        assert path not in paths
        matching_routes = [
            route for route in app.routes
            if getattr(route, "path", None) == path
        ]
        for route in matching_routes:
            assert any(
                dependency.call.__name__ == "legacy_finance_disabled"
                for dependency in route.dependant.dependencies
            )

    assert "/api/v1/finance/transactions" in paths
    assert "/api/v1/finance/loans" in paths
    assert "/api/v1/finance/budgets" in paths
    assert "/api/v1/finance/statements" in paths


def test_biofloc_inventory_purchase_match_is_shared_by_financial_reports():
    import inspect
    from app.main import (
        _biofloc_purchase_match_sql,
        simple_finance_summary,
        simple_finance_trend,
        simple_financial_statements,
    )

    predicate = _biofloc_purchase_match_sql("t", "c")
    assert "source_entity='purchases'" in predicate
    assert "source_entity='inventory_stock'" in predicate
    assert "HAVING SUM((detail->>'subtotal')::numeric)" in predicate
    assert "SELECT COUNT(*)" in predicate

    assert "_biofloc_purchase_match_sql" in inspect.getsource(simple_finance_summary)
    assert "_biofloc_purchase_match_sql" in inspect.getsource(simple_finance_trend)
    assert "_biofloc_purchase_match_sql" in inspect.getsource(simple_financial_statements)



def test_fixed_asset_purchases_are_excluded_from_accrual_expenses_and_trend_but_remain_cash_outflows():
    import inspect
    from app.main import simple_finance_summary, simple_finance_trend

    summary_source = inspect.getsource(simple_finance_summary)
    trend_source = inspect.getsource(simple_finance_trend)

    # Capitalized purchases are assets, not period expenses.
    assert '_fixed_asset_purchase_exclusion_sql("financial_transactions")' in summary_source
    assert '_fixed_asset_purchase_exclusion_sql("t")' in trend_source

    # The cash-flow query is intentionally separate: paying for an asset
    # remains a real cash disbursement even though it is not an expense.
    cash_flow_source = summary_source.split("cash_disbursements", 1)[1]
    assert "simple_cash_movements" in cash_flow_source
    assert "cash_disbursements" in summary_source



def test_biofloc_purchase_exclusion_does_not_remove_cash_flow_disbursements():
    import inspect
    from app.main import simple_finance_summary

    source = inspect.getsource(simple_finance_summary)
    assert "expenses_recognized" in source
    assert "cash_disbursements" in source
    assert "simple_cash_movements" in source
    # Inventory purchases are excluded only from accrual expense recognition;
    # the cash movement query remains based on the actual payment movements.
    assert "cash_disbursements" in source and "purchase_match" in source


def test_finance_dashboard_separates_current_and_historical_cash_and_exposes_balance_metrics():
    import inspect
    from app.main import simple_finance_dashboard

    source = inspect.getsource(simple_finance_dashboard)
    assert "current_summary_result = simple_finance_summary(as_of=today" in source
    assert "period_summary_result = simple_finance_summary(" in source
    assert '"current_cash_balances"' in source
    assert '"period_cash_balances"' in source
    assert '"known_current_assets"' in source
    assert '"total_debt"' in source
    assert '"working_capital"' in source
    assert '"active_count"' in source
    assert '"active_cycles_accumulated_cost"' in source
    assert "current_cycle_data = (" in source
    assert "year=today.year, month=today.month, as_of=today" in source
    assert '"unassigned_production_costs": current_cycle_data.get("unassigned_production_costs", [])' in source


def test_finance_trend_includes_biofloc_consumption_by_local_application_month():
    import inspect
    from app.main import simple_finance_trend

    source = inspect.getsource(simple_finance_trend)
    assert "biofloc_totals AS" in source
    assert "cost_detail" in source
    assert "America/Bogota" in source
    assert "biofloc_expense" in source
    assert "biofloc_source_complete" in source


def test_cycle_financial_summary_respects_optional_date_cutoff_for_current_month():
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    assert "as_of: date | None = None" in source
    assert "period_end=min(month_end,as_of)" in source
    assert "t.transaction_date<=%s" in source
    assert "detail_date<=period_end" in source


def test_financial_statements_and_dashboard_share_the_same_reporting_cutoff():
    import inspect
    from app.main import simple_finance_dashboard, simple_financial_statements

    statement_source = inspect.getsource(simple_financial_statements)
    dashboard_source = inspect.getsource(simple_finance_dashboard)
    assert "as_of: date | None = None" in statement_source
    assert "period_end=min(month_end,as_of)" in statement_source
    assert "as_of=period_end" in statement_source
    assert "as_of=period_cutoff" in dashboard_source
    assert "current_summary_result = simple_finance_summary(as_of=today" in dashboard_source


def test_financial_statements_support_full_history_with_accumulated_costs():
    import inspect
    from app.main import simple_financial_statements

    source=inspect.getsource(simple_financial_statements)
    assert 'all_periods=month=="all"' in source
    assert 'period_label="all"' in source
    assert "first_activity_date" in source
    assert "accumulated_cycle_production" in source
    assert "incomplete_accumulated_cycles" in source
    assert '"all_history":all_periods' in source


def test_shared_expenses_are_reported_as_expenses_not_production_costs():
    from app.main import _build_income_statement

    result = _build_income_statement(
        [
            {"name": "Energía", "category_type": "EXPENSE", "is_shared_expense": True, "amount": "200000"},
            {"name": "Mano de obra", "category_type": "EXPENSE", "is_shared_expense": True, "amount": "60000"},
            {"name": "Alimento", "category_type": "EXPENSE", "is_shared_expense": False, "amount": "125000"},
            {"name": "Otros gastos", "category_type": "EXPENSE", "is_shared_expense": False, "amount": "40000"},
            {"name": "Intereses y financiación", "category_type": "EXPENSE", "is_shared_expense": False, "amount": "1945"},
            {"name": "Venta de pescado", "category_type": "INCOME", "is_shared_expense": False, "amount": "500000"},
            {"name": "Aportes del propietario", "category_type": "INCOME", "is_shared_expense": False, "amount": "900000"},
        ],
        Decimal("300000"),
        True,
        None,
    )

    assert result["production_cost"] == "425000.00"
    assert result["operating_expenses"] == "300000.00"
    assert result["shared_expenses"] == "260000.00"
    assert result["financial_expenses"] == "1945.00"
    assert result["gross_profit"] == "75000.00"
    assert result["operating_profit"] == "-225000.00"
    assert result["net_profit"] == "-226945.00"


def test_operating_revenue_counts_only_fish_sales_across_financial_views():
    import inspect
    from app.main import (
        simple_finance_summary,
        cycle_financial_summary,
        simple_financial_statements,
        _build_income_statement,
    )

    summary_source = inspect.getsource(simple_finance_summary)
    cycle_source = inspect.getsource(cycle_financial_summary)
    statements_source = inspect.getsource(simple_financial_statements)
    income_builder_source = inspect.getsource(_build_income_statement)

    assert "c.name IN ('Venta de pescado','Venta de tilapia')" in summary_source
    assert "c.name IN ('Venta de pescado','Venta de tilapia')" in cycle_source
    assert "c.name IN ('Venta de pescado','Venta de tilapia')" in statements_source
    assert 'name in {"Venta de pescado","Venta de tilapia"}' in income_builder_source


def test_effective_cash_movement_queries_respect_reversal_dates():
    from pathlib import Path
    import inspect
    from app.main import (
        financial_documents_aging,
        dashboard_report,
        cycle_financial_summary,
        simple_finance_summary,
        simple_financial_statements,
    )

    code = (Path(__file__).resolve().parents[1] / "app" / "main.py").read_text(encoding="utf-8")
    balance_source = inspect.getsource(main_module.lock_and_get_cash_balance)
    assert "WHEN movement_type='EXPENSE' THEN -amount" in balance_source
    assert "reversal_of_movement_id IS NULL" not in balance_source
    assert "NOT EXISTS" not in balance_source

    # Historical reports must retain original and signed reversal movements,
    # with their own movement_date controlling the reporting cutoff.
    for report in (
        financial_documents_aging,
        dashboard_report,
        cycle_financial_summary,
        simple_finance_summary,
        simple_financial_statements,
    ):
        source = inspect.getsource(report)
        assert "reversal_of_movement_id IS NULL" not in source
        assert "NOT EXISTS (SELECT 1 FROM simple_cash_movements rev" not in source

    # The cash history must expose both the original and its signed reversal
    # so the user can audit the correction in the UI.
    list_source = code.split('def list_simple_cash_movements', 1)[1].split('\n\n', 1)[0]
    assert "reversal_of_movement_id IS NULL" not in list_source
    assert "NOT EXISTS" not in list_source




def test_reversed_movements_do_not_block_cash_opening_date_validation():
    import inspect
    from app.main import update_simple_cash_account

    source = inspect.getsource(update_simple_cash_account)
    assert "m.reversal_of_movement_id IS NULL" in source
    assert "rev.reversal_of_movement_id=m.id" in source


def test_owner_contributions_only_count_paid_transactions_in_equity_and_trend():
    import inspect
    from app.main import simple_finance_trend, simple_financial_statements

    trend_source = inspect.getsource(simple_finance_trend)
    statements_source = inspect.getsource(simple_financial_statements)
    assert "c.name='Aportes del propietario' AND t.status='PAID'" in trend_source
    assert "c.name='Aportes del propietario' AND t.status='PAID'" in statements_source


def test_fixed_asset_retirement_is_soft_and_preserves_history():
    import inspect
    from app.main import archive_simple_fixed_asset

    source = inspect.getsource(archive_simple_fixed_asset)
    assert "SET is_active=FALSE" in source
    assert "DELETE FROM simple_fixed_assets" not in source



def test_balance_sheet_allows_empty_fixed_asset_register():
    import inspect
    from app.main import simple_financial_statements

    source = inspect.getsource(simple_financial_statements)
    assert 'fixed_assets_value=Decimal(fixed_assets_row["total"] or 0)' in source
    assert 'balance_status="COMPLETE" if not balance_missing_components else "INCOMPLETE"' in source
    assert '"status":balance_status' in source
    assert '"missing_components":balance_missing_components' in source
    assert 'abs(balance_difference)>Decimal("0.01")' in source
    assert 'not fixed_assets_registered' in source
    assert 'fixed_assets_registered and fixed_assets_count == 0' not in source
    assert 'aún no existe un registro de activos' not in source


def test_financial_report_liquidity_includes_current_loan_principal_and_uses_biofloc_efficiency_path():
    import inspect
    from app.main import simple_financial_statements

    source = inspect.getsource(simple_financial_statements)
    assert "current_liabilities=(payable+current_loan_principal_due)" in source
    assert '"current_loan_principal_due_12_months":str(current_loan_principal_due)' in source
    assert "payload->'eficiencia'->>'costo_por_kg'" in source
    assert "payload->'eficiencia'->>'costo_por_kg_motivo'" in source
    assert "SELECT DISTINCT ON (payload->'lote'->>'codigo')" in source
    assert "ORDER BY payload->'lote'->>'codigo',synced_at DESC" in source


def test_cycle_financial_report_exposes_direct_cost_components_and_harvest_volume():
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    assert '"biofloc_cost_components"' in source
    assert '"fingerlings"' in source
    assert '"feed"' in source
    assert '"biofloc_supplies"' in source
    assert '"harvested_kg"' in source
    assert '"sold_kg"' in source


def test_cycle_financial_summary_exposes_shared_expense_details():
    import inspect
    from app.main import cycle_financial_summary

    source = inspect.getsource(cycle_financial_summary)
    assert "allocation_detail_rows=cursor.fetchall()" in source
    assert '"shared_expense_details":allocation_details_by_cycle.get(code,[])' in source
    assert '"category":allocation["category_name"]' in source
    assert '"description":allocation["description"]' in source


def test_loan_interest_obligation_must_be_paid_through_loan_module():
    import inspect
    from app.main import settle_simple_finance_transaction

    source = inspect.getsource(settle_simple_finance_transaction)
    assert "simple_loan_id" in source
    assert "Esta obligación corresponde a una cuota de préstamo" in source
    assert "Registra el pago desde el módulo Préstamos" in source


def test_finance_transaction_listing_exposes_loan_link_for_payable_guard():
    import inspect
    from app.main import list_simple_finance_transactions

    source = inspect.getsource(list_simple_finance_transactions)
    assert "t.simple_loan_id" in source


def test_remaining_grace_interest_is_added_to_first_unpaid_installment():
    schedule = build_loan_schedule(
        {
            "principal_amount": Decimal("100000.00"),
            "outstanding_balance": Decimal("50000.00"),
            "annual_interest_rate": Decimal("26"),
            "installments_count": 3,
            "grace_period_months": 1,
            "grace_interest_pending": Decimal("1200.00"),
            "start_date": date(2026, 1, 31),
        },
        {1},
    )

    assert schedule
    assert schedule[0]["installment_number"] == 2
    assert Decimal(schedule[0]["grace_interest_amount"]) == Decimal("1200.00")
    assert Decimal(schedule[0]["installment_amount"]) == (
        Decimal(schedule[0]["principal_amount"])
        + Decimal(schedule[0]["interest_amount"])
        + Decimal("1200.00")
    )
    assert all(Decimal(item["grace_interest_amount"]) == 0 for item in schedule[1:])



def test_loan_interest_obligations_cannot_be_edited_or_cancelled_from_generic_finance():
    import inspect
    from app.main import update_simple_finance_transaction, cancel_simple_finance_transaction

    update_source = inspect.getsource(update_simple_finance_transaction)
    cancel_source = inspect.getsource(cancel_simple_finance_transaction)
    assert "simple_loan_id" in update_source
    assert "Las obligaciones de intereses se administran desde el módulo Préstamos." in update_source
    assert "simple_loan_id" in cancel_source
    assert "Las obligaciones de intereses se administran desde el módulo Préstamos." in cancel_source


def test_historical_financial_reports_exclude_late_created_backdated_transactions():
    import inspect
    from app.main import simple_finance_summary, simple_finance_trend, simple_financial_statements

    summary_source = inspect.getsource(simple_finance_summary)
    trend_source = inspect.getsource(simple_finance_trend)
    statements_source = inspect.getsource(simple_financial_statements)

    # A record entered after the reporting cutoff must not be retroactively
    # included in an earlier period merely because transaction_date was backdated.
    assert "(financial_transactions.created_at AT TIME ZONE 'America/Bogota')::date<=%s::date" in summary_source
    assert "(t.created_at AT TIME ZONE 'America/Bogota')::date <" in trend_source
    assert statements_source.count("(t.created_at AT TIME ZONE 'America/Bogota')::date<=%s") == 3


def test_extra_principal_reduces_remaining_interest_and_reversal_restores_original_schedule():
    original_loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("100000.00"),
        "annual_interest_rate": Decimal("26"),
        "installments_count": 4,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2027, 1, 1),
    }
    original_schedule = build_loan_schedule(original_loan)
    original_interest = sum(
        (Decimal(row["interest_amount"]) for row in original_schedule),
        Decimal("0.00"),
    )

    after_extra_payment = {
        **original_loan,
        "outstanding_balance": Decimal("75000.00"),
    }
    reduced_schedule = build_loan_schedule(after_extra_payment)
    reduced_interest = sum(
        (Decimal(row["interest_amount"]) for row in reduced_schedule),
        Decimal("0.00"),
    )

    after_reversal = {
        **original_loan,
        "outstanding_balance": Decimal("100000.00"),
    }
    restored_schedule = build_loan_schedule(after_reversal)

    assert reduced_interest < original_interest
    assert sum(
        (Decimal(row["principal_amount"]) for row in reduced_schedule),
        Decimal("0.00"),
    ) == Decimal("75000.00")
    assert restored_schedule == original_schedule
