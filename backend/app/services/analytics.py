"""PostgreSQL-backed retail analytics queries.

All calculations are scoped to one imported dataset. Date/category filtering is
centralized here so that every endpoint follows identical filter semantics.
"""
from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Literal

from sqlalchemy import distinct, func, select
from sqlalchemy.orm import Session

from app.models import Dataset, SalesRecord


Granularity = Literal["daily", "weekly", "monthly"]
SortMetric = Literal["revenue", "units_sold"]


class AnalyticsError(ValueError):
    """Raised when an analytics request contains an invalid range or filter."""


def percent_change(current: float | int | None, previous: float | int | None) -> float | None:
    """Return percentage change; None when the prior period has no baseline."""
    if current is None or previous is None or previous <= 0:
        return None
    return round((float(current) - float(previous)) / abs(float(previous)) * 100, 2)


def _filters(
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
):
    conditions = [SalesRecord.dataset_id == dataset_id]
    if start_date is not None:
        conditions.append(SalesRecord.transaction_date >= start_date)
    if end_date is not None:
        conditions.append(SalesRecord.transaction_date <= end_date)
    if category:
        conditions.append(SalesRecord.category == category)
    return conditions


def _summary(
    db: Session,
    dataset_id: str,
    start_date: date,
    end_date: date,
    category: str | None,
    has_cost_column: bool,
    has_transaction_id_column: bool,
) -> dict[str, Any]:
    conditions = _filters(dataset_id, start_date, end_date, category)
    statement = select(
        func.count(SalesRecord.id).label("record_count"),
        func.count(distinct(SalesRecord.transaction_id)).label("transaction_count"),
        func.count(SalesRecord.transaction_id).label("identified_transaction_rows"),
        func.count(distinct(SalesRecord.product)).label("product_count"),
        func.count(distinct(SalesRecord.category)).label("category_count"),
        func.coalesce(func.sum(SalesRecord.revenue), 0.0).label("revenue"),
        func.coalesce(func.sum(SalesRecord.quantity), 0.0).label("units_sold"),
        func.count(SalesRecord.unit_cost).label("cost_rows"),
        func.sum(
            SalesRecord.quantity * (SalesRecord.unit_price - SalesRecord.unit_cost)
        ).label("gross_profit"),
    ).where(*conditions)

    row = db.execute(statement).one()._mapping
    record_count = int(row["record_count"] or 0)
    transaction_count = int(row["transaction_count"] or 0)
    transaction_rows = int(row["identified_transaction_rows"] or 0)
    cost_rows = int(row["cost_rows"] or 0)
    revenue = float(row["revenue"] or 0.0)
    units = float(row["units_sold"] or 0.0)

    transactions_complete = has_transaction_id_column and transaction_rows == record_count
    gross_profit_complete = has_cost_column and cost_rows == record_count
    gross_profit = (
        float(row["gross_profit"] or 0.0) if gross_profit_complete else None
    )
    average_order_value = (
        revenue / transaction_count
        if transactions_complete and transaction_count > 0
        else None
    )
    gross_margin = (
        gross_profit / revenue * 100
        if gross_profit is not None and revenue > 0
        else None
    )

    return {
        "record_count": record_count,
        "transaction_count": transaction_count if transactions_complete else None,
        "transactions_complete": transactions_complete,
        "product_count": int(row["product_count"] or 0),
        "category_count": int(row["category_count"] or 0),
        "revenue": revenue,
        "units_sold": units,
        "gross_profit": gross_profit,
        "gross_profit_complete": gross_profit_complete,
        "average_order_value": average_order_value,
        "gross_margin_pct": gross_margin,
    }


def _comparison(current: float | int | None, previous: float | int | None) -> dict:
    return {
        "current": current,
        "previous": previous,
        "change_pct": percent_change(current, previous),
    }


