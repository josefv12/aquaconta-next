from __future__ import annotations

from dataclasses import dataclass
from datetime import date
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

def cycles_active_for_expense(
    expense: dict[str, object],
    lot_records: Iterable[dict[str, object]],
) -> list[dict[str, str | None]]:
    """Return production cycles active on the expense date, respecting tank scope."""
    if expense.get("lote_id") is not None:
        return []

    raw_expense_date = expense.get("fecha")
    try:
        expense_date = date.fromisoformat(str(raw_expense_date)[:10])
    except (TypeError, ValueError):
        return []

    expense_tank = expense.get("estanque_id")
    eligible: list[dict[str, str | None]] = []
    for record in lot_records:
        lot_value = record.get("payload")
        lot = lot_value if isinstance(lot_value, dict) else record
        raw_start = lot.get("fecha_siembra")
        try:
            start_date = date.fromisoformat(str(raw_start)[:10])
        except (TypeError, ValueError):
            continue
        if start_date > expense_date:
            continue

        raw_close = lot.get("fecha_cierre")
        if raw_close:
            try:
                close_date = date.fromisoformat(str(raw_close)[:10])
            except (TypeError, ValueError):
                continue
            if close_date < expense_date:
                continue
        else:
            status_value = lot.get("estado")
            status = str(status_value.get("nombre", "") if isinstance(status_value, dict) else status_value or "").strip().upper()
            if status != "ACTIVO":
                continue

        tank_id = lot.get("estanque_id")
        if expense_tank is not None and str(tank_id) != str(expense_tank):
            continue

        cycle_id = lot.get("codigo") or record.get("source_external_id")
        if cycle_id is None:
            continue
        eligible.append({
            "cycle_external_id": str(cycle_id),
            "tank_external_id": str(tank_id) if tank_id is not None else None,
        })

    return sorted(eligible, key=lambda cycle: cycle["cycle_external_id"] or "")

