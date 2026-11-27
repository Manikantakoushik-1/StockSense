from datetime import date
from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import Dataset, SalesRecord
from app.schemas.analytics import (
    AnalyticsFiltersResponse,
    AnalyticsOverviewResponse,
    CategoryPerformanceResponse,
    ProductPerformanceResponse,
    TrendResponse,
)
from app.services.analytics import (
    AnalyticsError,
    get_analytics_overview,
    get_category_performance,
    get_product_performance,
    get_sales_trends,
)

router = APIRouter(prefix="/datasets/{dataset_id}/analytics", tags=["Sales Analytics"])


def _get_dataset(db: Session, dataset_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


def _validate_dates(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="start_date must be on or before end_date.")


def _validate_category(db: Session, dataset_id: str, category: str | None) -> None:
    if not category:
        return
    exists = db.scalar(
        select(SalesRecord.id)
        .where(SalesRecord.dataset_id == dataset_id, SalesRecord.category == category)
        .limit(1)
    )
    if exists is None:
        raise HTTPException(status_code=422, detail=f"Category '{category}' does not exist in this dataset.")


@router.get("/filters", response_model=AnalyticsFiltersResponse)
def get_filters(dataset_id: str, db: Session = Depends(get_db)):
    dataset = _get_dataset(db, dataset_id)
    categories = list(
        db.scalars(
            select(SalesRecord.category)
            .where(SalesRecord.dataset_id == dataset_id)
            .distinct()
            .order_by(SalesRecord.category.asc())
        ).all()
    )
    return {
        "dataset_id": dataset_id,
        "date_min": dataset.date_min,
        "date_max": dataset.date_max,
        "categories": categories,
    }


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_overview(
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
):
    dataset = _get_dataset(db, dataset_id)
    _validate_dates(start_date, end_date)
    _validate_category(db, dataset_id, category)
    try:
        return get_analytics_overview(db, dataset, start_date, end_date, category)
    except AnalyticsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/trends", response_model=TrendResponse)
def get_trends(
    dataset_id: str,
    granularity: Literal["daily", "weekly", "monthly"] = "daily",
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    _validate_dates(start_date, end_date)
    _validate_category(db, dataset_id, category)
    points = get_sales_trends(
        db, dataset_id, start_date, end_date, category, granularity
    )
    return {"dataset_id": dataset_id, "granularity": granularity, "points": points}


@router.get("/categories", response_model=CategoryPerformanceResponse)
def get_categories(
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    _validate_dates(start_date, end_date)
    _validate_category(db, dataset_id, category)
    result = get_category_performance(db, dataset_id, start_date, end_date, category)
    return {"dataset_id": dataset_id, **result}


@router.get("/products", response_model=ProductPerformanceResponse)
def get_products(
    dataset_id: str,
    sort_by: Literal["revenue", "units_sold"] = "revenue",
    limit: int = Query(default=10, ge=1, le=50),
    offset: int = Query(default=0, ge=0, le=10000),
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    _validate_dates(start_date, end_date)
    _validate_category(db, dataset_id, category)
    result = get_product_performance(
        db, dataset_id, start_date, end_date, category, sort_by, limit, offset
    )
    return {
        "dataset_id": dataset_id,
        "total_count": result["total_count"],
        "limit": limit,
        "offset": offset,
        "sort_by": sort_by,
        "items": result["items"],
    }
