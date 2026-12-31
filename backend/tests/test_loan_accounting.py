from datetime import date
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.main import (
    _calculate_known_working_capital,
    build_loan_schedule,
    loan_monthly_rate,
    _loan_principal_due_within_twelve_months,
    validate_simple_loan_payment_date,
    validate_simple_loan_reversal_date,
)


def test_loan_schedule_uses_effective_monthly_rate_and_reconciles_principal():
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("100000.00"),
        "annual_interest_rate": Decimal("26.00000"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2026, 10, 14),
        "maturity_date": date(2026, 12, 14),
    }

    schedule = build_loan_schedule(loan)

    assert len(schedule) == 2
    assert schedule[0]["installment_number"] == 1
    assert schedule[0]["due_date"] == "2026-11-14"
    assert schedule[1]["due_date"] == "2026-12-14"
    assert Decimal(schedule[0]["interest_amount"]) == Decimal("1944.60")
    assert sum(
        (Decimal(item["principal_amount"]) for item in schedule),
        Decimal("0.00"),
    ) == Decimal("100000.00")
    assert Decimal(schedule[-1]["closing_balance"]) == Decimal("0.00")


def test_loan_schedule_ignores_stale_maturity_date_and_uses_monthly_installment_count():
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("100000.00"),
        "annual_interest_rate": Decimal("0"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2026, 10, 14),
        # Legacy records may have maturity_date one month after the real last installment.
        "maturity_date": date(2027, 1, 14),
    }

    schedule = build_loan_schedule(loan)

    assert [item["due_date"] for item in schedule] == ["2026-11-14", "2026-12-14"]


def test_remaining_schedule_recalculates_interest_on_outstanding_principal():
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("50000.00"),
        "annual_interest_rate": Decimal("26.00000"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2026, 10, 14),
        "maturity_date": date(2026, 12, 14),
    }

    schedule = build_loan_schedule(loan, {1})

    assert len(schedule) == 1
    assert schedule[0]["installment_number"] == 2
    assert Decimal(schedule[0]["opening_balance"]) == Decimal("50000.00")
    assert Decimal(schedule[0]["principal_amount"]) == Decimal("50000.00")
    assert Decimal(schedule[0]["interest_amount"]) == Decimal("972.30")
    assert Decimal(schedule[0]["closing_balance"]) == Decimal("0.00")


def test_historical_current_loan_principal_uses_balance_at_report_cutoff():
    # The loan is now paid, but at the historical cutoff the full principal was due.
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("100000.00"),
        "annual_interest_rate": Decimal("0"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2026, 10, 14),
        "maturity_date": date(2027, 1, 14),
        "status": "PAID",
        "paid_installments": [],
    }

    due = _loan_principal_due_within_twelve_months([loan], date(2026, 10, 31))

    assert due == Decimal("100000.00")


def test_current_loan_principal_uses_only_unpaid_installments():
    loan = {
        "principal_amount": Decimal("100000.00"),
        "outstanding_balance": Decimal("50000.00"),
        "annual_interest_rate": Decimal("26"),
        "installments_count": 2,
        "grace_period_months": 0,
        "grace_interest_pending": Decimal("0.00"),
        "start_date": date(2026, 10, 14),
        "status": "ACTIVE",
        "paid_installments": [1],
    }

    due = _loan_principal_due_within_twelve_months([loan], date(2026, 12, 31))

    assert due == Decimal("50000.00")


def test_working_capital_includes_loan_principal_due_within_twelve_months():
    working_capital = _calculate_known_working_capital(
        Decimal("2739812.50"),
        Decimal("0.00"),
        Decimal("50000.00"),
    )

    assert working_capital == Decimal("2689812.50")


def test_working_capital_subtracts_accounts_payable_and_current_loan_principal():
    working_capital = _calculate_known_working_capital(
        Decimal("1000000.00"),
        Decimal("120000.00"),
        Decimal("80000.00"),
    )

    assert working_capital == Decimal("800000.00")


def test_loan_monthly_rate_is_effective_annual_conversion():
    rate = loan_monthly_rate(Decimal("26"))
    assert rate > Decimal("0.019")
    assert rate < Decimal("0.020")


def test_loan_payment_date_cannot_be_in_the_future():
    with pytest.raises(HTTPException) as exc:
        validate_simple_loan_payment_date(
            date(2027, 1, 1),
            today=date(2026, 12, 31),
        )
    assert exc.value.status_code == 422


def test_loan_payment_date_accepts_today_and_past_dates():
    validate_simple_loan_payment_date(date(2026, 12, 31), today=date(2026, 12, 31))
    validate_simple_loan_payment_date(date(2026, 11, 14), today=date(2026, 12, 31))


def test_reversal_date_cannot_precede_original_payment():
    with pytest.raises(HTTPException) as exc:
        validate_simple_loan_reversal_date(
            date(2026, 11, 13),
            date(2026, 11, 14),
            today=date(2026, 12, 31),
        )
    assert exc.value.status_code == 422


def test_reversal_date_cannot_be_in_the_future():
    with pytest.raises(HTTPException) as exc:
        validate_simple_loan_reversal_date(
            date(2027, 1, 1),
            date(2026, 11, 14),
            today=date(2026, 12, 31),
        )
    assert exc.value.status_code == 422


def test_reversal_date_accepts_today_or_later_than_payment():
    validate_simple_loan_reversal_date(
        date(2026, 12, 31),
        date(2026, 11, 14),
        today=date(2026, 12, 31),
    )
