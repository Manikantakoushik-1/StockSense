# StockSense — Module 4: Inventory Intelligence

This patch adds PostgreSQL-backed inventory positions, per-product replenishment policies,
stock movement audit history, safety-stock/reorder calculations, FastAPI endpoints, and a
React inventory workspace.

## 1. Important design choices

- Inventory positions are separated from historical sales transactions.
- The Module 2/3 sales records provide demand history; inventory_items stores current on-hand,
  reserved, and inbound quantities.
- inventory_policies stores supplier lead time, cycle service level, and review period per SKU.
- inventory_movements is an append-only ledger for receipts, issues, and physical stock counts.
- Existing datasets are backfilled by Alembic migration 0002 using the latest available stock/cost
  values from each product's imported transactions.
- New CSV imports create inventory positions, default policies, and import movement history in the
  same database transaction as the sales data import.

## 2. Replenishment methodology

Let:
- d = average daily demand across the full observed calendar window
- sigma = sample standard deviation of daily demand, zero-filled within the observed date range
- L = supplier lead time in days
- R = review period in days
- z = standard normal quantile for the selected cycle service level

Safety Stock = z × sigma × sqrt(L)

Reorder Point = d × L + Safety Stock

Target Stock = d × (L + R) + Safety Stock

Inventory Position = On Hand − Reserved + On Order

Recommended Order Quantity = ceil(max(Target Stock − Inventory Position, 0))

The service level controls z (90%, 95%, 97.5%, or 99% recommended UI choices). The API
accepts values from 0.90 to 0.99.

## 3. Data-quality constraints

- Missing calendar days inside the observed dataset window are treated as zero demand. The UI
  warns when average product sales-day coverage is below 30%.
- A product with no current stock receives `Stock unavailable`, not a fabricated zero.
- Stock value is only calculated when current on-hand stock and unit cost are available.
- Items without unit cost are excluded from stock valuation; coverage is disclosed.
- An issue cannot reduce on-hand stock below reserved stock.
- Physical count movement quantity is the new counted on-hand quantity, not a delta.
- These calculations are decision support; they do not create purchase orders or account for
  supplier pack-size constraints, MOQs, or multiple warehouses.

## 4. Apply the patch

1. Stop frontend and backend servers with Ctrl+C. Keep Docker/PostgreSQL running.
2. Extract `StockSense_Module4_Patch.zip` into the existing project root and merge folders.
3. Preserve `backend/.env`, `.venv`, `frontend/.env`, node_modules, and PostgreSQL volume.
4. From the backend folder run:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m pytest -q
```

5. Start FastAPI:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

6. In a second terminal from frontend:

```powershell
npm install
npm run build
npm run dev
```

No new frontend dependency is added. App routes use React lazy loading so the inventory module is split into its own chunk.

## 5. Inventory APIs

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/v1/datasets/{id}/inventory/overview` | Inventory KPIs and category summary |
| GET | `/api/v1/datasets/{id}/inventory/items` | Filtered/paginated inventory recommendations |
| PUT | `/api/v1/datasets/{id}/inventory/items/{product_key}/policy` | Update replenishment policy |
| POST | `/api/v1/datasets/{id}/inventory/items/{product_key}/movements` | Record receipt, issue, or physical count |
| GET | `/api/v1/datasets/{id}/inventory/items/{product_key}/movements` | Read stock movement audit history |

## 6. Test cases

- Overview stock value and SKU count are calculated from database records.
- Product filters and search return expected records.
- Policy values persist and affect computed recommendations.
- Receipt increments on-hand stock.
- Issue decrements on-hand stock and cannot consume reserved units.
- Physical count sets the new on-hand quantity.
- Movement records preserve before/after quantities and reasons.
- Unknown stock stays unavailable until a count or receipt is recorded.
- Dataset deletion cascades inventory child records.

## 7. Limitations and next iteration

This module uses a normal-demand approximation for safety stock. It assumes reasonably stable
lead-time and demand distributions. It does not yet use forecast output directly, model intermittent
demand, account for supplier minimum order quantities, or provide multi-location inventory. Those
are candidates for follow-up refinement after end-to-end verification.
