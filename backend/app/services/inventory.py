"""PostgreSQL-backed inventory calculations, policy management and stock movements."""
from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timezone
from math import ceil, sqrt
from statistics import NormalDist
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Dataset, InventoryItem, InventoryPolicy, InventoryMovement, SalesRecord,
)

DEFAULT_LEAD_TIME_DAYS = 7
DEFAULT_SERVICE_LEVEL = 0.95
DEFAULT_REVIEW_PERIOD_DAYS = 7
SPARSE_COVERAGE_THRESHOLD = 30.0


class InventoryError(ValueError):
    """Raised when an inventory operation cannot be completed safely."""


def service_level_z(service_level: float) -> float:
    if not 0.90 <= service_level <= 0.99:
        raise InventoryError("Service level must be between 0.90 and 0.99.")
    return float(NormalDist().inv_cdf(service_level))


def calculate_replenishment(
    *,
    average_daily_demand: float,
    daily_demand_std: float,
    lead_time_days: int,
    service_level: float,
    review_period_days: int,
    on_hand_quantity: float | None,
    reserved_quantity: float = 0.0,
    on_order_quantity: float = 0.0,
) -> dict[str, Any]:
    """Calculate a periodic-review reorder policy using a normal-demand approximation."""
    if average_daily_demand < 0 or daily_demand_std < 0:
        raise InventoryError("Demand statistics cannot be negative.")
    if lead_time_days < 1 or review_period_days < 1:
        raise InventoryError("Lead time and review period must be positive.")
    if reserved_quantity < 0 or on_order_quantity < 0:
        raise InventoryError("Reserved and on-order quantities cannot be negative.")

    z_score = service_level_z(service_level)
    safety_stock = z_score * daily_demand_std * sqrt(lead_time_days)
    reorder_point = average_daily_demand * lead_time_days + safety_stock
    target_stock = average_daily_demand * (lead_time_days + review_period_days) + safety_stock

    if on_hand_quantity is None:
        available_quantity = None
        inventory_position = None
        recommended_qty = None
        status = "Stock unavailable"
        days_of_cover = None
    else:
        if on_hand_quantity < 0:
            raise InventoryError("On-hand stock cannot be negative.")
        if reserved_quantity > on_hand_quantity:
            raise InventoryError("Reserved stock cannot exceed on-hand stock.")
        available_quantity = max(on_hand_quantity - reserved_quantity, 0.0)
        inventory_position = on_hand_quantity - reserved_quantity + on_order_quantity
        recommended_qty = int(ceil(max(target_stock - inventory_position, 0.0)))
        days_of_cover = (
            available_quantity / average_daily_demand
            if average_daily_demand > 0 else None
        )
        if available_quantity <= 0:
            status = "Out of stock"
        elif inventory_position <= reorder_point:
            status = "Reorder now"
        elif inventory_position <= target_stock:
            status = "Low stock"
        else:
            status = "Healthy"

    return {
        "z_score": z_score,
        "safety_stock": safety_stock,
        "reorder_point": reorder_point,
        "target_stock": target_stock,
        "available_quantity": available_quantity,
        "inventory_position": inventory_position,
        "recommended_order_quantity": recommended_qty,
        "days_of_cover": days_of_cover,
        "status": status,
    }


def initialize_inventory_from_sales_rows(
    db: Session,
    dataset_id: str,
    records: list[dict],
) -> None:
    """Create one current-stock row and default policy per product after CSV ingestion."""
    products: dict[str, dict] = {}
    for row in records:
        key = str(row.get("product_id") or row["product"]).strip()
        entry = products.get(key)
        if entry is None:
            entry = {
                "product_key": key,
                "product": row["product"],
                "category": row.get("category") or "Uncategorized",
                "on_hand_quantity": None,
                "unit_cost": None,
                "latest_date": None,
                "latest_source_row": -1,
                "stock_date": None,
                "stock_source_row": -1,
                "cost_date": None,
                "cost_source_row": -1,
            }
            products[key] = entry

        date_value = row["transaction_date"]
        source_row = int(row.get("source_row_number") or 0)
        if (date_value, source_row) >= (entry["latest_date"] or date.min, entry["latest_source_row"]):
            entry["product"] = row["product"]
            entry["category"] = row.get("category") or "Uncategorized"
            entry["latest_date"] = date_value
            entry["latest_source_row"] = source_row

        stock = row.get("current_stock")
        if stock is not None and (date_value, source_row) >= (
            entry["stock_date"] or date.min, entry["stock_source_row"]
        ):
            entry["on_hand_quantity"] = float(stock)
            entry["stock_date"] = date_value
            entry["stock_source_row"] = source_row

        cost = row.get("unit_cost")
        if cost is not None and (date_value, source_row) >= (
            entry["cost_date"] or date.min, entry["cost_source_row"]
        ):
            entry["unit_cost"] = float(cost)
            entry["cost_date"] = date_value
            entry["cost_source_row"] = source_row

    for key, entry in products.items():
        item = InventoryItem(
            dataset_id=dataset_id,
            product_key=key,
            product=entry["product"],
            category=entry["category"],
            on_hand_quantity=entry["on_hand_quantity"],
            reserved_quantity=0.0,
            on_order_quantity=0.0,
            unit_cost=entry["unit_cost"],
            source="imported",
        )
        db.add(item)
        db.add(InventoryPolicy(
            dataset_id=dataset_id,
            product_key=key,
            lead_time_days=DEFAULT_LEAD_TIME_DAYS,
            service_level=DEFAULT_SERVICE_LEVEL,
            review_period_days=DEFAULT_REVIEW_PERIOD_DAYS,
        ))
        if entry["on_hand_quantity"] is not None:
            stock = float(entry["on_hand_quantity"])
            db.add(InventoryMovement(
                dataset_id=dataset_id,
                product_key=key,
                movement_type="import",
                quantity_delta=stock,
                quantity_before=0.0,
                quantity_after=stock,
                reason="Initial stock imported from source CSV.",
            ))


