from app.services.inventory import calculate_replenishment, service_level_z


def test_replenishment_formula_and_recommendation():
    result = calculate_replenishment(
        average_daily_demand=5.0,
        daily_demand_std=2.0,
        lead_time_days=4,
        service_level=0.95,
        review_period_days=6,
        on_hand_quantity=10.0,
        reserved_quantity=2.0,
        on_order_quantity=3.0,
    )
    assert round(result["z_score"], 3) == 1.645
    assert round(result["safety_stock"], 2) == 6.58
    assert round(result["reorder_point"], 2) == 26.58
    assert round(result["target_stock"], 2) == 56.58
    assert result["inventory_position"] == 11.0
    assert result["recommended_order_quantity"] == 46
    assert result["status"] == "Reorder now"


def test_stock_unavailable_does_not_invent_order_quantity():
    result = calculate_replenishment(
        average_daily_demand=2.0, daily_demand_std=1.0,
        lead_time_days=7, service_level=0.95, review_period_days=7,
        on_hand_quantity=None,
    )
    assert result["status"] == "Stock unavailable"
    assert result["recommended_order_quantity"] is None


def test_out_of_stock_and_reserved_stock():
    result = calculate_replenishment(
        average_daily_demand=3.0, daily_demand_std=0.0,
        lead_time_days=5, service_level=0.90, review_period_days=7,
        on_hand_quantity=4.0, reserved_quantity=4.0, on_order_quantity=0.0,
    )
    assert result["available_quantity"] == 0
    assert result["status"] == "Out of stock"


def test_service_level_z_is_monotonic():
    assert service_level_z(0.99) > service_level_z(0.95) > service_level_z(0.90)