def get_analytics_overview(
    db: Session,
    dataset: Dataset,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
) -> dict:
    if not dataset.date_min or not dataset.date_max:
        raise AnalyticsError("This dataset does not contain a valid transaction date range.")

    date_from = start_date or dataset.date_min
    date_to = end_date or dataset.date_max
    if date_from > date_to:
        raise AnalyticsError("start_date must be on or before end_date.")

    period_days = (date_to - date_from).days + 1
    comparison_to = date_from - timedelta(days=1)
    comparison_from = comparison_to - timedelta(days=period_days - 1)

    has_cost_column = "Unit Cost" in (dataset.columns or [])
    has_transaction_id_column = "Transaction ID" in (dataset.columns or [])
    current = _summary(
        db, dataset.id, date_from, date_to, category,
        has_cost_column, has_transaction_id_column,
    )
    previous = _summary(
        db, dataset.id, comparison_from, comparison_to, category,
        has_cost_column, has_transaction_id_column,
    )

    transactions = None
    if current["transactions_complete"]:
        previous_transactions = (
            previous["transaction_count"] if previous["transactions_complete"] else None
        )
        transactions = _comparison(
            current["transaction_count"], previous_transactions
        )
    average_order_value = None
    if current["average_order_value"] is not None:
        previous_aov = (
            previous["average_order_value"]
            if previous["average_order_value"] is not None
            else None
        )
        average_order_value = _comparison(
            current["average_order_value"], previous_aov
        )
    gross_profit = None
    if current["gross_profit_complete"]:
        previous_profit = (
            previous["gross_profit"] if previous["gross_profit_complete"] else None
        )
        gross_profit = _comparison(
            current["gross_profit"], previous_profit
        )

    return {
        "dataset_id": dataset.id,
        "date_from": date_from,
        "date_to": date_to,
        "comparison_date_from": comparison_from,
        "comparison_date_to": comparison_to,
        "currency_code": "INR",
        "revenue": _comparison(current["revenue"], previous["revenue"]),
        "units_sold": _comparison(current["units_sold"], previous["units_sold"]),
        "transactions": transactions,
        "average_order_value": average_order_value,
        "gross_profit": gross_profit,
        "sales_records": current["record_count"],
        "product_count": current["product_count"],
        "category_count": current["category_count"],
        "gross_margin_pct": current["gross_margin_pct"],
        "transaction_count_available": current["transactions_complete"],
        "transaction_count_note": (
            None if current["transactions_complete"]
            else "Order metrics are unavailable because one or more sales rows have no transaction ID."
        ),
        "gross_profit_available": current["gross_profit_complete"],
        "gross_profit_note": (
            None if current["gross_profit_complete"]
            else "Gross profit is unavailable because Unit Cost is missing for one or more selected rows."
        ),
    }


def _period_bucket(value: date, granularity: Granularity) -> date:
    if granularity == "daily":
        return value
    if granularity == "weekly":
        return value - timedelta(days=value.weekday())
    return date(value.year, value.month, 1)


def get_sales_trends(
    db: Session,
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    granularity: Granularity = "daily",
) -> list[dict]:
    conditions = _filters(dataset_id, start_date, end_date, category)
    statement = (
        select(
            SalesRecord.transaction_date.label("sales_date"),
            func.sum(SalesRecord.revenue).label("revenue"),
            func.sum(SalesRecord.quantity).label("units_sold"),
            func.count(SalesRecord.id).label("row_count"),
            func.count(SalesRecord.unit_cost).label("cost_rows"),
            func.sum(
                SalesRecord.quantity * (SalesRecord.unit_price - SalesRecord.unit_cost)
            ).label("gross_profit"),
        )
        .where(*conditions)
        .group_by(SalesRecord.transaction_date)
        .order_by(SalesRecord.transaction_date.asc())
    )

    buckets: dict[date, dict[str, Any]] = defaultdict(
        lambda: {"revenue": 0.0, "units_sold": 0.0, "row_count": 0, "cost_rows": 0, "gross_profit_sum": 0.0}
    )
    for row in db.execute(statement):
        period = _period_bucket(row.sales_date, granularity)
        item = buckets[period]
        item["revenue"] += float(row.revenue or 0.0)
        item["units_sold"] += float(row.units_sold or 0.0)
        item["row_count"] += int(row.row_count or 0)
        item["cost_rows"] += int(row.cost_rows or 0)
        item["gross_profit_sum"] += float(row.gross_profit or 0.0)

    points = []
    for period, item in sorted(buckets.items()):
        profit = (
            item["gross_profit_sum"]
            if item["row_count"] > 0 and item["row_count"] == item["cost_rows"]
            else None
        )
        points.append({
            "period_start": period.isoformat(),
            "revenue": round(item["revenue"], 2),
            "units_sold": round(item["units_sold"], 2),
            "gross_profit": round(profit, 2) if profit is not None else None,
        })
    return points


