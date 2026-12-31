from datetime import date

from app.main import _started_cycle_costs_complete


def test_historical_completeness_accepts_started_cycles_with_complete_costs():
    cycles = [
        {
            "lot": {"fecha_siembra": "2026-10-14"},
            "accumulated": {"result_complete": True},
        },
        {
            "lot": {"fecha_siembra": "2026-11-02"},
            "accumulated": {"result_complete": True},
        },
    ]

    assert _started_cycle_costs_complete(cycles, date(2026, 12, 31)) is True


def test_historical_completeness_rejects_any_started_cycle_with_incomplete_costs():
    cycles = [
        {
            "lot": {"fecha_siembra": "2026-10-14"},
            "accumulated": {"result_complete": True},
        },
        {
            "lot": {"fecha_siembra": "2026-11-02"},
            "accumulated": {"result_complete": False},
        },
    ]

    assert _started_cycle_costs_complete(cycles, date(2026, 12, 31)) is False


def test_historical_completeness_ignores_cycles_not_started_at_cutoff():
    cycles = [
        {
            "lot": {"fecha_siembra": "2027-01-05"},
            "accumulated": {"result_complete": False},
        },
        {
            "lot": {"fecha_siembra": "2026-10-14"},
            "accumulated": {"result_complete": True},
        },
    ]

    assert _started_cycle_costs_complete(cycles, date(2026, 12, 31)) is True


def test_historical_completeness_fails_closed_when_sowing_date_is_missing_or_invalid():
    assert _started_cycle_costs_complete(
        [{"lot": {}, "accumulated": {"result_complete": True}}],
        date(2026, 12, 31),
    ) is False
    assert _started_cycle_costs_complete(
        [{"lot": {"fecha_siembra": "not-a-date"}, "accumulated": {"result_complete": True}}],
        date(2026, 12, 31),
    ) is False


def test_historical_completeness_with_no_cycles_is_complete():
    assert _started_cycle_costs_complete([], date(2026, 12, 31)) is True
