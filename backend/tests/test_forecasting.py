from datetime import date, timedelta

import numpy as np
import pandas as pd
import pytest

from app.services.forecasting import (
    ForecastError,
    build_daily_demand,
    build_supervised_frame,
    generate_product_forecast,
)


def make_history(days: int = 150):
    start = date(2026, 1, 1)
    rng = np.random.default_rng(17)
    observations = []
    for index in range(days):
        current_date = start + timedelta(days=index)
        weekday_factor = 1.5 if current_date.weekday() >= 5 else 1.0
        quantity = int(rng.poisson(4.0 * weekday_factor + (index * 0.01)))
        observations.append((current_date, float(quantity)))
    return observations


def test_daily_demand_fills_only_missing_dates_with_zero():
    observations = [
        (date(2026, 1, 1), 2.0),
        (date(2026, 1, 3), 4.0),
    ]
    daily, observed_dates = build_daily_demand(observations)
    assert len(daily) == 3
    assert daily.iloc[0] == 2.0
    assert daily.iloc[1] == 0.0
    assert daily.iloc[2] == 4.0
    assert date(2026, 1, 2) not in observed_dates


def test_feature_engineering_does_not_include_current_target_in_rolling_mean():
    index = pd.date_range("2026-01-01", periods=40, freq="D")
    series = pd.Series(np.arange(1, 41, dtype=float), index=index)
    frame = build_supervised_frame(series)
    current_date = pd.Timestamp("2026-01-30")
    row = frame.loc[current_date]
    # The seven observations strictly before Jan 30 are 23 through 29.
    assert row["rolling_mean_7"] == pytest.approx(np.mean([23, 24, 25, 26, 27, 28, 29]))
    assert row["lag_1"] == 29.0
    assert row["target"] == 30.0


def test_random_forest_forecast_is_reproducible_and_returns_metrics():
    history = make_history()
    first = generate_product_forecast(history, "Test Product", horizon_days=14)
    second = generate_product_forecast(history, "Test Product", horizon_days=14)

    assert first["model_name"] == "RandomForestRegressor"
    assert first["horizon_days"] == 14
    assert len(first["future"]) == 14
    assert len(first["holdout"]) >= 6
    assert first["evaluation"]["model_mae"] >= 0
    assert first["evaluation"]["model_rmse"] >= 0
    assert first["evaluation"]["baseline_mae"] >= 0
    assert first["future"] == second["future"]
    assert all(point["predicted_demand"] >= 0 for point in first["future"])
    assert first["coverage"]["calendar_days"] == 150
    assert first["coverage"]["sales_days"] == 150


def test_forecast_rejects_insufficient_history():
    history = make_history(35)
    with pytest.raises(ForecastError, match="calendar days"):
        generate_product_forecast(history, "Short History", horizon_days=7)


def test_forecast_rejects_invalid_horizon():
    history = make_history()
    with pytest.raises(ForecastError, match="between 1 and 30"):
        generate_product_forecast(history, "Test Product", horizon_days=45)