def get_category_performance(
    db: Session,
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
) -> dict:
    conditions = _filters(dataset_id, start_date, end_date, category)
    total_revenue = float(
        db.scalar(
            select(func.coalesce(func.sum(SalesRecord.revenue), 0.0)).where(*conditions)
        ) or 0.0
    )
    statement = (
        select(
            SalesRecord.category.label("category"),
            func.sum(SalesRecord.revenue).label("revenue"),
            func.sum(SalesRecord.quantity).label("units_sold"),
            func.count(distinct(SalesRecord.product)).label("product_count"),
            func.count(SalesRecord.id).label("row_count"),
            func.count(SalesRecord.unit_cost).label("cost_rows"),
            func.sum(
                SalesRecord.quantity * (SalesRecord.unit_price - SalesRecord.unit_cost)
            ).label("gross_profit"),
        )
        .where(*conditions)
        .group_by(SalesRecord.category)
        .order_by(func.sum(SalesRecord.revenue).desc(), SalesRecord.category.asc())
    )
    items = []
    for row in db.execute(statement):
        revenue = float(row.revenue or 0.0)
        profit = (
            float(row.gross_profit or 0.0)
            if int(row.row_count or 0) > 0 and int(row.row_count or 0) == int(row.cost_rows or 0)
            else None
        )
        items.append({
            "category": row.category,
            "revenue": round(revenue, 2),
            "units_sold": round(float(row.units_sold or 0.0), 2),
            "product_count": int(row.product_count or 0),
            "revenue_share_pct": round(revenue / total_revenue * 100, 2) if total_revenue else 0.0,
            "gross_profit": round(profit, 2) if profit is not None else None,
        })
    return {"total_revenue": round(total_revenue, 2), "items": items}


def get_product_performance(
    db: Session,
    dataset_id: str,
    start_date: date | None = None,
    end_date: date | None = None,
    category: str | None = None,
    sort_by: SortMetric = "revenue",
    limit: int = 10,
    offset: int = 0,
) -> dict:
    conditions = _filters(dataset_id, start_date, end_date, category)
    total_revenue = float(
        db.scalar(
            select(func.coalesce(func.sum(SalesRecord.revenue), 0.0)).where(*conditions)
        ) or 0.0
    )
    grouped = (
        select(SalesRecord.product, SalesRecord.category)
        .where(*conditions)
        .group_by(SalesRecord.product, SalesRecord.category)
        .subquery()
    )
    total_count = int(db.scalar(select(func.count()).select_from(grouped)) or 0)

    sort_expression = (
        func.sum(SalesRecord.revenue)
        if sort_by == "revenue"
        else func.sum(SalesRecord.quantity)
    )
    statement = (
        select(
            SalesRecord.product.label("product"),
            SalesRecord.category.label("category"),
            func.sum(SalesRecord.revenue).label("revenue"),
            func.sum(SalesRecord.quantity).label("units_sold"),
            func.count(SalesRecord.id).label("row_count"),
            func.count(SalesRecord.unit_cost).label("cost_rows"),
            func.sum(
                SalesRecord.quantity * (SalesRecord.unit_price - SalesRecord.unit_cost)
            ).label("gross_profit"),
        )
        .where(*conditions)
        .group_by(SalesRecord.product, SalesRecord.category)
        .order_by(sort_expression.desc(), SalesRecord.product.asc())
        .limit(limit)
        .offset(offset)
    )
    items = []
    for row in db.execute(statement):
        revenue = float(row.revenue or 0.0)
        units = float(row.units_sold or 0.0)
        profit = (
            float(row.gross_profit or 0.0)
            if int(row.row_count or 0) > 0 and int(row.row_count or 0) == int(row.cost_rows or 0)
            else None
        )
        items.append({
            "product": row.product,
            "category": row.category,
            "revenue": round(revenue, 2),
            "units_sold": round(units, 2),
            "average_selling_price": round(revenue / units, 2) if units else 0.0,
            "revenue_share_pct": round(revenue / total_revenue * 100, 2) if total_revenue else 0.0,
            "gross_profit": round(profit, 2) if profit is not None else None,
        })
    return {"total_count": total_count, "items": items}
