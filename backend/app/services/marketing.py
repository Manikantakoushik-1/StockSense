"""PostgreSQL-backed product growth, discount scenarios and basket associations.

All functions are scoped to one imported dataset. The service deliberately
reports missing baselines, incomplete costs and absent basket identifiers
instead of inventing marketing metrics.
"""
from __future__ import annotations

from datetime import date, timedelta
from typing import Any, Literal

from sqlalchemy import and_, func, select
from sqlalchemy.orm import Session

from app.models import Dataset, SalesRecord


GrowthMetric = Literal["revenue", "units_sold"]


class MarketingError(ValueError):
    """Raised when a marketing analysis request is invalid or unsupported."""


def _product_key_expression():
    return func.coalesce(
        func.nullif(func.trim(SalesRecord.product_id), ""),
        SalesRecord.product,
    )


def _resolve_window(
    dataset: Dataset,
    start_date: date | None,
    end_date: date | None,
) -> tuple[date, date, date, date]:
    if not dataset.date_min or not dataset.date_max:
        raise MarketingError("This dataset has no usable transaction date range.")
    current_from = start_date or dataset.date_min
    current_to = end_date or dataset.date_max
    if current_from > current_to:
        raise MarketingError("start_date must be on or before end_date.")
    duration = (current_to - current_from).days + 1
    comparison_to = current_from - timedelta(days=1)
    comparison_from = comparison_to - timedelta(days=duration - 1)
    return current_from, current_to, comparison_from, comparison_to


def _validate_category(
    db: Session,
    dataset_id: str,
    category: str | None,
) -> None:
    if not category:
        return
    exists = db.scalar(
        select(SalesRecord.id)
        .where(
            SalesRecord.dataset_id == dataset_id,
            SalesRecord.category == category,
        )
        .limit(1)
    )
    if exists is None:
        raise MarketingError(f"Category '{category}' does not exist in this dataset.")


def _product_aggregates(
    db: Session,
    dataset_id: str,
    start_date: date,
    end_date: date,
    category: str | None,
) -> dict[str, dict[str, Any]]:
    product_key = _product_key_expression()
    statement = (
        select(
            product_key.label("product_key"),
            SalesRecord.product.label("product"),
            SalesRecord.category.label("category"),
            func.coalesce(func.sum(SalesRecord.revenue), 0.0).label("revenue"),
            func.coalesce(func.sum(SalesRecord.quantity), 0.0).label("units"),
        )
        .where(
            SalesRecord.dataset_id == dataset_id,
            SalesRecord.transaction_date >= start_date,
            SalesRecord.transaction_date <= end_date,
        )
        .group_by(product_key, SalesRecord.product, SalesRecord.category)
    )
    if category:
        statement = statement.where(SalesRecord.category == category)

    result: dict[str, dict[str, Any]] = {}
    for row in db.execute(statement):
        key = str(row.product_key)
        current = result.setdefault(
            key,
            {
                "product_key": key,
                "product": str(row.product),
                "category": str(row.category),
                "revenue": 0.0,
                "units": 0.0,
            },
        )
        # Multiple names/categories for one SKU are possible in messy source files.
        # Sum all rows while retaining the most frequently appearing display label
        # is deferred to a future product-master module; latest returned label is used.
        current["product"] = str(row.product)
        current["category"] = str(row.category)
        current["revenue"] += float(row.revenue or 0.0)
        current["units"] += float(row.units or 0.0)
    return result


def _change_pct(current: float, previous: float) -> float | None:
    if previous <= 0:
        return None
    return round((current - previous) / previous * 100.0, 2)


