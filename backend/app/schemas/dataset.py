from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field


class DatasetRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    original_filename: str
    status: str
    rows_received: int
    accepted_rows: int
    rejected_rows: int
    columns: list[str]
    quality_report: dict
    date_min: date | None
    date_max: date | None
    created_at: datetime


class DatasetUploadResponse(BaseModel):
    dataset: DatasetRead
    duplicate: bool = False
    message: str


class SalesRecordRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_row_number: int
    transaction_date: date
    transaction_id: str | None
    product_id: str | None
    product: str
    category: str
    quantity: float
    unit_price: float
    unit_cost: float | None
    current_stock: float | None
    revenue: float


class DatasetPreviewResponse(BaseModel):
    dataset_id: str
    total_rows: int
    limit: int
    records: list[SalesRecordRead]


class HealthResponse(BaseModel):
    status: str
    service: str
    database: str | None = None
