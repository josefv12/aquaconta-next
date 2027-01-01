from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest
from pydantic import ValidationError

from app.main import (
    InventoryPurchaseItemRequest,
    InventoryPurchaseRequest,
    _calculate_inventory_valuation,
)


def test_inventory_valuation_uses_weighted_average_cost():
    stock = [{"producto_id": 1, "stock_actual": "160"}]
    movement_types = [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "300", "fecha_hora": "2026-10-01T12:00:00Z"},
        {"id": 2, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "400", "fecha_hora": "2026-10-02T12:00:00Z"},
        {"id": 3, "producto_id": 1, "tipo_movimiento_id": 2, "cantidad": "40", "costo_total": "140", "fecha_hora": "2026-10-03T12:00:00Z"},
    ]

    result = _calculate_inventory_valuation(stock, movement_types, movements, date(2026, 10, 31))

    assert result["complete"] is True
    assert result["value"] == "560.00"
    assert result["product_values"]["1"] == "560.00"
    assert result["movement_count"] == 3


def test_inventory_valuation_historical_cutoff_ignores_future_movements_and_current_stock():
    stock = [{"producto_id": 1, "stock_actual": "200"}]
    movement_types = [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "300", "fecha_hora": "2026-10-01T12:00:00Z"},
        {"id": 2, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "400", "fecha_hora": "2026-11-01T12:00:00Z"},
    ]

    result = _calculate_inventory_valuation(stock, movement_types, movements, date(2026, 10, 31))

    assert result["complete"] is True
    assert result["value"] == "300.00"
    assert result["movement_count"] == 1
    assert result["products_with_stock"] == 1


def test_inventory_valuation_current_snapshot_must_reconcile_with_movements():
    stock = [{"producto_id": 1, "stock_actual": "99"}]
    movement_types = [{"id": 1, "afecta_stock": 1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "300", "fecha_hora": "2026-10-01T12:00:00Z"},
    ]

    result = _calculate_inventory_valuation(
        stock, movement_types, movements, datetime.now(ZoneInfo("America/Bogota")).date()
    )

    assert result["complete"] is False
    assert result["value"] is None


def test_inventory_valuation_requires_financial_purchase_detail_to_match_biofloc_entries():
    stock = [{"producto_id": 1, "stock_actual": "90"}]
    movement_types = [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "300", "fecha_hora": "2026-10-01T12:00:00Z"},
        {"id": 2, "producto_id": 1, "tipo_movimiento_id": 2, "cantidad": "10", "costo_total": "30", "fecha_hora": "2026-10-02T12:00:00Z"},
    ]
    purchases = [{"source_product_id": "1", "purchased_quantity": "100", "purchased_value": "300"}]

    result = _calculate_inventory_valuation(stock, movement_types, movements, date(2026, 10, 31), purchase_rows=purchases)

    assert result["complete"] is True
    assert result["purchase_reconciliation_complete"] is True
    assert result["purchase_reconciliation"][0]["reconciled"] is True


def test_inventory_valuation_is_pending_when_purchase_detail_does_not_match_biofloc():
    stock = [{"producto_id": 1, "stock_actual": "90"}]
    movement_types = [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "300", "fecha_hora": "2026-10-01T12:00:00Z"},
        {"id": 2, "producto_id": 1, "tipo_movimiento_id": 2, "cantidad": "10", "costo_total": "30", "fecha_hora": "2026-10-02T12:00:00Z"},
    ]
    purchases = [{"source_product_id": "1", "purchased_quantity": "95", "purchased_value": "285"}]

    result = _calculate_inventory_valuation(stock, movement_types, movements, date(2026, 10, 31), purchase_rows=purchases)

    assert result["complete"] is False
    assert result["value"] is None
    assert result["purchase_reconciliation_complete"] is False


def test_inventory_valuation_is_pending_when_biofloc_exit_cost_differs_from_weighted_average():
    stock = [{"producto_id": 1, "stock_actual": "90"}]
    movement_types = [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "100", "costo_total": "300", "fecha_hora": "2026-10-01T12:00:00Z"},
        {"id": 2, "producto_id": 1, "tipo_movimiento_id": 2, "cantidad": "10", "costo_total": "25", "fecha_hora": "2026-10-02T12:00:00Z"},
    ]

    result = _calculate_inventory_valuation(stock, movement_types, movements, date(2026, 10, 31))

    assert result["complete"] is False
    assert result["value"] is None


def test_historical_inventory_cutoff_ignores_malformed_future_movement():
    stock = [{"producto_id": 1, "stock_actual": "5"}]
    movement_types = [{"id": 1, "afecta_stock": 1}, {"id": 2, "afecta_stock": -1}]
    movements = [
        {"id": 1, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "10", "costo_total": "200", "fecha_hora": "2026-12-01T10:00:00Z"},
        {"id": 2, "producto_id": 1, "tipo_movimiento_id": 2, "cantidad": "5", "costo_total": "100", "fecha_hora": "2026-12-10T10:00:00Z"},
        {"id": 3, "producto_id": 1, "tipo_movimiento_id": 1, "cantidad": "2", "costo_total": None, "fecha_hora": "2027-01-02T10:00:00Z"},
    ]

    result = _calculate_inventory_valuation(stock, movement_types, movements, date(2026, 12, 31))

    assert result["complete"] is True
    assert result["value"] == "100.00"
    assert result["movement_count"] == 2


def test_inventory_purchase_request_rejects_duplicate_products():
    with pytest.raises(ValidationError, match="No repitas un mismo producto"):
        InventoryPurchaseRequest(
            category_id="00000000-0000-0000-0000-000000000001",
            description="Compra alimento",
            transaction_date=date(2027, 1, 1),
            items=[
                InventoryPurchaseItemRequest(source_product_id="1", product_code="AL-1", product_name="Inicio", unit="kg", quantity="10", unit_cost="3000"),
                InventoryPurchaseItemRequest(source_product_id="1", product_code="AL-1", product_name="Inicio", unit="kg", quantity="5", unit_cost="3000"),
            ],
            record_immediately=True,
            cash_location="BANK",
        )


def test_inventory_purchase_request_requires_cash_location_when_paid():
    with pytest.raises(ValidationError, match="Selecciona Caja o Banco"):
        InventoryPurchaseRequest(
            category_id="00000000-0000-0000-0000-000000000001",
            description="Compra alimento",
            transaction_date=date(2027, 1, 1),
            items=[InventoryPurchaseItemRequest(source_product_id="1", product_code="AL-1", product_name="Inicio", unit="kg", quantity="10", unit_cost="3000")],
            record_immediately=True,
        )


def test_financial_inventory_purchase_endpoints_are_registered():
    from app.main import app

    routes = {
        (route.path, method)
        for route in app.routes
        for method in (getattr(route, "methods", None) or set())
    }
    assert ("/api/v1/finance/inventory-purchases", "GET") in routes
    assert ("/api/v1/finance/inventory-purchases", "POST") in routes
