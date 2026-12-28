import pytest

from app.main import _validate_biofloc_inventory_snapshot


def test_inventory_snapshot_allows_initial_empty_inventory():
    _validate_biofloc_inventory_snapshot([], 0)


def test_inventory_snapshot_rejects_empty_inventory_when_records_exist():
    with pytest.raises(ValueError, match="empty inventory snapshot"):
        _validate_biofloc_inventory_snapshot([], 3)


def test_inventory_snapshot_accepts_unique_product_ids():
    _validate_biofloc_inventory_snapshot(
        [{"producto_id": 10}, {"producto_id": 11}, {"id": 12}],
        3,
    )


def test_inventory_snapshot_rejects_duplicate_product_ids():
    with pytest.raises(ValueError, match="duplicate product identifier"):
        _validate_biofloc_inventory_snapshot(
            [{"producto_id": 10}, {"id": 10}],
            2,
        )


def test_inventory_snapshot_rejects_missing_product_id():
    with pytest.raises(ValueError, match="no stable product identifier"):
        _validate_biofloc_inventory_snapshot([{"nombre": "Alimento"}], 0)


def test_inventory_snapshot_rejects_non_object_records():
    with pytest.raises(ValueError, match="is not an object"):
        _validate_biofloc_inventory_snapshot([None], 0)


def test_lots_snapshot_allows_empty_when_no_active_cycles_exist():
    _validate_biofloc_inventory_snapshot([], 0, "lots")


def test_lots_snapshot_rejects_empty_when_active_cycles_exist():
    with pytest.raises(ValueError, match="empty lots snapshot"):
        _validate_biofloc_inventory_snapshot([], 2, "lots")


def test_biofloc_explicit_incomplete_cost_status_is_respected():
    from app.main import _biofloc_source_costs_complete

    assert not _biofloc_source_costs_complete({"costos_completos": False})


def test_biofloc_explicit_complete_cost_status_is_respected():
    from app.main import _biofloc_source_costs_complete

    assert _biofloc_source_costs_complete({"costos_completos": True})


def test_biofloc_legacy_payload_without_completeness_flag_uses_detail_checks():
    from app.main import _biofloc_source_costs_complete

    assert _biofloc_source_costs_complete({})



def test_biofloc_finance_flags_are_read_from_nested_cost_detail():
    from app.main import _biofloc_finances_from_snapshot

    snapshot = {
        "cost_detail": {
            "finanzas": {
                "costos_completos": False,
                "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_PRORRATEOS",
            }
        }
    }

    assert _biofloc_finances_from_snapshot(snapshot) == {
        "costos_completos": False,
        "costos_completos_motivo": "COSTOS_INCOMPLETOS_SIN_PRORRATEOS",
    }


def test_biofloc_finance_flags_keep_legacy_top_level_fallback():
    from app.main import _biofloc_finances_from_snapshot

    snapshot = {"finanzas": {"costos_completos": False}}

    assert _biofloc_finances_from_snapshot(snapshot) == {
        "costos_completos": False
    }


def test_cycle_financial_projections_are_not_exposed_by_the_api():
    from app.main import app

    projection_routes = [
        route for route in app.routes
        if getattr(route, "path", None) == "/api/v1/cycles/{cycle_external_id}/projection"
    ]
    assert projection_routes == []
