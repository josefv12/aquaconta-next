import inspect

from app.main import (
    create_simple_cash_transfer,
    cycle_financial_summary,
    dashboard_report,
    financial_documents_aging,
    lock_and_get_cash_balance,
    simple_finance_summary,
    simple_financial_statements,
)


def test_historical_cash_reports_keep_reversal_movements_by_effective_date():
    """A later reversal must not erase the original movement before its date."""
    report_functions = (
        financial_documents_aging,
        dashboard_report,
        cycle_financial_summary,
        simple_finance_summary,
        simple_financial_statements,
    )

    for report in report_functions:
        source = inspect.getsource(report)
        assert "reversal_of_movement_id IS NULL" not in source
        assert "NOT EXISTS (SELECT 1 FROM simple_cash_movements rev" not in source


def test_current_cash_balance_and_transfer_validation_include_signed_reversals():
    for operation in (lock_and_get_cash_balance, create_simple_cash_transfer):
        source = inspect.getsource(operation)
        assert "reversal_of_movement_id IS NULL" not in source
        assert "NOT EXISTS (SELECT 1 FROM simple_cash_movements rev" not in source
        assert "WHEN movement_type='EXPENSE' THEN -amount" in source