def _demand_statistics(db: Session, dataset_id: str) -> tuple[date | None, date | None, int, dict[str, dict]]:
    product_key_expr = func.coalesce(func.nullif(SalesRecord.product_id, ""), SalesRecord.product)
    bounds = db.execute(
        select(func.min(SalesRecord.transaction_date), func.max(SalesRecord.transaction_date))
        .where(SalesRecord.dataset_id == dataset_id)
    ).one()
    first_date, last_date = bounds[0], bounds[1]
    if first_date is None or last_date is None:
        return None, None, 0, {}
    calendar_days = (last_date - first_date).days + 1

    statement = (
        select(
            product_key_expr.label("product_key"),
            SalesRecord.transaction_date.label("sales_date"),
            func.sum(SalesRecord.quantity).label("daily_quantity"),
        )
        .where(SalesRecord.dataset_id == dataset_id)
        .group_by(product_key_expr, SalesRecord.transaction_date)
    )
    observed: dict[str, dict[date, float]] = defaultdict(dict)
    for row in db.execute(statement):
        observed[str(row.product_key)][row.sales_date] = float(row.daily_quantity or 0.0)

    result: dict[str, dict] = {}
    for key, day_values in observed.items():
        # Use the product's first observed sale as its demand-history start.
        # This avoids diluting demand for products introduced after the dataset began.
        product_start = min(day_values)
        product_calendar_days = (last_date - product_start).days + 1
        total_units = sum(day_values.values())
        sum_squares = sum(value * value for value in day_values.values())
        mean = total_units / product_calendar_days
        if product_calendar_days > 1:
            variance = max(
                (sum_squares - (total_units * total_units / product_calendar_days))
                / (product_calendar_days - 1),
                0.0,
            )
            std = sqrt(variance)
        else:
            std = 0.0
        sales_days = len(day_values)
        result[key] = {
            "total_units": total_units,
            "average_daily_demand": mean,
            "daily_demand_std": std,
            "sales_days": sales_days,
            "calendar_days": product_calendar_days,
            "sales_day_coverage_pct": sales_days / product_calendar_days * 100 if product_calendar_days else 0.0,
        }
    return first_date, last_date, calendar_days, result


