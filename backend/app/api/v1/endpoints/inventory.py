from typing import Literal
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.models import Dataset, InventoryItem
from app.schemas.inventory import (
    InventoryOverviewResponse, InventoryItemsResponse, InventoryPolicyUpdate,
    InventoryMovementCreate, InventoryMovementRead, InventoryMovementsResponse,
)
from app.services.inventory import (
    InventoryError, get_inventory_overview, list_inventory_items,
    update_inventory_policy, record_stock_movement, list_stock_movements,
)

router = APIRouter(prefix="/datasets/{dataset_id}/inventory", tags=["Inventory Intelligence"])


def _get_dataset(db: Session, dataset_id: str) -> Dataset:
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    return dataset


def _get_item(db: Session, dataset_id: str, product_key: str) -> InventoryItem:
    item = db.scalar(select(InventoryItem).where(
        InventoryItem.dataset_id == dataset_id,
        InventoryItem.product_key == product_key,
    ))
    if item is None:
        raise HTTPException(status_code=404, detail="Inventory item not found.")
    return item


@router.get("/overview", response_model=InventoryOverviewResponse)
def inventory_overview(dataset_id: str, db: Session = Depends(get_db)):
    dataset = _get_dataset(db, dataset_id)
    return get_inventory_overview(db, dataset)


@router.get("/items", response_model=InventoryItemsResponse)
def inventory_items(
    dataset_id: str,
    search: str | None = Query(default=None, max_length=100),
    category: str | None = Query(default=None, max_length=180),
    stock_status: Literal["Stock unavailable", "Out of stock", "Reorder now", "Low stock", "Healthy"] | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    return list_inventory_items(
        db, dataset_id, search=search, category=category, status=stock_status,
        page=page, page_size=page_size,
    )


@router.put("/items/{product_key}/policy")
def save_inventory_policy(
    dataset_id: str,
    product_key: str,
    payload: InventoryPolicyUpdate,
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    _get_item(db, dataset_id, product_key)
    try:
        policy = update_inventory_policy(
            db, dataset_id, product_key,
            lead_time_days=payload.lead_time_days,
            service_level=payload.service_level,
            review_period_days=payload.review_period_days,
        )
    except InventoryError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "product_key": policy.product_key,
        "lead_time_days": policy.lead_time_days,
        "service_level": policy.service_level,
        "review_period_days": policy.review_period_days,
        "message": "Inventory policy updated.",
    }


@router.post(
    "/items/{product_key}/movements",
    response_model=InventoryMovementRead,
    status_code=status.HTTP_201_CREATED,
)
def create_stock_movement(
    dataset_id: str,
    product_key: str,
    payload: InventoryMovementCreate,
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    try:
        return record_stock_movement(
            db, dataset_id, product_key,
            movement_type=payload.movement_type,
            quantity=payload.quantity,
            reason=payload.reason,
        )
    except InventoryError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get(
    "/items/{product_key}/movements",
    response_model=InventoryMovementsResponse,
)
def get_stock_movements(
    dataset_id: str,
    product_key: str,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
):
    _get_dataset(db, dataset_id)
    _get_item(db, dataset_id, product_key)
    return {
        "dataset_id": dataset_id,
        "product_key": product_key,
        "movements": list_stock_movements(db, dataset_id, product_key, limit),
    }
