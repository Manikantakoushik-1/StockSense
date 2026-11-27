from datetime import date
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import Dataset, SalesRecord
from app.schemas.marketing import (
    DiscountSimulationRequest,
    DiscountSimulationResponse,
    MarketingFiltersResponse,
    ProductAssociationsResponse,
    ProductGrowthResponse,
)
from app.services.marketing import (
    MarketingError,
    get_product_associations,
    get_product_growth,
    simulate_discount,
)

router = APIRouter(
    prefix="/datasets/{dataset_id}/marketing",
    tags=["Marketing & Product Growth"],
)


def _get_dataset(db: Session, dataset_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


def _validate_dates(start_date: date | None, end_date: date | None) -> None:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=422,
            detail="start_date must be on or before end_date.",
        )


def _validate_category(db: Session, dataset_id: str, category: str | None) -> None:
    if not category:
        return
    exists = db.scalar(
        select(SalesRecord.id).where(
            SalesRecord.dataset_id == dataset_id,
            SalesRecord.category == category,
        ).limit(1)
    )
    if exists is None:
        raise HTTPException(
            status_code=422,
            detail=f"Category '{category}' does not exist in this dataset.",
        )


@router.get("/filters", response_model=MarketingFiltersResponse)
def marketing_filters(dataset_id: str, db: Session = Depends(get_db)):
    dataset = _get_dataset(db, dataset_id)
    categories = list(db.scalars(
        select(SalesRecord.category)
        .where(SalesRecord.dataset_id == dataset_id)
        .distinct()
        .order_by(SalesRecord.category.asc())
    ).all())

    product_key = func.coalesce(
        func.nullif(func.trim(SalesRecord.product_id), ""),
        SalesRecord.product,
    )
    products_rows = db.execute(
        select(
            product_key.label("product_key"),
            func.min(SalesRecord.product).label("product"),
            func.min(SalesRecord.category).label("category"),
        )
        .where(SalesRecord.dataset_id == dataset_id)
        .group_by(product_key)
        .order_by(func.min(SalesRecord.product).asc())
    ).all()

    normalized_transaction_id = func.nullif(func.trim(SalesRecord.transaction_id), "")
    identified_baskets = int(db.scalar(
        select(func.count(func.distinct(normalized_transaction_id))).where(
            SalesRecord.dataset_id == dataset_id,
            normalized_transaction_id.is_not(None),
        )
    ) or 0)

    return {
        "dataset_id": dataset_id,
        "date_min": dataset.date_min,
        "date_max": dataset.date_max,
        "categories": categories,
        "products": [
            {
                "product_key": str(row.product_key),
                "product": str(row.product),
                "category": str(row.category),
            }
            for row in products_rows
        ],
        "transaction_id_column_available": "Transaction ID" in (dataset.columns or []),
        "identified_basket_count": identified_baskets,
    }


@router.get("/growth", response_model=ProductGrowthResponse)
def product_growth(
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = Query(default=None, max_length=180),
    metric: Literal["revenue", "units_sold"] = "revenue",
    threshold_pct: float = Query(default=10.0, ge=0, le=100),
    db: Session = Depends(get_db),
):
    dataset = _get_dataset(db, dataset_id)
    _validate_dates(start_date, end_date)
    _validate_category(db, dataset_id, category)
    try:
        return get_product_growth(
            db, dataset,
            start_date=start_date,
            end_date=end_date,
            category=category,
            metric=metric,
            threshold_pct=threshold_pct,
        )
    except MarketingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post(
    "/discount-simulation",
    response_model=DiscountSimulationResponse,
)
def discount_simulation(
    dataset_id: str,
    payload: DiscountSimulationRequest,
    db: Session = Depends(get_db),
):
    dataset = _get_dataset(db, dataset_id)
    _validate_dates(payload.start_date, payload.end_date)
    try:
        return simulate_discount(
            db, dataset,
            product_key=payload.product_key,
            discount_pct=payload.discount_pct,
            start_date=payload.start_date,
            end_date=payload.end_date,
        )
    except MarketingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/associations", response_model=ProductAssociationsResponse)
def product_associations(
    dataset_id: str,
    min_support_pct: float = Query(default=1.0, ge=0, le=100),
    min_confidence_pct: float = Query(default=5.0, ge=0, le=100),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    dataset = _get_dataset(db, dataset_id)
    try:
        return get_product_associations(
            db, dataset,
            min_support_pct=min_support_pct,
            min_confidence_pct=min_confidence_pct,
            limit=limit,
        )
    except MarketingError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