def _build_item_view(item: InventoryItem, policy: InventoryPolicy | None, demand: dict | None) -> dict:
    demand = demand or {
        "average_daily_demand": 0.0,
        "daily_demand_std": 0.0,
        "sales_days": 0,
        "calendar_days": 0,
        "sales_day_coverage_pct": 0.0,
    }
    lead_time = policy.lead_time_days if policy else DEFAULT_LEAD_TIME_DAYS
    service_level = policy.service_level if policy else DEFAULT_SERVICE_LEVEL
    review_period = policy.review_period_days if policy else DEFAULT_REVIEW_PERIOD_DAYS
    calculation = calculate_replenishment(
        average_daily_demand=float(demand["average_daily_demand"]),
        daily_demand_std=float(demand["daily_demand_std"]),
        lead_time_days=lead_time,
        service_level=service_level,
        review_period_days=review_period,
        on_hand_quantity=item.on_hand_quantity,
        reserved_quantity=float(item.reserved_quantity or 0.0),
        on_order_quantity=float(item.on_order_quantity or 0.0),
    )
    order_qty = calculation["recommended_order_quantity"]
    stock_value = (
        float(item.on_hand_quantity) * float(item.unit_cost)
        if item.on_hand_quantity is not None and item.unit_cost is not None
        else None
    )
    replenishment_cost = (
        float(order_qty) * float(item.unit_cost)
        if order_qty is not None and item.unit_cost is not None
        else None
    )
    return {
        "product_key": item.product_key,
        "product": item.product,
        "category": item.category,
        "on_hand_quantity": item.on_hand_quantity,
        "reserved_quantity": float(item.reserved_quantity or 0.0),
        "on_order_quantity": float(item.on_order_quantity or 0.0),
        "available_quantity": calculation["available_quantity"],
        "inventory_position": calculation["inventory_position"],
        "unit_cost": item.unit_cost,
        "stock_value": stock_value,
        "average_daily_demand": round(float(demand["average_daily_demand"]), 3),
        "daily_demand_std": round(float(demand["daily_demand_std"]), 3),
        "sales_days": int(demand["sales_days"]),
        "calendar_days": int(demand["calendar_days"]),
        "sales_day_coverage_pct": round(float(demand["sales_day_coverage_pct"]), 2),
        "safety_stock": round(calculation["safety_stock"], 2),
        "reorder_point": round(calculation["reorder_point"], 2),
        "target_stock": round(calculation["target_stock"], 2),
        "recommended_order_quantity": order_qty,
        "estimated_replenishment_cost": round(replenishment_cost, 2) if replenishment_cost is not None else None,
        "days_of_cover": round(calculation["days_of_cover"], 2) if calculation["days_of_cover"] is not None else None,
        "status": calculation["status"],
        "policy": {
            "lead_time_days": lead_time,
            "service_level": service_level,
            "review_period_days": review_period,
            "z_score": round(calculation["z_score"], 4),
        },
        "updated_at": item.updated_at,
    }


def _all_item_views(db: Session, dataset_id: str) -> tuple[date | None, date | None, int, list[dict]]:
    first_date, last_date, calendar_days, demand_map = _demand_statistics(db, dataset_id)
    items = list(db.scalars(
        select(InventoryItem).where(InventoryItem.dataset_id == dataset_id)
        .order_by(InventoryItem.product.asc())
    ).all())
    policies = {
        policy.product_key: policy
        for policy in db.scalars(
            select(InventoryPolicy).where(InventoryPolicy.dataset_id == dataset_id)
        ).all()
    }
    views = [
        _build_item_view(item, policies.get(item.product_key), demand_map.get(item.product_key))
        for item in items
    ]
    return first_date, last_date, calendar_days, views


def get_inventory_overview(db: Session, dataset: Dataset) -> dict:
    first_date, last_date, calendar_days, items = _all_item_views(db, dataset.id)
    cost_known = [item for item in items if item["stock_value"] is not None]
    stock_value = sum(item["stock_value"] for item in cost_known)
    cost_coverage_pct = len(cost_known) / len(items) * 100 if items else 0.0
    demand_coverage = (
        sum(item["sales_day_coverage_pct"] for item in items) / len(items)
        if items else 0.0
    )
    summary = {
        "sku_count": len(items),
        "on_hand_units": round(sum(item["on_hand_quantity"] or 0.0 for item in items), 2),
        "available_units": round(sum(item["available_quantity"] or 0.0 for item in items), 2),
        "stock_value": round(stock_value, 2),
        "stock_value_cost_coverage_pct": round(cost_coverage_pct, 2),
        "out_of_stock_count": sum(item["status"] == "Out of stock" for item in items),
        "reorder_now_count": sum(item["status"] == "Reorder now" for item in items),
        "low_stock_count": sum(item["status"] == "Low stock" for item in items),
        "healthy_count": sum(item["status"] == "Healthy" for item in items),
        "stock_unavailable_count": sum(item["status"] == "Stock unavailable" for item in items),
        "recommended_order_units": sum(item["recommended_order_quantity"] or 0 for item in items),
        "estimated_replenishment_cost": round(sum(
            item["estimated_replenishment_cost"] or 0.0 for item in items
        ), 2),
        "demand_day_coverage_pct": round(demand_coverage, 2),
    }

    category_map: dict[str, dict] = {}
    for item in items:
        category = item["category"]
        entry = category_map.setdefault(category, {
            "category": category, "sku_count": 0, "stock_value": 0.0,
            "cost_known_skus": 0, "risk_skus": 0,
        })
        entry["sku_count"] += 1
        if item["stock_value"] is not None:
            entry["stock_value"] += item["stock_value"]
            entry["cost_known_skus"] += 1
        if item["status"] in {"Out of stock", "Reorder now", "Low stock"}:
            entry["risk_skus"] += 1
    category_breakdown = [
        {**value, "stock_value": round(value["stock_value"], 2)}
        for value in sorted(category_map.values(), key=lambda x: x["stock_value"], reverse=True)
    ]

    warnings = []
    if demand_coverage < SPARSE_COVERAGE_THRESHOLD and items:
        warnings.append(
            f"Sparse transaction coverage: sales were recorded on an average of "
            f"{demand_coverage:.1f}% of calendar days. Missing dates are treated as zero demand; "
            "verify that the source file includes every trading day before relying on reorder estimates."
        )
    if cost_coverage_pct < 100 and items:
        warnings.append(
            f"Stock valuation is incomplete: unit cost is available for {cost_coverage_pct:.1f}% "
            "of inventory items. Items without cost are excluded from stock value."
        )
    if summary["stock_unavailable_count"]:
        warnings.append(
            f"Current stock is unavailable for {summary['stock_unavailable_count']} product(s). "
            "Update their stock count before using replenishment quantities."
        )

    return {
        "dataset_id": dataset.id,
        "demand_window_start": first_date.isoformat() if first_date else None,
        "demand_window_end": last_date.isoformat() if last_date else None,
        "calendar_days": calendar_days,
        "summary": summary,
        "category_breakdown": category_breakdown,
        "warnings": warnings,
        "computed_at": datetime.now(timezone.utc),
    }


