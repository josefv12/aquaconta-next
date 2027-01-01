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


def test_financial_statement_classifies_revenue_production_and_financing():
    from decimal import Decimal
    from app.main import _build_income_statement

    result = _build_income_statement(
        [
            {"name": "Venta de tilapia", "category_type": "INCOME", "amount": Decimal("500000")},
            {"name": "Aportes del propietario", "category_type": "INCOME", "amount": Decimal("100000")},
            {"name": "Alimento", "category_type": "EXPENSE", "amount": Decimal("120000")},
            {"name": "Arriendo", "category_type": "EXPENSE", "amount": Decimal("50000")},
            {"name": "Intereses y financiación", "category_type": "EXPENSE", "amount": Decimal("10000")},
        ],
        Decimal("80000"),
        True,
        None,
    )

    assert result["revenue"] == "500000.00"
    assert result["production_cost"] == "200000.00"
    assert result["operating_expenses"] == "50000.00"
    assert result["financial_expenses"] == "10000.00"
    assert result["net_profit"] == "240000.00"
    assert result["costs_complete"] is True


def test_financial_statement_hides_profit_when_production_costs_are_incomplete():
    from decimal import Decimal
    from app.main import _build_income_statement

    result = _build_income_statement(
        [{"name": "Venta de tilapia", "category_type": "INCOME", "amount": Decimal("500000")}],
        Decimal("0"),
        False,
        "Faltan costos productivos conciliados.",
    )

    assert result["revenue"] == "500000.00"
    assert result["net_profit"] is None
    assert result["gross_profit"] is None
    assert result["costs_complete"] is False


def test_monthly_financial_statements_endpoint_is_registered():
    from app.main import app

    routes = [
        route for route in app.routes
        if getattr(route, "path", None) == "/api/v1/finance/statements"
    ]
    assert len(routes) == 1
    assert "GET" in routes[0].methods


def test_biofloc_partial_cost_snapshot_is_not_reported_as_success():
    from app.main import _biofloc_sync_status

    status, warning = _biofloc_sync_status(False)
    assert status == "PARTIAL"
    assert warning
    assert "conservó el último snapshot" in warning


def test_biofloc_complete_snapshot_is_reported_as_success():
    from app.main import _biofloc_sync_status

    assert _biofloc_sync_status(True) == ("SUCCEEDED", None)


def test_biofloc_cycle_cost_snapshot_uses_lot_id_as_stable_reference():
    from app.main import _biofloc_source_record_id

    assert _biofloc_source_record_id(
        "cycle_costs",
        {"lote": {"id": 42, "codigo": "LT-0042"}, "cost_detail": {"lote_id": 42}},
    ) == 42


def test_biofloc_inventory_snapshot_uses_product_id_as_stable_reference():
    from app.main import _biofloc_source_record_id

    assert _biofloc_source_record_id("inventory_stock", {"producto_id": 19}) == 19


def test_biofloc_purchase_snapshot_is_refreshed_with_inventory_sync():
    import inspect
    from app.main import _sync_biofloc_impl, _biofloc_source_record_id

    source = inspect.getsource(_sync_biofloc_impl)
    assert 'get_collection("/api/v1/compras/")' in source
    assert 'get_collection("/api/v1/tipos-movimiento-inventario/")' in source
    assert 'get_collection("/api/v1/movimientos-inventario/")' in source
    assert "_calculate_inventory_valuation" in source
    assert '("purchases",purchases)' in source
    assert '("inventory_movements",inventory_movements)' in source
    assert 'if entity in {"inventory_movement_types","inventory_movements"} and not inventory_movement_snapshot_complete:' in source
    assert "'purchases'" in source
    assert _biofloc_source_record_id("purchases", {"id": 77, "total": "150000"}) == 77


def test_inventory_valuation_reconciles_stock_and_weighted_average_movement_costs():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 7, "stock_actual": "5.000"}],
        [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}],
        [
            {"id": 1, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "10", "costo_total": "200", "fecha_hora": "2026-12-01T10:00:00Z"},
            {"id": 2, "producto_id": 7, "tipo_movimiento_id": 2, "cantidad": "5", "costo_total": "100", "fecha_hora": "2026-12-10T10:00:00Z"},
        ],
        date(2026, 12, 31),
    )

    assert result["complete"] is True
    assert result["value"] == "100.00"
    assert result["products_with_stock"] == 1
    assert result["products_without_valuation"] == 0


