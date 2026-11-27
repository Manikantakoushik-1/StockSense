# StockSense — Module 2: Sales Analytics Engine

Module 2 extends the verified Phase 1 data foundation. It does not change the database schema,
so **no Alembic migration is required**.

## What is added

- PostgreSQL-backed KPI and comparison queries
- Revenue and unit sales trends at daily, weekly, and monthly granularity
- Category contribution and product ranking endpoints
- Date range and category filters applied consistently across analytics endpoints
- React analytics workspace with responsive Recharts visualizations
- Product ranking sort control and CSV export
- Tests for calculation rules and HTTP API responses

## Files added

```text
backend/app/schemas/analytics.py
backend/app/services/analytics.py
backend/app/api/v1/endpoints/analytics.py
backend/tests/conftest.py
backend/tests/test_analytics.py
backend/tests/test_analytics_api.py

frontend/src/features/analytics/types.ts
frontend/src/features/analytics/api.ts
frontend/src/features/analytics/AnalyticsPage.tsx
frontend/src/features/analytics/analytics.css
```

## Files modified

```text
backend/app/api/v1/router.py
backend/.env.example
frontend/package.json
frontend/src/App.tsx
docker-compose.yml
README.md
```

The patch archive intentionally does not include your local `.env`, `.venv`, `node_modules`,
PostgreSQL volume, or uploaded CSV storage.

## Apply the Module 2 patch

1. Stop the Vite and Uvicorn development servers with `Ctrl+C`.
2. Extract `StockSense_Module2_Patch.zip` into the existing `StockSense_Phase1_Module1` project
   directory. Allow files in `backend` and `frontend` to be merged/overwritten.
3. Keep your existing `backend/.env`. It must still point to host port `5433`, e.g.:

   ```env
   DATABASE_URL=postgresql+psycopg://stocksense:stocksense_dev@127.0.0.1:5433/stocksense
   ```

4. Confirm `docker-compose.yml` uses `127.0.0.1:5433:5432` and keep PostgreSQL running.
5. In the `frontend` terminal, run:

   ```powershell
   npm install
   npm run build
   npm run dev
   ```

   `npm install` updates the existing lock file and installs Recharts, added for Module 2 charts.
6. In the `backend` terminal, run:

   ```powershell
   .\.venv\Scripts\python.exe -m pytest -q
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
   ```

7. Open `http://localhost:5173` and select **Sales analytics** in the left navigation.

Do not run `alembic upgrade head` for Module 2: the existing `datasets` and `sales_records`
tables already contain all fields required by this module.

## Analytics API endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/api/v1/datasets/{id}/analytics/filters` | Available date range and categories |
| GET | `/api/v1/datasets/{id}/analytics/overview` | KPI values and equal-length previous-period comparison |
| GET | `/api/v1/datasets/{id}/analytics/trends` | Daily, weekly, or monthly revenue and quantity trend |
| GET | `/api/v1/datasets/{id}/analytics/categories` | Revenue, units, product count and revenue share by category |
| GET | `/api/v1/datasets/{id}/analytics/products` | Ranked products with limit/offset pagination |

Useful query parameters:

- `start_date=YYYY-MM-DD`
- `end_date=YYYY-MM-DD`
- `category=Accessories`
- `granularity=daily|weekly|monthly` on trends
- `sort_by=revenue|units_sold`, `limit=1..50`, `offset>=0` on products

API docs: `http://127.0.0.1:8000/docs`

## PowerShell API smoke test

Retrieve the dataset ID:

```powershell
$datasets = Invoke-RestMethod "http://127.0.0.1:8000/api/v1/datasets"
$datasetId = $datasets[0].id
$datasetId
```

Request overview:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/datasets/$datasetId/analytics/overview?start_date=2026-01-01&end_date=2026-03-27"
```

Request monthly trends:

```powershell
Invoke-RestMethod "http://127.0.0.1:8000/api/v1/datasets/$datasetId/analytics/trends?start_date=2026-01-01&end_date=2026-03-27&granularity=monthly"
```

## Calculation definitions

- Revenue: sum of the row-level `revenue` value created during CSV ingestion (`quantity × unit_price`).
- Units sold: sum of `quantity`.
- Gross profit: sum of `quantity × (unit_price − unit_cost)`, shown only if the dataset has `Unit Cost`
  and every selected row has a valid cost.
- Average order value: revenue divided by distinct transaction IDs, shown only if every selected
  row has a transaction ID.
- Revenue share: category or product revenue divided by total selected-period revenue.
- Period comparison: the immediately preceding date window with the same inclusive number of days.
- Percentage change: `(current − previous) / previous × 100`; omitted when the previous baseline is
  zero or unavailable.
- Weekly trend buckets begin on Monday. Trend points are emitted for periods with source rows;
  missing dates are not automatically invented as zero-sales days.

## Expected values for the supplied sample CSV

For the untouched `sample_retail_upload.csv` (60 accepted rows):

| Metric | Expected result |
|---|---:|
| Revenue | ₹211,320 |
| Units sold | 180 |
| Gross profit | ₹93,870 |
| Average order value | ₹3,522 |
| Distinct transactions | 60 |
| Products | 4 |
| Categories | 2 |
| Accessories revenue | ₹152,865 (72.34%) |
| Electronics revenue | ₹58,455 (27.66%) |
| Top product | Mechanical Keyboard — ₹85,455 |

The full selected dataset range has no earlier comparison window in this sample, so percentage-change
badges should show that no comparison baseline is available. Select a shorter date range to compare
against the preceding equal-length period.

## Verification

Backend tests use isolated SQLite fixtures so they can validate query and response logic without
modifying the PostgreSQL database used by the application. The real app continues to use PostgreSQL.

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

Expected current test count: **11 passed**.

Frontend production-build verification must be run locally after `npm install` because the package
registry is not available in the code-generation environment.
