# StockSense — Module 3: Demand Forecasting Engine

Module 3 adds a product-level daily demand forecasting workflow on top of Module 1 and Module 2.
It does not change the PostgreSQL schema, so **no Alembic migration is required**.

## 1. What is included

- Product history eligibility endpoint.
- Daily product demand aggregation from PostgreSQL.
- Missing-date zero-fill inside each product's observed date range, with coverage reporting.
- Calendar, lag, and shifted rolling-mean feature engineering.
- RandomForestRegressor with fixed random seed and documented parameters.
- Chronological 80/20 holdout evaluation.
- Seasonal-naive lag-7 baseline for context.
- MAE and RMSE diagnostics; no claim that Random Forest always beats the baseline.
- Recursive 7-, 14-, or 30-day daily forecasts.
- Feature-importance output.
- React forecasting workspace with model evaluation, future demand chart, history coverage and warnings.
- Backend tests for zero-fill, leakage-safe rolling features, determinism, insufficient history and API behavior.

## 2. Files added or changed

### Backend

```text
backend/
├── requirements.txt                         # adds scikit-learn
├── app/
│   ├── api/v1/
│   │   ├── router.py                        # includes forecasting router
│   │   └── endpoints/
│   │       └── forecasting.py               # new endpoints
│   ├── schemas/
│   │   └── forecasting.py                   # response contracts
│   └── services/
│       └── forecasting.py                   # data prep, model, evaluation, forecast
└── tests/
    ├── test_forecasting.py                  # service/unit tests
    └── test_forecasting_api.py              # API + database integration tests
```

### Frontend

```text
frontend/src/
├── App.tsx                                   # enables Demand Forecasting navigation
└── features/forecasting/
    ├── types.ts
    ├── api.ts
    ├── ForecastPage.tsx
    └── forecasting.css
```

## 3. Setup after applying the patch

Keep your current Module 1 and 2 `.env`, `.venv`, PostgreSQL volume, and uploaded datasets.

### Backend terminal

```powershell
cd backend

.\.venv\Scripts\python.exe -m pip install -r requirements.txt

.\.venv\Scripts\python.exe -m pytest -q

.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The pip command installs scikit-learn in the existing virtual environment. Do not delete or recreate `.venv`.

### Frontend terminal

```powershell
cd frontend

npm run build
npm run dev
```

No new frontend package is needed; Recharts was added in Module 2.

## 4. API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/datasets/{dataset_id}/forecast/products` | List products, coverage and eligibility |
| GET | `/api/v1/datasets/{dataset_id}/forecast?product=Wireless%20Mouse&horizon_days=7` | Train/evaluate and return a future forecast |

Open `http://127.0.0.1:8000/docs` to inspect the contracts interactively.

### Product eligibility

A product is marked eligible if it has at least:
- 60 calendar days between its first and last recorded sales dates.
- 12 distinct dates with recorded sales.

The service then verifies that lag engineering creates enough training and holdout observations.

## 5. Feature engineering

The daily target is the sum of quantities for a product on each date. The feature set includes:

- `day_of_week`, `day_of_month`, `month`, `week_of_year`, `is_weekend`
- `lag_1`, `lag_7`, `lag_14`, `lag_28`
- `rolling_mean_7`, `rolling_mean_28`

Rolling means are shifted by one day before computation. The target date is not included in its own rolling predictors.

## 6. Evaluation design

The model uses a chronological 80/20 split; the last 20% of feature-ready dates are held out. The evaluation is a rolling one-step-ahead test: for each holdout date, lag features use actual observations from dates before that date. It is **not** a recursive multi-week backtest.

Metrics:
- MAE: mean absolute error in units per day.
- RMSE: root mean squared error in units per day.
- Baseline: seasonal naive prediction using the demand from seven days earlier.

Future multi-day forecasts are recursive: previously predicted values become lags for later future dates.

## 7. Data-quality assumptions and limitations

- Calendar days missing between a product's first and last observed sale are filled with zero demand. This is only defensible when the uploaded data is expected to cover all relevant trading days. The UI reports sales-day coverage and warns when it is sparse.
- The sample CSV is intentionally sparse: it contains only 15 sales dates per product across its observed calendar span. It meets the module's minimum eligibility rule but should be treated as a functional demonstration, not strong evidence of forecasting accuracy.
- Random Forest does not naturally extrapolate a trend indefinitely; forecasts depend on engineered calendar/lag features and the observed history.
- Feature importance describes split usage within this fitted forest; it is not a causal explanation.
- Metrics from a short or sparse dataset can be unstable. The app compares the model with a naive baseline and displays warnings.
- Forecast training runs synchronously in the API for this local academic phase. Larger production workloads should use a background job queue, persist model runs, and add model/data versioning.

## 8. Acceptance tests

1. Existing Module 1 and Module 2 tests remain green.
2. Forecast product endpoint lists eligibility for each product.
3. Product with insufficient history is clearly marked or returns HTTP 422 on forecast request.
4. Forecast endpoint returns 7/14/30 future points for an eligible product.
5. MAE, RMSE and baseline MAE/RMSE are non-negative.
6. Future demand is never negative.
7. Repeated runs with the same data produce identical forecast points (fixed random state and same dependency version).
8. UI shows data coverage warnings when sales-day coverage is low.
9. Forecast chart distinguishes holdout evaluation from future estimates.

## 9. No migration

Module 3 is stateless: each forecast is computed on demand from existing `sales_records`. No new model table is added in this phase, so don't run Alembic for Module 3.
