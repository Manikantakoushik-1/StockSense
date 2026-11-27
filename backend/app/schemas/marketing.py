from datetime import date
from typing import Literal
from pydantic import BaseModel, Field, ConfigDict


GrowthMetric = Literal["revenue", "units_sold"]


class MarketingFiltersResponse(BaseModel):
    dataset_id: str
    date_min: date | None
    date_max: date | None
    categories: list[str]
    products: list[dict]
    transaction_id_column_available: bool
    identified_basket_count: int


class GrowthProductItem(BaseModel):
    product_key: str
    product: str
    category: str
    current_revenue: float
    previous_revenue: float
    current_units: float
    previous_units: float
    current_value: float
    previous_value: float
    change_pct: float | None
    classification: Literal["Growing", "Stable", "Declining", "New / non-comparable"]


class ProductGrowthResponse(BaseModel):
    dataset_id: str
    metric: GrowthMetric
    threshold_pct: float
    current_date_from: date
    current_date_to: date
    comparison_date_from: date
    comparison_date_to: date
    current_total: float
    previous_total: float
    overall_change_pct: float | None
    growing_count: int
    stable_count: int
    declining_count: int
    new_count: int
    items: list[GrowthProductItem]


class DiscountSimulationRequest(BaseModel):
    product_key: str = Field(min_length=1, max_length=255)
    discount_pct: float = Field(ge=0, le=90)
    start_date: date | None = None
    end_date: date | None = None


class DiscountSimulationResponse(BaseModel):
    dataset_id: str
    product_key: str
    product: str
    date_from: date
    date_to: date
    discount_pct: float
    baseline_units: float
    average_selling_price: float
    discounted_unit_price: float
    baseline_revenue: float
    discounted_revenue_same_volume: float
    unit_cost_available: bool
    average_unit_cost: float | None = None
    baseline_gross_profit: float | None = None
    projected_gross_profit_same_volume: float | None = None
    baseline_gross_margin_pct: float | None = None
    projected_gross_margin_pct: float | None = None
    break_even_volume_units: float | None = None
    required_volume_uplift_pct: float | None = None
    break_even_possible: bool
    warnings: list[str]


class ProductAssociationItem(BaseModel):
    product_a_key: str
    product_a: str
    product_b_key: str
    product_b: str
    pair_count: int
    support_pct: float
    confidence_a_to_b_pct: float
    confidence_b_to_a_pct: float
    lift: float
    strength: Literal["Strong", "Moderate", "Weak"]


class ProductAssociationsResponse(BaseModel):
    dataset_id: str
    available: bool
    identified_basket_count: int
    product_count_in_baskets: int
    min_support_pct: float
    min_confidence_pct: float
    pairs: list[ProductAssociationItem]
    note: str | None = None
