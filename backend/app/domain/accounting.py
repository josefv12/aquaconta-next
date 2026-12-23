from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Iterable

CENT = Decimal("0.01")
ZERO = Decimal("0.00")


def money(value: Decimal | int | str) -> Decimal:
    return Decimal(str(value)).quantize(CENT, rounding=ROUND_HALF_UP)


@dataclass(frozen=True, slots=True)
class JournalLine:
    account_id: str
    debit: Decimal = ZERO
    credit: Decimal = ZERO


def validate_journal_entry(lines: Iterable[JournalLine]) -> tuple[Decimal, Decimal]:
    entries = tuple(lines)
    if len(entries) < 2:
        raise ValueError("An accounting entry requires at least two lines")

    for line in entries:
        debit = money(line.debit)
        credit = money(line.credit)
        if debit < ZERO or credit < ZERO:
            raise ValueError("Debit and credit amounts cannot be negative")
        if (debit > ZERO) == (credit > ZERO):
            raise ValueError("Each journal line must contain either debit or credit, not both")

    total_debit = sum((money(line.debit) for line in entries), ZERO)
    total_credit = sum((money(line.credit) for line in entries), ZERO)

    if total_debit <= ZERO or total_debit != total_credit:
        raise ValueError("Accounting entry must balance and have a positive total")

    return total_debit, total_credit


def split_amount_equally(total: Decimal | int | str, parts: int) -> list[Decimal]:
    amount = money(total)
    if amount <= ZERO:
        raise ValueError("Amount must be greater than zero")
    if parts < 1:
        raise ValueError("At least one allocation is required")

    cents = int(amount * 100)
    base, remainder = divmod(cents, parts)
    return [
        Decimal(base + (1 if index < remainder else 0)) / 100
        for index in range(parts)
    ]


def account_balance(nature: str, debit: Decimal, credit: Decimal) -> Decimal:
    debit_amount = money(debit)
    credit_amount = money(credit)
    if nature in {"ASSET", "COST", "EXPENSE"}:
        return money(debit_amount - credit_amount)
    if nature in {"LIABILITY", "EQUITY", "INCOME"}:
        return money(credit_amount - debit_amount)
    raise ValueError(f"Unsupported account nature: {nature}")
