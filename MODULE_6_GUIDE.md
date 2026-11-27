# StockSense — Module 6: Business Insights

## Scope

This patch extends the **stabilized Module 5** version from the uploaded source. It adds a read-only, deterministic recommendation engine using the existing sales, inventory, forecasting and marketing services. No new dependencies, database tables, migrations or environment changes are required. No recommendations execute orders or change stock, prices or records.

## Installation (Windows / PowerShell)

Stop backend and frontend with Ctrl+C. Back up the project source, extract `StockSense_Module6_Patch.zip` directly into the existing `StockSense_Phase1_Module1` root, and allow replacement of the API router, `App.tsx` and README. Preserve `.env`, `.venv`, `node_modules`, raw uploads and Docker volumes.

From the project root:

```powershell
docker compose up -d db
docker compose ps
```

Backend terminal:

```powershell
cd backend
.\.venv\Scripts\python.exe -m alembic current
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Expected migration: `0002_inventory_foundation (head)`. Expected test count: 46. No Alembic upgrade is needed for this module.

Frontend terminal:

```powershell
cd frontend
npm run build
npm run dev
```

Open http://localhost:5173 and click **Business insights**. Swagger: http://127.0.0.1:8000/docs.

## API

`GET /api/v1/datasets/{dataset_id}/insights?window_days=30&include_forecasts=true`

`window_days`: integer 1–90; defaults to 30. The effective window ends at the dataset's maximum recorded transaction date and is shortened to at most half the dataset date span (minimum one day) so a prior window can fit. Comparison is suppressed if the prior window is outside recorded metadata, or either window contains no transactions. The report explicitly displays the actual windows. `include_forecasts=false` skips ML work. Unknown dataset: 404. Invalid range: 422.

Returns: sales KPIs, current inventory summary, SKU contribution and growth, up to three forecast signals, sorted recommendations, priority counts, warnings and rules version. The CSV export downloads the exact currently displayed report snapshot, not a fresh calculation, including all findings rather than only filtered cards. CSV strings beginning with formula characters are neutralized before quoting.

## Decision rules (version 1.0.0)

| Rule | Priority | Conditions |
|---|---|---|
| Revenue decline | Medium / High | Change <= -10%; High <= -25%; comparable periods required |
| Negative gross profit | High | Complete cost data and negative gross profit |
| Missing costs / rejected rows / sparse history | Medium | Missing cost, rejected rows, or average sales-day coverage <30% |
| Inventory risk | High / Medium | Out of stock or reorder now = High; low stock = Medium; unknown stock = count recommendation |
| SKU decline | Medium | Recorded revenue down at least 10% on comparable windows |
| Concentration | Medium | Leading SKU contributes >=40% of selected revenue, with multiple SKU signals |
| Discount scenario | Low | Up to three declining healthy-stock SKUs; 10% scenario retains positive margin; required uplift <=50% |
| Bundle scenario | Low | At least 10 identified baskets, >=3 joint baskets, support >=5%, confidence in either direction >=20%, lift >=1.5, both stock statuses healthy; max five |
| Forecast shortfall review | Medium | Forecast end-history aligns with dataset max, coverage >=30%, model beats seasonal-naive baseline, recorded available stock known, forecast sum exceeds available stock |

Priority is a transparent severity rule, not a probability, optimization result, or learned score. Sorting is High → Medium → Low, then area/title. Evidence and recommended next step are supplied for each finding. Sales and growth use the historical window; inventory uses full-history demand and the latest recorded stock; basket associations use full history. Forecasts begin after each product's last recorded sale. Forecast name-to-SKU joins require a one-to-one mapping. Low-confidence, misaligned or incomplete forecasts display Caution/Unavailable without emitting a forecast stock-risk recommendation. A comparison to current stock is only a screening signal, not a guarantee of stockout or fulfillment; verify snapshot freshness and inbound stock.

## Demo dataset

Upload `sample_business_insights.csv` via Data management. It is **synthetic**, not actual retail data: 90 calendar days (2026-08-01 to 2026-10-29), 450 sales rows, 270 identified baskets, five SKUs. It deliberately includes a declining keyboard, a zero-stock Webcam, and two product pairs. Stock values represent a simulated latest snapshot; historical webcam sales and its current zero stock are not contradictory.

With the 30-day window and untouched imported stock, the tested report shows:
- Current revenue INR 360,606; previous revenue INR 472,048; change -23.61%.
- One out-of-stock SKU (Webcam).
- Two bundle candidates (Keyboard + Mouse, Stand + Hub).
- A 10% keyboard promotion scenario and a declining-keyboard finding.
- Up to three forecast signals; exact forecast MAE and resulting forecast alert counts can vary with dependency versions. The test environment showed 1 High, 3 Medium, 3 Low findings.

For the original retail sample, sparse-history warnings are expected. The short basket demo may have insufficient history for ML; this is correct behavior, not a bug.

## Acceptance checks

1. Existing 38 tests and eight new tests pass (46 total).
2. Frontend `npm run build` succeeds locally.
3. New sidebar item opens and no errors occur with no dataset or after a dataset switch.
4. Import the synthetic demo and verify revenue, current/prior dates and stockout.
5. Filter High and Inventory: Webcam appears; each card displays evidence and an action.
6. Change window, toggle ML screening and refresh; previous report is not shown as current.
7. Verify discount and bundle findings, forecast warnings, and product table.
8. Export CSV; check report date, scope, recommendations, evidence and warnings.
9. Open inventory and confirm stock has not changed from running the insight report.

## Test and deployment limits

The full backend test suite ran in isolated SQLite using the existing test fixtures. New tests cover API responses, imported sample files, SKU matching, forecast caution, priority, no writes to current stock, missing cost/comparison, and dataset scope. TypeScript compiled using the supplied dependency tree. Vite's native Linux Rolldown binding is absent from the Windows dependency archive, so the full frontend bundle and browser interaction must be verified locally. No live PostgreSQL or concurrent transaction test was performed here. The engine computes at request time; forecasts are bounded to three candidates but not cached or scheduled, and basket analysis can be expensive on large baskets. Authentication, permissions, background workers, caching, production deployment and performance tests remain Module 7–8 scope.
