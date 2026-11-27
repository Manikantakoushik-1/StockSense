from datetime import date

from app.services.analytics import (
    get_analytics_overview,
    get_category_performance,
    get_product_performance,
    get_sales_trends,
    percent_change,
)
from app.models import Dataset


def test_percent_change_handles_zero_baseline():
    assert percent_change(150, 100) == 50.0
    assert percent_change(100, 0) is None
    assert percent_change(None, 100) is None


def test_overview_uses_database_values_and_equal_length_comparison(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    result = get_analytics_overview(
        db_session,
        dataset,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 2),
    )

    assert result["revenue"]["current"] == 500.0
    assert result["revenue"]["previous"] == 300.0
    assert result["revenue"]["change_pct"] == 66.67
    assert result["units_sold"]["current"] == 4.0
    assert result["sales_records"] == 2
    assert result["product_count"] == 2
    assert result["transactions"]["current"] == 2
    assert result["average_order_value"]["current"] == 250.0
    assert result["gross_profit"]["current"] == 260.0
    assert result["gross_margin_pct"] == 52.0
    assert result["comparison_date_from"] == date(2026, 1, 30)
    assert result["comparison_date_to"] == date(2026, 1, 31)


def test_category_and_product_aggregations_are_sorted(db_session):
    categories = get_category_performance(
        db_session, "dataset-test-001", date(2026, 2, 1), date(2026, 2, 2)
    )
    assert categories["total_revenue"] == 500.0
    assert categories["items"][0]["category"] == "Accessories"
    assert categories["items"][0]["revenue_share_pct"] == 60.0

    products = get_product_performance(
        db_session, "dataset-test-001", date(2026, 2, 1), date(2026, 2, 2),
        sort_by="revenue", limit=10, offset=0,
    )
    assert products["total_count"] == 2
    assert products["items"][0]["product"] == "Wireless Mouse"
    assert products["items"][0]["gross_profit"] == 180.0


def test_daily_weekly_monthly_trends(db_session):
    daily = get_sales_trends(
        db_session, "dataset-test-001", date(2026, 2, 1), date(2026, 2, 2), granularity="daily"
    )
    assert len(daily) == 2
    assert daily[0]["revenue"] == 300.0

    weekly = get_sales_trends(
        db_session, "dataset-test-001", date(2026, 2, 1), date(2026, 2, 2), granularity="weekly"
    )
    assert len(weekly) == 2
    assert weekly[0]["period_start"] == "2026-01-26"
    assert weekly[1]["period_start"] == "2026-02-02"

    monthly = get_sales_trends(
        db_session, "dataset-test-001", date(2026, 2, 1), date(2026, 2, 2), granularity="monthly"
    )
    assert len(monthly) == 1
    assert monthly[0]["period_start"] == "2026-02-01"
    assert monthly[0]["revenue"] == 500.0


def test_optional_metrics_are_not_fabricated_when_source_columns_missing(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    dataset.columns = ["Date", "Product", "Quantity", "Unit Price", "Category"]
    db_session.commit()
    result = get_analytics_overview(
        db_session,
        dataset,
        start_date=date(2026, 2, 1),
        end_date=date(2026, 2, 2),
    )
    assert result["gross_profit"] is None
    assert result["gross_profit_available"] is False
    assert result["transactions"] is None
    assert result["average_order_value"] is None
    assert result["transaction_count_available"] is False
