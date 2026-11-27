"""Product-level daily demand forecasting and diagnostics.

The service uses a chronological holdout and compares Random Forest against a
seasonal-naive (lag-7) baseline. Missing calendar days inside the product's
observed date range are treated as zero-demand days; the response explicitly
reports this assumption and data coverage.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import SalesRecord
from app.core.config import settings

MIN_CALENDAR_DAYS = 60
MIN_SALES_DAYS = 12
MIN_FEATURE_ROWS = 30
MIN_TRAIN_ROWS = 24
MIN_TEST_ROWS = 6
HISTORY_CHART_DAYS = 90

FEATURE_COLUMNS = [
    "day_of_week",
    "day_of_month",
    "month",
    "week_of_year",
    "is_weekend",
    "lag_1",
    "lag_7",
    "lag_14",
    "lag_28",
    "rolling_mean_7",
    "rolling_mean_28",
]


class ForecastError(ValueError):
    """Raised when a product does not have enough usable history to forecast."""


def get_forecast_products(db: Session, dataset_id: str) -> list[dict[str, Any]]:
    """Return per-product history coverage and forecast eligibility."""
    statement = (
        select(
            SalesRecord.product.label("product"),
            func.min(SalesRecord.transaction_date).label("first_sale_date"),
            func.max(SalesRecord.transaction_date).label("last_sale_date"),
            func.count(func.distinct(SalesRecord.transaction_date)).label("sales_days"),
            func.sum(SalesRecord.quantity).label("total_units_sold"),
        )
        .where(SalesRecord.dataset_id == dataset_id)
        .group_by(SalesRecord.product)
        .order_by(SalesRecord.product.asc())
    )

    results: list[dict[str, Any]] = []
    for row in db.execute(statement):
        first_date = row.first_sale_date
        last_date = row.last_sale_date
        calendar_days = (last_date - first_date).days + 1
        sales_days = int(row.sales_days or 0)
        zero_filled_days = max(calendar_days - sales_days, 0)
        coverage_pct = (sales_days / calendar_days * 100) if calendar_days else 0.0

        reasons = []
        if calendar_days < MIN_CALENDAR_DAYS:
            reasons.append(f"Needs at least {MIN_CALENDAR_DAYS} calendar days of history.")
        if sales_days < MIN_SALES_DAYS:
            reasons.append(f"Needs at least {MIN_SALES_DAYS} days with recorded sales.")
        results.append({
            "product": row.product,
            "first_sale_date": first_date,
            "last_sale_date": last_date,
            "calendar_days": calendar_days,
            "sales_days": sales_days,
            "zero_filled_days": zero_filled_days,
            "sales_day_coverage_pct": round(coverage_pct, 2),
            "total_units_sold": round(float(row.total_units_sold or 0.0), 2),
            "eligible": not reasons,
            "eligibility_message": " ".join(reasons) if reasons else None,
        })
    return results


def build_daily_demand(
    observations: list[tuple[date, float]],
) -> tuple[pd.Series, set[date]]:
    """Aggregate observed dates into a continuous daily series with explicit zero fill."""
    if not observations:
        raise ForecastError("No sales history was found for this product.")

    daily_observed: dict[date, float] = {}
    for transaction_date, quantity in observations:
        daily_observed[transaction_date] = daily_observed.get(transaction_date, 0.0) + float(quantity)

    first_date = min(daily_observed)
    last_date = max(daily_observed)
    index = pd.date_range(first_date, last_date, freq="D")
    series = pd.Series(0.0, index=index, dtype="float64")
    for transaction_date, quantity in daily_observed.items():
        series.loc[pd.Timestamp(transaction_date)] = quantity
    observed_dates = set(daily_observed.keys())
    return series, observed_dates


def build_supervised_frame(daily_demand: pd.Series) -> pd.DataFrame:
    """Build date and lag features; shifted rolling windows prevent target leakage."""
    series = daily_demand.sort_index().astype(float)
    frame = pd.DataFrame(index=series.index)
    frame["target"] = series
    frame["day_of_week"] = frame.index.dayofweek
    frame["day_of_month"] = frame.index.day
    frame["month"] = frame.index.month
    frame["week_of_year"] = frame.index.isocalendar().week.astype(int).to_numpy()
    frame["is_weekend"] = (frame.index.dayofweek >= 5).astype(int)

    for lag in (1, 7, 14, 28):
        frame[f"lag_{lag}"] = frame["target"].shift(lag)
    for window in (7, 28):
        frame[f"rolling_mean_{window}"] = (
            frame["target"].shift(1).rolling(window=window, min_periods=window).mean()
        )
    return frame.dropna().copy()


def _new_model() -> RandomForestRegressor:
    """Fixed, reproducible model configuration for repeatable demonstrations."""
    return RandomForestRegressor(
        n_estimators=200,
        max_depth=8,
        min_samples_split=4,
        min_samples_leaf=2,
        max_features=0.9,
        bootstrap=True,
        random_state=42,
        n_jobs=max(1, min(settings.forecast_model_jobs, 8)),
    )


def _feature_row(future_date: pd.Timestamp, history: list[float]) -> dict[str, float | int]:
    return {
        "day_of_week": int(future_date.dayofweek),
        "day_of_month": int(future_date.day),
        "month": int(future_date.month),
        "week_of_year": int(future_date.isocalendar().week),
        "is_weekend": int(future_date.dayofweek >= 5),
        "lag_1": float(history[-1]),
        "lag_7": float(history[-7]),
        "lag_14": float(history[-14]),
        "lag_28": float(history[-28]),
        "rolling_mean_7": float(np.mean(history[-7:])),
        "rolling_mean_28": float(np.mean(history[-28:])),
    }


def _metric_pair(actual: np.ndarray, predicted: np.ndarray) -> tuple[float, float]:
    predicted = np.maximum(np.asarray(predicted, dtype=float), 0.0)
    return (
        float(mean_absolute_error(actual, predicted)),
        float(np.sqrt(mean_squared_error(actual, predicted))),
    )


def generate_product_forecast(
    observations: list[tuple[date, float]],
    product: str,
    horizon_days: int = 7,
) -> dict[str, Any]:
    """Evaluate on the last chronological 20%, then refit on all history for forecasting."""
    if not 1 <= horizon_days <= 30:
        raise ForecastError("Forecast horizon must be between 1 and 30 days.")

    daily, observed_dates = build_daily_demand(observations)
    calendar_days = int(len(daily))
    sales_days = len(observed_dates)
    if calendar_days < MIN_CALENDAR_DAYS:
        raise ForecastError(
            f"At least {MIN_CALENDAR_DAYS} calendar days are required; "
            f"this product has {calendar_days}."
        )
    if sales_days < MIN_SALES_DAYS:
        raise ForecastError(
            f"At least {MIN_SALES_DAYS} days with recorded sales are required; "
            f"this product has {sales_days}."
        )

    supervised = build_supervised_frame(daily)
    if len(supervised) < MIN_FEATURE_ROWS:
        raise ForecastError(
            f"Only {len(supervised)} usable training rows remain after feature engineering; "
            f"at least {MIN_FEATURE_ROWS} are required."
        )

    split_index = int(len(supervised) * 0.8)
    train = supervised.iloc[:split_index]
    test = supervised.iloc[split_index:]
    if len(train) < MIN_TRAIN_ROWS or len(test) < MIN_TEST_ROWS:
        raise ForecastError(
            "Not enough observations for a reliable chronological train/test split. "
            "Import a longer sales history."
        )

    # Rolling one-step-ahead evaluation: features for each test date use only
    # values dated before that test date. This does not simulate a 30-day recursive test.
    validation_model = _new_model()
    validation_model.fit(train[FEATURE_COLUMNS], train["target"])
    model_predictions = np.maximum(
        validation_model.predict(test[FEATURE_COLUMNS]), 0.0
    )
    baseline_predictions = np.maximum(test["lag_7"].to_numpy(dtype=float), 0.0)
    actual = test["target"].to_numpy(dtype=float)

    model_mae, model_rmse = _metric_pair(actual, model_predictions)
    baseline_mae, baseline_rmse = _metric_pair(actual, baseline_predictions)
    mae_skill_pct = (
        round((1 - model_mae / baseline_mae) * 100, 2)
        if baseline_mae > 0
        else None
    )

    # Refit on all available supervised observations before generating the future horizon.
    final_model = _new_model()
    final_model.fit(supervised[FEATURE_COLUMNS], supervised["target"])
    history_values = daily.to_numpy(dtype=float).tolist()
    future_points = []
    for step in range(1, horizon_days + 1):
        forecast_date = daily.index[-1] + timedelta(days=step)
        row = _feature_row(forecast_date, history_values)
        prediction = max(
            0.0,
            float(final_model.predict(pd.DataFrame([row])[FEATURE_COLUMNS])[0]),
        )
        future_points.append({
            "date": forecast_date.date(),
            "predicted_demand": round(prediction, 2),
        })
        history_values.append(prediction)

    zero_filled_days = calendar_days - sales_days
    coverage_pct = sales_days / calendar_days * 100 if calendar_days else 0.0
    warnings = []
    if coverage_pct < 30:
        warnings.append(
            f"Sparse transaction coverage: sales were recorded on {coverage_pct:.1f}% "
            "of calendar days. Missing dates were treated as zero demand; confirm the "
            "CSV includes all trading days before relying on this forecast."
        )
    if baseline_mae < model_mae:
        warnings.append(
            "The seasonal-naive baseline had lower holdout MAE than Random Forest. "
            "Treat the Random Forest forecast cautiously and consider the baseline."
        )
    if float(daily.sum()) == 0:
        warnings.append("No positive demand was recorded in the selected product history.")

    history_start = max(0, len(daily) - HISTORY_CHART_DAYS)
    recent_history = []
    for timestamp, value in daily.iloc[history_start:].items():
        point_date = timestamp.date()
        recent_history.append({
            "date": point_date,
            "actual_demand": round(float(value), 2),
            "zero_filled": point_date not in observed_dates,
        })

    evaluation_points = [
        {
            "date": timestamp.date(),
            "actual_demand": round(float(actual_value), 2),
            "model_prediction": round(float(model_value), 2),
            "seasonal_naive_prediction": round(float(baseline_value), 2),
        }
        for timestamp, actual_value, model_value, baseline_value in zip(
            test.index, actual, model_predictions, baseline_predictions
        )
    ]
    importances = [
        {"feature": feature, "importance": round(float(importance), 5)}
        for feature, importance in zip(FEATURE_COLUMNS, final_model.feature_importances_)
    ]
    importances.sort(key=lambda item: item["importance"], reverse=True)

    return {
        "product": product,
        "model_name": "RandomForestRegressor",
        "model_version": sklearn.__version__,
        "horizon_days": horizon_days,
        "computed_at": datetime.now(timezone.utc),
        "target": "daily_units_sold",
        "granularity": "daily",
        "coverage": {
            "first_sale_date": daily.index.min().date(),
            "last_sale_date": daily.index.max().date(),
            "calendar_days": calendar_days,
            "sales_days": sales_days,
            "zero_filled_days": zero_filled_days,
            "sales_day_coverage_pct": round(coverage_pct, 2),
            "total_units_sold": round(float(daily.sum()), 2),
        },
        "evaluation": {
            "strategy": "Chronological 80/20 holdout; rolling one-step-ahead predictions",
            "training_observations": len(train),
            "testing_observations": len(test),
            "split_date": test.index.min().date(),
            "model_mae": round(model_mae, 4),
            "model_rmse": round(model_rmse, 4),
            "baseline_name": "Seasonal naive (demand 7 days earlier)",
            "baseline_mae": round(baseline_mae, 4),
            "baseline_rmse": round(baseline_rmse, 4),
            "model_mae_skill_pct": mae_skill_pct,
            "model_beats_baseline": model_mae < baseline_mae,
        },
        "recent_history": recent_history,
        "holdout": evaluation_points,
        "future": future_points,
        "feature_importance": importances,
        "warnings": warnings,
    }


def get_product_observations(
    db: Session,
    dataset_id: str,
    product: str,
) -> list[tuple[date, float]]:
    statement = (
        select(
            SalesRecord.transaction_date,
            func.sum(SalesRecord.quantity).label("daily_quantity"),
        )
        .where(
            SalesRecord.dataset_id == dataset_id,
            SalesRecord.product == product,
        )
        .group_by(SalesRecord.transaction_date)
        .order_by(SalesRecord.transaction_date.asc())
    )
    return [
        (row.transaction_date, float(row.daily_quantity or 0.0))
        for row in db.execute(statement)
    ]