def list_inventory_items(
    db: Session,
    dataset_id: str,
    *,
    search: str | None = None,
    category: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> dict:
    _, _, _, views = _all_item_views(db, dataset_id)
    categories = sorted({item["category"] for item in views})
    filtered = views
    if search:
        needle = search.strip().casefold()
        filtered = [item for item in filtered if needle in item["product"].casefold() or needle in item["product_key"].casefold()]
    if category:
        filtered = [item for item in filtered if item["category"] == category]
    if status:
        filtered = [item for item in filtered if item["status"] == status]
    filtered.sort(
        key=lambda item: (
            item["recommended_order_quantity"] is None,
            -(item["recommended_order_quantity"] or 0),
            item["product"].casefold(),
        )
    )
    total = len(filtered)
    start = (page - 1) * page_size
    return {
        "dataset_id": dataset_id,
        "total": total,
        "page": page,
        "page_size": page_size,
        "categories": categories,
        "items": filtered[start:start + page_size],
    }


def update_inventory_policy(
    db: Session,
    dataset_id: str,
    product_key: str,
    *,
    lead_time_days: int,
    service_level: float,
    review_period_days: int,
) -> InventoryPolicy:
    service_level_z(service_level)
    policy = db.scalar(select(InventoryPolicy).where(
        InventoryPolicy.dataset_id == dataset_id,
        InventoryPolicy.product_key == product_key,
    ))
    if policy is None:
        policy = InventoryPolicy(dataset_id=dataset_id, product_key=product_key)
        db.add(policy)
    policy.lead_time_days = lead_time_days
    policy.service_level = service_level
    policy.review_period_days = review_period_days
    db.commit()
    db.refresh(policy)
    return policy


def record_stock_movement(
    db: Session,
    dataset_id: str,
    product_key: str,
    *,
    movement_type: str,
    quantity: float,
    reason: str,
) -> InventoryMovement:
    item = db.scalar(
        select(InventoryItem)
        .where(
            InventoryItem.dataset_id == dataset_id,
            InventoryItem.product_key == product_key,
        )
        .with_for_update()
    )
    if item is None:
        raise InventoryError("Inventory item not found.")

    before = float(item.on_hand_quantity or 0.0)
    if movement_type == "receipt":
        after = before + quantity
    elif movement_type == "issue":
        if item.on_hand_quantity is None:
            raise InventoryError("Cannot issue stock while the on-hand quantity is unknown. Record a stock count first.")
        after = before - quantity
        if after < float(item.reserved_quantity or 0.0):
            raise InventoryError("Issue quantity exceeds unreserved on-hand stock.")
    elif movement_type == "count_adjustment":
        after = quantity
    else:
        raise InventoryError("Unsupported stock movement type.")

    movement = InventoryMovement(
        dataset_id=dataset_id,
        product_key=product_key,
        movement_type=movement_type,
        quantity_delta=after - before,
        quantity_before=before,
        quantity_after=after,
        reason=reason.strip(),
    )
    item.on_hand_quantity = after
    item.source = "manual"
    db.add(movement)
    db.commit()
    db.refresh(movement)
    return movement


def list_stock_movements(
    db: Session, dataset_id: str, product_key: str, limit: int = 20
) -> list[InventoryMovement]:
    return list(db.scalars(
        select(InventoryMovement)
        .where(
            InventoryMovement.dataset_id == dataset_id,
            InventoryMovement.product_key == product_key,
        )
        .order_by(InventoryMovement.created_at.desc(), InventoryMovement.id.desc())
        .limit(limit)
    ).all())
