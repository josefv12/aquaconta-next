from datetime import date
from decimal import Decimal
from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.main import (
    SimpleBudgetInput,
    SimpleBudgetLineInput,
    SimpleCashAccountRequest,
    SimpleLoanInput,
    SimpleLoanPaymentInput,
    SimpleSettlementRequest,
    SimpleTransactionRequest,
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


def test_settlement_requires_positive_amount_and_known_cash_location():
    settlement = SimpleSettlementRequest(
        amount=Decimal("50000"),
        movement_date=date(2026, 12, 22),
        cash_location="BANK",
    )

    assert settlement.cash_location == "BANK"

    with pytest.raises(ValidationError):
        SimpleSettlementRequest(
            amount=Decimal("0"),
            movement_date=date(2026, 12, 22),
            cash_location="BANK",
        )

    with pytest.raises(ValidationError):
        SimpleSettlementRequest(
            amount=Decimal("50000"),
            movement_date=date(2026, 12, 22),
            cash_location="WALLET",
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
    )

    assert valid.annual_interest_rate == Decimal("18.5")

    with pytest.raises(ValidationError):
        SimpleLoanInput(
            lender_name="Banco",
            description="Capital de trabajo",
            principal_amount=Decimal("0"),
            start_date=date(2026, 12, 1),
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
        payment_date=date(2026, 12, 22),
        cash_location="CASH",
    )
    interest_only = SimpleLoanPaymentInput(
        principal_amount=Decimal("0"),
        interest_amount=Decimal("15000"),
        payment_date=date(2026, 12, 22),
        cash_location="CASH",
    )

    assert payment.cash_location == "CASH"
    assert payment.interest_amount == Decimal("15000")
    assert interest_only.principal_amount == Decimal("0")

    with pytest.raises(ValidationError):
        SimpleLoanPaymentInput(
            principal_amount=Decimal("250000"),
            interest_amount=Decimal("-1"),
            payment_date=date(2026, 12, 22),
            cash_location="CASH",
        )

    with pytest.raises(ValidationError):
        SimpleLoanPaymentInput(
            principal_amount=Decimal("0"),
            interest_amount=Decimal("0"),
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