def get_product_growth(
    db: Session,
    dataset: Dataset,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    metric: GrowthMetric = "revenue",
    threshold_pct: float = 10.0,
) -> dict[str, Any]:
    if metric not in ("revenue", "units_sold"):
        raise MarketingError("metric must be 'revenue' or 'units_sold'.")
    if not 0 <= threshold_pct <= 100:
        raise MarketingError("threshold_pct must be between 0 and 100.")

    current_from, current_to, comparison_from, comparison_to = _resolve_window(
        dataset, start_date, end_date
    )
    _validate_category(db, dataset.id, category)

    current = _product_aggregates(
        db, dataset.id, current_from, current_to, category
    )
    previous = _product_aggregates(
        db, dataset.id, comparison_from, comparison_to, category
    )

    items = []
    for key in sorted(set(current) | set(previous)):
        cur = current.get(key)
        prev = previous.get(key)
        product_info = cur or prev
        current_revenue = float(cur["revenue"]) if cur else 0.0
        previous_revenue = float(prev["revenue"]) if prev else 0.0
        current_units = float(cur["units"]) if cur else 0.0
        previous_units = float(prev["units"]) if prev else 0.0
        current_value = current_revenue if metric == "revenue" else current_units
        previous_value = previous_revenue if metric == "revenue" else previous_units
        change = _change_pct(current_value, previous_value)

        if previous_value <= 0:
            classification = "New / non-comparable"
        elif change is not None and change > threshold_pct:
            classification = "Growing"
        elif change is not None and change < -threshold_pct:
            classification = "Declining"
        else:
            classification = "Stable"

        items.append({
            "product_key": key,
            "product": product_info["product"],
            "category": product_info["category"],
            "current_revenue": round(current_revenue, 2),
            "previous_revenue": round(previous_revenue, 2),
            "current_units": round(current_units, 2),
            "previous_units": round(previous_units, 2),
            "current_value": round(current_value, 2),
            "previous_value": round(previous_value, 2),
            "change_pct": change,
            "classification": classification,
        })

    current_total = sum(item["current_value"] for item in items)
    previous_total = sum(item["previous_value"] for item in items)

    return {
        "dataset_id": dataset.id,
        "metric": metric,
        "threshold_pct": float(threshold_pct),
        "current_date_from": current_from,
        "current_date_to": current_to,
        "comparison_date_from": comparison_from,
        "comparison_date_to": comparison_to,
        "current_total": round(current_total, 2),
        "previous_total": round(previous_total, 2),
        "overall_change_pct": _change_pct(current_total, previous_total),
        "growing_count": sum(i["classification"] == "Growing" for i in items),
        "stable_count": sum(i["classification"] == "Stable" for i in items),
        "declining_count": sum(i["classification"] == "Declining" for i in items),
        "new_count": sum(i["classification"] == "New / non-comparable" for i in items),
        "items": sorted(
            items,
            key=lambda item: (
                item["change_pct"] is None,
                -(item["change_pct"] or 0.0),
                item["product"].lower(),
            ),
        ),
    }


