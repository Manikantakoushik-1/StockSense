from datetime import date

from app.models import Dataset, SalesRecord
from app.services.marketing import (
    get_product_associations,
    get_product_growth,
    simulate_discount,
)


def test_product_growth_uses_equal_length_comparison_periods(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    result = get_product_growth(
        db_session,
        dataset,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 2),
        metric="revenue",
        threshold_pct=10,
    )

    assert result["current_date_from"] == date(2026, 2, 1)
    assert result["current_date_to"] == date(2026, 2, 2)
    assert result["comparison_date_from"] == date(2026, 1, 30)
    assert result["comparison_date_to"] == date(2026, 1, 31)
    assert result["current_total"] == 500
    assert result["previous_total"] == 300
    assert result["overall_change_pct"] == 66.67
    by_product = {item["product"]: item for item in result["items"]}
    assert by_product["Wireless Mouse"]["change_pct"] == 200.0
    assert by_product["Wireless Mouse"]["classification"] == "Growing"
    assert by_product["USB Hub"]["change_pct"] == 0.0
    assert by_product["USB Hub"]["classification"] == "Stable"


def test_growth_handles_missing_previous_baseline_and_threshold(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    result = get_product_growth(
        db_session,
        dataset,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 2),
        metric="units_sold",
        threshold_pct=100,
    )
    mouse = next(item for item in result["items"] if item["product"] == "Wireless Mouse")
    assert mouse["change_pct"] == 200.0
    assert mouse["classification"] == "Growing"


def test_discount_scenario_calculates_margin_and_volume_uplift(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    result = simulate_discount(
        db_session,
        dataset,
        product_key="P-1",
        discount_pct=20,
        start_date=date(2026, 1, 30),
        end_date=date(2026, 2, 2),
    )

    assert result["baseline_units"] == 4.0
    assert result["average_selling_price"] == 100.0
    assert result["discounted_unit_price"] == 80.0
    assert result["baseline_revenue"] == 400.0
    assert result["discounted_revenue_same_volume"] == 320.0
    assert result["average_unit_cost"] == 40.0
    assert result["baseline_gross_profit"] == 240.0
    assert result["projected_gross_profit_same_volume"] == 160.0
    assert result["break_even_volume_units"] == 6.0
    assert result["required_volume_uplift_pct"] == 50.0
    assert result["break_even_possible"] is True


def test_discount_reports_unavailable_cost_when_cost_data_is_incomplete(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    dataset.columns = ["Date", "Product", "Quantity", "Unit Price", "Transaction ID"]
    db_session.commit()
    result = simulate_discount(
        db_session,
        dataset,
        product_key="P-1",
        discount_pct=10,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 2),
    )
    assert result["unit_cost_available"] is False
    assert result["baseline_gross_profit"] is None
    assert result["break_even_possible"] is False


def test_market_basket_finds_product_pairs_and_computes_metrics(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    db_session.add_all([
        SalesRecord(
            dataset_id=dataset.id, source_row_number=10,
            transaction_date=date(2026, 2, 2), transaction_id="BASKET-1",
            product_id="P-1", product="Wireless Mouse", category="Accessories",
            quantity=1, unit_price=100, unit_cost=40, current_stock=20, revenue=100,
        ),
        SalesRecord(
            dataset_id=dataset.id, source_row_number=11,
            transaction_date=date(2026, 2, 2), transaction_id="BASKET-1",
            product_id="P-2", product="USB Hub", category="Electronics",
            quantity=1, unit_price=200, unit_cost=120, current_stock=12, revenue=200,
        ),
    ])
    db_session.commit()

    result = get_product_associations(
        db_session, dataset, min_support_pct=1, min_confidence_pct=1
    )
    assert result["available"] is True
    assert result["identified_basket_count"] == 5
    assert len(result["pairs"]) == 1
    pair = result["pairs"][0]
    assert pair["pair_count"] == 1
    assert pair["support_pct"] == 20.0
    assert pair["confidence_a_to_b_pct"] == 33.33
    assert pair["confidence_b_to_a_pct"] == 33.33
    assert pair["lift"] == 0.556


def test_market_basket_explains_missing_transaction_id_column(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    dataset.columns = ["Date", "Product", "Quantity", "Unit Price"]
    db_session.commit()
    result = get_product_associations(db_session, dataset)
    assert result["available"] is False
    assert result["pairs"] == []
    assert "Transaction ID" in result["note"]


def test_market_basket_with_one_product_per_transaction_returns_explanation(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    result = get_product_associations(db_session, dataset)
    assert result["available"] is True
    assert result["identified_basket_count"] == 4
    assert result["pairs"] == []
    assert "at least two distinct products" in result["note"]


def test_product_first_appearing_in_current_window_is_non_comparable(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    db_session.add(
        SalesRecord(
            dataset_id=dataset.id, source_row_number=12,
            transaction_date=date(2026, 2, 2), transaction_id="NEW-PRODUCT-1",
            product_id="P-NEW", product="New Accessory", category="Accessories",
            quantity=2, unit_price=50, unit_cost=20, current_stock=8, revenue=100,
        )
    )
    db_session.commit()
    result = get_product_growth(
        db_session, dataset,
        start_date=date(2026, 2, 1), end_date=date(2026, 2, 2),
        metric="revenue",
    )
    new_product = next(item for item in result["items"] if item["product_key"] == "P-NEW")
    assert new_product["previous_value"] == 0
    assert new_product["change_pct"] is None
    assert new_product["classification"] == "New / non-comparable"
