from pathlib import Path


def test_legacy_loan_interest_backfill_preserves_paid_history_and_links_installments():
    migration = (
        Path(__file__).resolve().parents[2]
        / "database"
        / "migrations"
        / "0045_backfill_legacy_loan_interest_accruals.sql"
    ).read_text(encoding="utf-8")

    assert "p.financial_transaction_id = t.id" in migration
    assert "p.reversed_at IS NULL" in migration
    assert "t.status = 'PAID'" in migration
    assert "t.amount = (p.interest_amount + p.grace_interest_amount)" in migration
    assert "simple_loan_installment_number = p.installment_number" in migration


def test_legacy_loan_interest_backfill_creates_only_missing_unpaid_installments():
    migration = (
        Path(__file__).resolve().parents[2]
        / "database"
        / "migrations"
        / "0045_backfill_legacy_loan_interest_accruals.sql"
    ).read_text(encoding="utf-8")

    assert "WHERE status = 'ACTIVE'" in migration
    assert "AND (outstanding_balance > 0 OR grace_interest_pending > 0)" in migration
    assert "p.reversed_at IS NULL" in migration
    assert "remaining_numbers" in migration
    assert "loan_row.installments_count" in migration
    assert "loan_row.grace_period_months + installment_number" in migration
    assert "ON CONFLICT (simple_loan_id, simple_loan_installment_number)" in migration
    assert "DO NOTHING" in migration
    assert "'PENDING', 0, loan_row.id, installment_number" in migration
    assert "DELETE FROM" not in migration


def test_legacy_loan_interest_backfill_uses_same_effective_monthly_rate_and_rounding():
    migration = (
        Path(__file__).resolve().parents[2]
        / "database"
        / "migrations"
        / "0045_backfill_legacy_loan_interest_accruals.sql"
    ).read_text(encoding="utf-8")

    assert "power(1 + loan_row.annual_interest_rate / 100, 1.0 / 12.0) - 1" in migration
    assert "round(principal_balance * monthly_rate, 2)" in migration
    assert "round(loan_row.grace_interest_pending, 2)" in migration
    assert "IF item_index = 1 THEN" in migration
    assert "cardinality(paid_numbers) = 0" not in migration
    assert "calc_principal_amount := round(installment_amount - interest_amount, 2)" in migration
    assert "greatest(0, round(principal_balance - calc_principal_amount, 2))" in migration


def test_backfill_allocates_remaining_grace_interest_after_prior_paid_installment():
    migration = (
        Path(__file__).resolve().parents[2]
        / "database"
        / "migrations"
        / "0045_backfill_legacy_loan_interest_accruals.sql"
    ).read_text(encoding="utf-8")
    assert "IF item_index = 1 THEN" in migration
    assert "cardinality(paid_numbers) = 0" not in migration
