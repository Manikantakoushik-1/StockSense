from datetime import date
from typing import Literal
from pydantic import BaseModel


class MetricComparison(BaseModel):
    current: float | None = None
    previous: float | None = None
    change_pct: float | None = None


class AnalyticsFiltersResponse(BaseModel):
    dataset_id: str
    date_min: date | None
    date_max: date | None
    categories: list[str]


class AnalyticsOverviewResponse(BaseModel):
    dataset_id: str
    date_from: date
    date_to: date
    comparison_date_from: date
    comparison_date_to: date
    currency_code: str = "INR"
    revenue: MetricComparison
    units_sold: MetricComparison
    transactions: MetricComparison | None = None
    average_order_value: MetricComparison | None = None
    gross_profit: MetricComparison | None = None
    sales_records: int = 0
    product_count: int = 0
    category_count: int = 0
    gross_margin_pct: float | None = None
    transaction_count_available: bool = True
    transaction_count_note: str | None = None
    gross_profit_available: bool = True
    gross_profit_note: str | None = None


class TrendPoint(BaseModel):
    period_start: str
    revenue: float
    units_sold: float
    gross_profit: float | None = None


class TrendResponse(BaseModel):
    dataset_id: str
    granularity: Literal["daily", "weekly", "monthly"]
    points: list[TrendPoint]


class CategoryPerformanceItem(BaseModel):
    category: str
    revenue: float
    units_sold: float
    product_count: int
    revenue_share_pct: float
    gross_profit: float | None = None


class CategoryPerformanceResponse(BaseModel):
    dataset_id: str
    total_revenue: float
    items: list[CategoryPerformanceItem]


class ProductPerformanceItem(BaseModel):
    product: str
    category: str
    revenue: float
    units_sold: float
    average_selling_price: float
    revenue_share_pct: float
    gross_profit: float | None = None


class ProductPerformanceResponse(BaseModel):
    dataset_id: str
    total_count: int
    limit: int
    offset: int
    sort_by: Literal["revenue", "units_sold"]
    items: list[ProductPerformanceItem]
