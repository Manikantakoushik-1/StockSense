from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel
from app.schemas.analytics import AnalyticsOverviewResponse

Priority = Literal['High', 'Medium', 'Low']
Area = Literal['Sales', 'Inventory', 'Forecast', 'Marketing', 'Data quality']


class Evidence(BaseModel):
    label: str
    value: str


class Recommendation(BaseModel):
    id: str
    priority: Priority
    area: Area
    title: str
    reason: str
    action: str
    evidence: list[Evidence]
    product_key: str | None = None


class ForecastSignal(BaseModel):
    product: str
    product_key: str
    forecast_from: date | None = None
    forecast_to: date | None = None
    predicted_units: float | None = None
    available_units: float | None = None
    coverage_pct: float | None = None
    model_mae: float | None = None
    baseline_mae: float | None = None
    status: Literal['Review risk', 'No modeled shortfall', 'Caution', 'Unavailable']
    note: str


class ProductSignal(BaseModel):
    product_key: str
    product: str
    category: str
    revenue: float
    revenue_share_pct: float | None
    growth_pct: float | None
    inventory_status: str | None


class InsightsResponse(BaseModel):
    dataset_id: str
    dataset_name: str
    generated_at: datetime
    rules_version: str
    window_days: int
    comparison_available: bool
    sales: AnalyticsOverviewResponse
    inventory: dict[str, int | float]
    products: list[ProductSignal]
    forecast_enabled: bool
    forecasts: list[ForecastSignal]
    recommendations: list[Recommendation]
    counts: dict[Priority, int]
    warnings: list[str]