def simulate_discount(
    db: Session,
    dataset: Dataset,
    *,
    product_key: str,
    discount_pct: float,
    start_date: date | None = None,
    end_date: date | None = None,
) -> dict[str, Any]:
    if not product_key.strip():
        raise MarketingError("A product must be selected.")
    if not 0 <= discount_pct <= 90:
        raise MarketingError("discount_pct must be between 0 and 90.")

    date_from, date_to, _, _ = _resolve_window(dataset, start_date, end_date)
    key_expr = _product_key_expression()
    statement = select(
        func.min(SalesRecord.product).label("product"),
        func.coalesce(func.sum(SalesRecord.quantity), 0.0).label("units"),
        func.coalesce(func.sum(SalesRecord.revenue), 0.0).label("revenue"),
        func.count(SalesRecord.id).label("row_count"),
        func.count(SalesRecord.unit_cost).label("cost_rows"),
        func.sum(SalesRecord.quantity * SalesRecord.unit_cost).label("total_cost"),
    ).where(
        SalesRecord.dataset_id == dataset.id,
        key_expr == product_key,
        SalesRecord.transaction_date >= date_from,
        SalesRecord.transaction_date <= date_to,
    )
    row = db.execute(statement).one()._mapping

    units = float(row["units"] or 0.0)
    revenue = float(row["revenue"] or 0.0)
    row_count = int(row["row_count"] or 0)
    cost_rows = int(row["cost_rows"] or 0)
    if row_count == 0 or units <= 0:
        raise MarketingError("No sales records for this product exist in the selected period.")

    average_price = revenue / units
    discounted_price = average_price * (1.0 - discount_pct / 100.0)
    simulated_revenue = discounted_price * units
    costs_complete = (
        "Unit Cost" in (dataset.columns or []) and cost_rows == row_count
    )
    average_cost = (
        float(row["total_cost"] or 0.0) / units if costs_complete else None
    )

    baseline_gross_profit = None
    projected_gross_profit = None
    baseline_margin_pct = None
    projected_margin_pct = None
    break_even_units = None
    required_uplift_pct = None
    break_even_possible = False
    warnings: list[str] = [
        "The scenario assumes unit volume remains unchanged; customer price response is not modeled."
    ]

    if costs_complete and average_cost is not None:
        baseline_gross_profit = revenue - float(row["total_cost"] or 0.0)
        projected_gross_profit = simulated_revenue - float(row["total_cost"] or 0.0)
        baseline_margin_pct = (
            baseline_gross_profit / revenue * 100.0 if revenue > 0 else None
        )
        projected_margin_pct = (
            projected_gross_profit / simulated_revenue * 100.0
            if simulated_revenue > 0 else None
        )
        discounted_unit_margin = discounted_price - average_cost
        if discounted_unit_margin > 0 and baseline_gross_profit > 0:
            break_even_units = baseline_gross_profit / discounted_unit_margin
            required_uplift_pct = max(0.0, (break_even_units / units - 1.0) * 100.0)
            break_even_possible = True
        else:
            warnings.append(
                "The discounted unit price is at or below unit cost, or baseline gross profit is non-positive; "
                "extra volume cannot be treated as a viable break-even plan."
            )
    else:
        warnings.append(
            "Gross-profit and break-even calculations are unavailable because Unit Cost is missing "
            "for one or more selected product rows."
        )

    return {
        "dataset_id": dataset.id,
        "product_key": product_key,
        "product": str(row["product"]),
        "date_from": date_from,
        "date_to": date_to,
        "discount_pct": round(float(discount_pct), 2),
        "baseline_units": round(units, 2),
        "average_selling_price": round(average_price, 2),
        "discounted_unit_price": round(discounted_price, 2),
        "baseline_revenue": round(revenue, 2),
        "discounted_revenue_same_volume": round(simulated_revenue, 2),
        "unit_cost_available": costs_complete,
        "average_unit_cost": round(average_cost, 2) if average_cost is not None else None,
        "baseline_gross_profit": round(baseline_gross_profit, 2) if baseline_gross_profit is not None else None,
        "projected_gross_profit_same_volume": round(projected_gross_profit, 2) if projected_gross_profit is not None else None,
        "baseline_gross_margin_pct": round(baseline_margin_pct, 2) if baseline_margin_pct is not None else None,
        "projected_gross_margin_pct": round(projected_margin_pct, 2) if projected_margin_pct is not None else None,
        "break_even_volume_units": round(break_even_units, 2) if break_even_units is not None else None,
        "required_volume_uplift_pct": round(required_uplift_pct, 2) if required_uplift_pct is not None else None,
        "break_even_possible": break_even_possible,
        "warnings": warnings,
    }


