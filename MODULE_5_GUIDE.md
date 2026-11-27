# StockSense — Module 5: Marketing & Product Growth

Module 5 adds three PostgreSQL-backed capabilities on top of the existing data foundation:

1. Product growth classification using equal-length current and prior periods.
2. Discount scenario simulation using observed weighted-average selling price and unit cost.
3. Market-basket product associations using distinct product pairs within transaction IDs.

No database migration is required. Module 5 reads the existing `sales_records` table and does not modify imported data or inventory records.

## Files added

```text
backend/
  app/
    schemas/marketing.py
    services/marketing.py
    api/v1/endpoints/marketing.py
    api/v1/router.py              (updated)
  tests/
    test_marketing.py
    test_marketing_api.py

frontend/
  src/
    App.tsx                        (updated)
    features/marketing/
      types.ts
      api.ts
      MarketingPage.tsx
      marketing.css
```

## Apply the patch

1. Stop the backend and frontend terminals with Ctrl+C.
2. Extract `StockSense_Module5_Patch.zip` into the existing project root.
3. Merge folders and allow the listed source files to be overwritten.
4. Keep `.env`, `.venv`, `node_modules`, and PostgreSQL storage untouched.

## Backend verification

From `backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

No Alembic migration is required for this module.

New API routes:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/datasets/{id}/marketing/filters` | Categories/products and basket metadata |
| GET | `/api/v1/datasets/{id}/marketing/growth` | Product growth vs equal-length preceding period |
| POST | `/api/v1/datasets/{id}/marketing/discount-simulation` | Discount and margin scenario |
| GET | `/api/v1/datasets/{id}/marketing/associations` | Product pairs and association metrics |

Swagger: `http://127.0.0.1:8000/docs`.

## Frontend verification

From `frontend`:

```powershell
npm run build
npm run dev
```

Open `http://localhost:5173` and choose Product growth.

## Metric definitions

### Product growth

The selected current window is compared to the immediately preceding window with the same number of calendar days.

`Growth % = (Current value - Previous value) / Previous value × 100`

Classification:
- Growing: growth greater than the configured positive threshold.
- Declining: growth below the negative threshold.
- Stable: within the threshold band.
- New / non-comparable: no positive prior-period baseline exists.

### Discount simulation

Observed weighted-average unit selling price and unit cost are used for the selected product and dates.

The displayed scenario assumes volume remains unchanged. Where costs are complete, it calculates gross profit at the same volume and the extra volume required to retain baseline gross profit at the discounted unit margin.

This is a what-if calculation, not a price-elasticity forecast.

### Market basket associations

A basket is a non-empty transaction ID. Each transaction/product pair is deduplicated before pair counting.

- Support = baskets containing both products / identified baskets.
- Confidence A→B = baskets containing A and B / baskets containing A.
- Confidence B→A = baskets containing A and B / baskets containing B.
- Lift A→B = confidence A→B / support of B.

Association analysis requires multiple distinct products to share the same transaction ID. The original sample CSV assigns one unique order ID per row, so it is expected to show an explanation that no product pairs are available. An optional `sample_marketing_baskets.csv` is included in this module package; it contains repeated order IDs across multiple product lines and can be uploaded as a second dataset to demonstrate association rules.

## Limitations

- Product classification is descriptive and does not establish why sales changed.
- Period-over-period comparisons do not adjust for seasonality or unequal trading-day calendars.
- Discount simulation assumes constant volume and uses observed average price/cost; it does not estimate customer price elasticity.
- Market-basket metrics indicate co-occurrence, not causation or recommendation effectiveness.
- The sample data does not contain multi-item baskets, so no association pairs are expected from it.
