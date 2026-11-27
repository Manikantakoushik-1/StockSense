from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

InventoryStatus = Literal[
    "Stock unavailable", "Out of stock", "Reorder now", "Low stock", "Healthy"
]
MovementType = Literal["receipt", "issue", "count_adjustment"]


class InventoryPolicyRead(BaseModel):
    lead_time_days: int
    service_level: float
    review_period_days: int
    z_score: float


class InventoryItemRead(BaseModel):
    product_key: str
    product: str
    category: str
    on_hand_quantity: float | None
    reserved_quantity: float
    on_order_quantity: float
    available_quantity: float | None
    inventory_position: float | None
    unit_cost: float | None
    stock_value: float | None
    average_daily_demand: float
    daily_demand_std: float
    sales_days: int
    calendar_days: int
    sales_day_coverage_pct: float
    safety_stock: float
    reorder_point: float
    target_stock: float
    recommended_order_quantity: int | None
    estimated_replenishment_cost: float | None
    days_of_cover: float | None
    status: InventoryStatus
    policy: InventoryPolicyRead
    updated_at: datetime | None = None


class InventoryOverviewResponse(BaseModel):
    dataset_id: str
    demand_window_start: str | None
    demand_window_end: str | None
    calendar_days: int
    summary: dict
    category_breakdown: list[dict]
    warnings: list[str]
    computed_at: datetime


class InventoryItemsResponse(BaseModel):
    dataset_id: str
    total: int
    page: int
    page_size: int
    categories: list[str]
    items: list[InventoryItemRead]


class InventoryPolicyUpdate(BaseModel):
    lead_time_days: int = Field(ge=1, le=180)
    service_level: float = Field(ge=0.90, le=0.99)
    review_period_days: int = Field(ge=1, le=60)


class InventoryMovementCreate(BaseModel):
    movement_type: MovementType
    quantity: float = Field(ge=0)
    reason: str = Field(min_length=3, max_length=255)

    @model_validator(mode="after")
    def validate_quantity(self):
        if self.movement_type != "count_adjustment" and self.quantity <= 0:
            raise ValueError("Receipt and issue quantities must be greater than zero.")
        return self


class InventoryMovementRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    product_key: str
    movement_type: str
    quantity_delta: float
    quantity_before: float
    quantity_after: float
    reason: str
    created_at: datetime


class InventoryMovementsResponse(BaseModel):
    dataset_id: str
    product_key: str
    movements: list[InventoryMovementRead]
