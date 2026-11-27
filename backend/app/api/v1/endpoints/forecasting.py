from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import Dataset
from app.schemas.forecasting import ForecastProductsResponse, ForecastResponse
from app.services.forecasting import (
    ForecastError,
    get_forecast_products,
)

from app.services.forecast_cache import get_cached_forecast

router = APIRouter(prefix="/datasets/{dataset_id}/forecast", tags=["Demand Forecasting"])


def _get_dataset(db: Session, dataset_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


@router.get("/products", response_model=ForecastProductsResponse)
def list_forecast_products(dataset_id: str, db: Session = Depends(get_db)):
    _get_dataset(db, dataset_id)
    return {
        "dataset_id": dataset_id,
        "minimum_calendar_days": 60,
        "minimum_sales_days": 12,
        "products": get_forecast_products(db, dataset_id),
    }


@router.get("", response_model=ForecastResponse)
def create_forecast(
    dataset_id: str,
    product: str = Query(..., min_length=1, max_length=255),
    horizon_days: int = Query(default=7, ge=1, le=30),
    db: Session = Depends(get_db),
):
    dataset = _get_dataset(db, dataset_id)
    try:
        return get_cached_forecast(db, dataset, product.strip(), horizon_days)
    except LookupError as exc:
        raise HTTPException(404, str(exc)) from exc
    except ForecastError as exc:
        raise HTTPException(422, str(exc)) from exc
