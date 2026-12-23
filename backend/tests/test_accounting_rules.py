from decimal import Decimal

import pytest

from app.domain.accounting import (
    JournalLine,
    account_balance,
    split_amount_equally,
    validate_journal_entry,
)


def test_balanced_entry_is_accepted():
    debit, credit = validate_journal_entry(
        [
            JournalLine("1105", debit=Decimal("125000.00")),
            JournalLine("4135", credit=Decimal("125000.00")),
        ]
    )
    assert debit == credit == Decimal("125000.00")


@pytest.mark.parametrize(
    "lines",
    [
        [JournalLine("1105", debit=Decimal("100"))],
        [
            JournalLine("1105", debit=Decimal("100")),
            JournalLine("4135", credit=Decimal("99.99")),
        ],
        [
            JournalLine("1105", debit=Decimal("100"), credit=Decimal("100")),
            JournalLine("4135", credit=Decimal("100")),
        ],
        [
            JournalLine("1105"),
            JournalLine("4135"),
        ],
    ],
)
def test_invalid_entries_are_rejected(lines):
    with pytest.raises(ValueError):
        validate_journal_entry(lines)


def test_equal_allocation_reconciles_remainder_to_cents():
    allocation = split_amount_equally("100.00", 3)
    assert allocation == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert sum(allocation) == Decimal("100.00")


def test_equal_allocation_rejects_invalid_inputs():
    with pytest.raises(ValueError):
        split_amount_equally("0", 3)
    with pytest.raises(ValueError):
        split_amount_equally("10", 0)


def test_account_balance_uses_nature_normal_side():
    assert account_balance("ASSET", Decimal("500"), Decimal("100")) == Decimal("400.00")
    assert account_balance("INCOME", Decimal("100"), Decimal("500")) == Decimal("400.00")
