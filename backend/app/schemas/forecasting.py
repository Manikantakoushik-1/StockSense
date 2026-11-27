from datetime import date, datetime
from pydantic import BaseModel, Field


class ForecastProductItem(BaseModel):
    product: str
    first_sale_date: date
    last_sale_date: date
    calendar_days: int
    sales_days: int
    zero_filled_days: int
    sales_day_coverage_pct: float
    total_units_sold: float
    eligible: bool
    eligibility_message: str | None = None


class ForecastProductsResponse(BaseModel):
    dataset_id: str
    minimum_calendar_days: int
    minimum_sales_days: int
    products: list[ForecastProductItem]


class ForecastHistoryPoint(BaseModel):
    date: date
    actual_demand: float
    zero_filled: bool


class ForecastEvaluationPoint(BaseModel):
    date: date
    actual_demand: float
    model_prediction: float
    seasonal_naive_prediction: float


class FutureForecastPoint(BaseModel):
    date: date
    predicted_demand: float


class FeatureImportanceItem(BaseModel):
    feature: str
    importance: float


class ForecastEvaluation(BaseModel):
    strategy: str
    training_observations: int
    testing_observations: int
    split_date: date
    model_mae: float
    model_rmse: float
    baseline_name: str
    baseline_mae: float
    baseline_rmse: float
    model_mae_skill_pct: float | None = None
    model_beats_baseline: bool


class ForecastCoverage(BaseModel):
    first_sale_date: date
    last_sale_date: date
    calendar_days: int
    sales_days: int
    zero_filled_days: int
    sales_day_coverage_pct: float
    total_units_sold: float


class ForecastResponse(BaseModel):
    dataset_id: str
    product: str
    model_name: str
    model_version: str
    horizon_days: int = Field(ge=1, le=30)
    computed_at: datetime
    target: str
    granularity: str
    coverage: ForecastCoverage
    evaluation: ForecastEvaluation
    recent_history: list[ForecastHistoryPoint]
    holdout: list[ForecastEvaluationPoint]
    future: list[FutureForecastPoint]
    feature_importance: list[FeatureImportanceItem]
    warnings: list[str]