def get_product_associations(
    db: Session,
    dataset: Dataset,
    *,
    min_support_pct: float = 1.0,
    min_confidence_pct: float = 5.0,
    limit: int = 20,
) -> dict[str, Any]:
    if not 0 <= min_support_pct <= 100:
        raise MarketingError("min_support_pct must be between 0 and 100.")
    if not 0 <= min_confidence_pct <= 100:
        raise MarketingError("min_confidence_pct must be between 0 and 100.")
    if not 1 <= limit <= 100:
        raise MarketingError("limit must be between 1 and 100.")

    if "Transaction ID" not in (dataset.columns or []):
        return {
            "dataset_id": dataset.id,
            "available": False,
            "identified_basket_count": 0,
            "product_count_in_baskets": 0,
            "min_support_pct": min_support_pct,
            "min_confidence_pct": min_confidence_pct,
            "pairs": [],
            "note": "Product association analysis requires a Transaction ID column.",
        }

    transaction_id = func.nullif(func.trim(SalesRecord.transaction_id), "")
    product_key = _product_key_expression()
    basket_count = int(
        db.scalar(
            select(func.count(func.distinct(transaction_id))).where(
                SalesRecord.dataset_id == dataset.id,
                transaction_id.is_not(None),
            )
        ) or 0
    )
    if basket_count == 0:
        return {
            "dataset_id": dataset.id,
            "available": False,
            "identified_basket_count": 0,
            "product_count_in_baskets": 0,
            "min_support_pct": min_support_pct,
            "min_confidence_pct": min_confidence_pct,
            "pairs": [],
            "note": "No non-empty transaction identifiers were found.",
        }

    basket_items = (
        select(
            transaction_id.label("transaction_id"),
            product_key.label("product_key"),
            func.min(SalesRecord.product).label("product"),
        )
        .where(
            SalesRecord.dataset_id == dataset.id,
            transaction_id.is_not(None),
        )
        .group_by(transaction_id, product_key)
        .subquery("basket_items")
    )
    left = basket_items.alias("left_item")
    right = basket_items.alias("right_item")

    item_count_rows = db.execute(
        select(
            basket_items.c.product_key,
            func.count(func.distinct(basket_items.c.transaction_id)).label("basket_count"),
        ).group_by(basket_items.c.product_key)
    ).all()
    item_basket_counts = {
        str(row.product_key): int(row.basket_count) for row in item_count_rows
    }

    pair_statement = (
        select(
            left.c.product_key.label("product_a_key"),
            func.min(left.c.product).label("product_a"),
            right.c.product_key.label("product_b_key"),
            func.min(right.c.product).label("product_b"),
            func.count(func.distinct(left.c.transaction_id)).label("pair_count"),
        )
        .select_from(
            left.join(
                right,
                and_(
                    left.c.transaction_id == right.c.transaction_id,
                    left.c.product_key < right.c.product_key,
                ),
            )
        )
        .group_by(left.c.product_key, right.c.product_key)
    )

    pairs = []
    for row in db.execute(pair_statement):
        count = int(row.pair_count or 0)
        if count <= 0:
            continue
        key_a = str(row.product_a_key)
        key_b = str(row.product_b_key)
        baskets_a = item_basket_counts.get(key_a, 0)
        baskets_b = item_basket_counts.get(key_b, 0)
        support = count / basket_count
        confidence_a_to_b = count / baskets_a if baskets_a else 0.0
        confidence_b_to_a = count / baskets_b if baskets_b else 0.0
        support_b = baskets_b / basket_count
        lift = confidence_a_to_b / support_b if support_b > 0 else 0.0

        support_pct = support * 100.0
        confidence_a_pct = confidence_a_to_b * 100.0
        confidence_b_pct = confidence_b_to_a * 100.0
        if support_pct + 1e-12 < min_support_pct:
            continue
        if max(confidence_a_pct, confidence_b_pct) + 1e-12 < min_confidence_pct:
            continue
        strength = "Strong" if lift >= 1.5 else "Moderate" if lift >= 1.1 else "Weak"
        pairs.append({
            "product_a_key": key_a,
            "product_a": str(row.product_a),
            "product_b_key": key_b,
            "product_b": str(row.product_b),
            "pair_count": count,
            "support_pct": round(support_pct, 2),
            "confidence_a_to_b_pct": round(confidence_a_pct, 2),
            "confidence_b_to_a_pct": round(confidence_b_pct, 2),
            "lift": round(lift, 3),
            "strength": strength,
        })

    pairs.sort(
        key=lambda item: (
            -item["lift"],
            -item["support_pct"],
            -item["pair_count"],
            item["product_a"].lower(),
        )
    )
    note = None
    if not pairs:
        note = (
            "Transaction IDs are available, but no product pairs meet the selected support "
            "and confidence thresholds. Product pairs require at least two distinct products "
            "within the same transaction."
        )

    return {
        "dataset_id": dataset.id,
        "available": True,
        "identified_basket_count": basket_count,
        "product_count_in_baskets": len(item_basket_counts),
        "min_support_pct": min_support_pct,
        "min_confidence_pct": min_confidence_pct,
        "pairs": pairs[:limit],
        "note": note,
    }