def test_inventory_valuation_is_incomplete_when_current_stock_and_movements_do_not_reconcile():
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 7, "stock_actual": "6.000"}],
        [{"id": 1, "afecta_stock": 1}],
        [{"id": 1, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "5", "costo_total": "100", "fecha_hora": "2026-12-01T10:00:00Z"}],
        datetime.now(ZoneInfo("America/Bogota")).date(),
    )

    assert result["complete"] is False
    assert result["value"] is None
    assert result["products_without_valuation"] == 1


def test_historical_inventory_valuation_uses_cutoff_movements_and_current_stock_only_for_current_reconciliation():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 7, "stock_actual": "7.000"}],
        [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}],
        [
            {"id": 1, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "10", "costo_total": "200", "fecha_hora": "2026-12-01T10:00:00Z"},
            {"id": 2, "producto_id": 7, "tipo_movimiento_id": 2, "cantidad": "5", "costo_total": "100", "fecha_hora": "2026-12-10T10:00:00Z"},
            {"id": 3, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "2", "costo_total": "40", "fecha_hora": "2027-01-01T10:00:00Z"},
        ],
        date(2026, 12, 31),
    )

    assert result["complete"] is True
    assert result["value"] == "100.00"
    assert result["movement_count"] == 2


def test_inventory_valuation_is_incomplete_when_any_movement_has_no_cost():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 7, "stock_actual": "5.000"}],
        [{"id": 1, "afecta_stock": 1}],
        [{"id": 1, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "5", "costo_total": None, "fecha_hora": "2026-12-01T10:00:00Z"}],
        date(2026, 12, 31),
    )

    assert result["complete"] is False
    assert result["value"] is None


def test_inventory_valuation_does_not_assume_empty_snapshot_means_zero_inventory():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation([], [], [], date(2026, 12, 31))
    assert result["complete"] is False
    assert result["value"] is None


def test_inventory_movement_incompleteness_marks_biofloc_sync_partial():
    from app.main import _biofloc_sync_status

    status, warning = _biofloc_sync_status(True, False)
    assert status == "PARTIAL"
    assert warning
    assert "valoración de existencias queda pendiente" in warning


def test_inventory_valuation_preserves_subunit_stock_precision():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 8, "stock_actual": "0.005"}],
        [{"id": 1, "afecta_stock": 1}],
        [{"id": 1, "producto_id": 8, "tipo_movimiento_id": 1, "cantidad": "0.005", "costo_total": "1.00", "fecha_hora": "2026-12-01T10:00:00Z"}],
        date(2026, 12, 31),
    )

    assert result["complete"] is True
    assert result["value"] == "1.00"

def test_inventory_valuation_uses_weighted_average_when_purchase_cost_changes():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 7, "stock_actual": "10.000"}],
        [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}],
        [
            {"id": 1, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "10", "costo_total": "200", "fecha_hora": "2026-12-01T10:00:00Z"},
            {"id": 2, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "10", "costo_total": "400", "fecha_hora": "2026-12-02T10:00:00Z"},
            {"id": 3, "producto_id": 7, "tipo_movimiento_id": 2, "cantidad": "10", "costo_total": "300", "fecha_hora": "2026-12-03T10:00:00Z"},
        ],
        date(2026, 12, 31),
    )

    assert result["complete"] is True
    assert result["value"] == "300.00"
    assert result["product_values"] == {"7": "300.00"}


def test_historical_inventory_valuation_ignores_malformed_future_movement():
    from datetime import date
    from app.main import _calculate_inventory_valuation

    result = _calculate_inventory_valuation(
        [{"producto_id": 7, "stock_actual": "5.000"}],
        [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}],
        [
            {"id": 1, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "10", "costo_total": "200", "fecha_hora": "2026-12-01T10:00:00Z"},
            {"id": 2, "producto_id": 7, "tipo_movimiento_id": 2, "cantidad": "5", "costo_total": "100", "fecha_hora": "2026-12-10T10:00:00Z"},
            {"id": 3, "producto_id": 7, "tipo_movimiento_id": 1, "cantidad": "2", "costo_total": None, "fecha_hora": "2027-01-02T10:00:00Z"},
        ],
        date(2026, 12, 31),
    )

    assert result["complete"] is True
    assert result["value"] == "100.00"
    assert result["movement_count"] == 2



def test_explicit_biofloc_purchase_link_endpoints_are_registered():
    from app.main import app

    routes = {
        (route.path, method)
        for route in app.routes
        for method in (getattr(route, "methods", None) or set())
    }
    assert ("/api/v1/integrations/biofloc/purchases", "GET") in routes
    assert ("/api/v1/integrations/biofloc/purchases/{purchase_id}/link", "POST") in routes

