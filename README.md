# StockSense | Retail Intelligence

[![StockSense verification](https://github.com/Manikantakoushik-1/StockSense/actions/workflows/ci.yml/badge.svg)](https://github.com/Manikantakoushik-1/StockSense/actions/workflows/ci.yml) [![Release v1.0.0](https://img.shields.io/badge/release-v1.0.0-blue)](https://github.com/Manikantakoushik-1/StockSense/releases/tag/v1.0.0)

**StockSense 1.0 (local Docker release)** is an authenticated full-stack retail decision-support application. It converts transaction CSVs into sales metrics, product-level demand forecasts, inventory recommendations, growth analysis and explainable business actions. Built as a B.Tech software engineering and applied machine learning project; the included datasets are synthetic, and recommendations require human review.

## Live public demo

[**Launch StockSense**](https://manikantakoushik-1.github.io/Portfolio/stocksense/) — an interactive, read-only GitHub Pages snapshot with sales analytics, Random Forest demand forecasts and replenishment scenarios. It uses 16,730 generated sales lines, 8,702 distinct orders and 12 products priced in INR. No login, API credentials, uploads or database writes. The authenticated full-stack release remains available through Docker below.

[Public demo implementation and provenance](demo/README.md)

## At a glance

| 8 implemented modules | 65 backend tests passed (Linux) | 16,730 synthetic transaction lines | 50.7 ms local p95 |
| --- | --- | --- | --- |

The p95 figure is from 20 sequential analytics API requests on the local Docker release, not a concurrent-load benchmark. The latest verified GitHub-hosted run also passed backend, frontend and container integration jobs.

**Stack:** Python · FastAPI · PostgreSQL · Redis · Scikit-learn · React · TypeScript · Docker · Nginx

[Quick start](#run-the-containerized-release) · [Architecture](#architecture) · [Testing and performance](#test-and-verify) · [Screenshots](#application-screenshots) · [v1.0.0 release](https://github.com/Manikantakoushik-1/StockSense/releases/tag/v1.0.0)

### Featured: Business Insights & Recommendation Engine

![Business insights dashboard showing ranked and explained retail recommendations, with a wider view of the StockSense application interface](docs/screenshots/business-insights.png)

*StockSense identifies and prioritizes business actions using sales, inventory, forecast and marketing evidence. Screenshot uses synthetic retail data from the locally deployed application.*

## What it does

| Workspace | Features |
|---|---|
| Data management | CSV column mapping, row validation, SHA-256 per-account duplicate detection, previews |
| Sales analytics | Revenue, units, gross profit, AOV, product and category rankings, period comparison |
| Demand forecasting | Random Forest Regression, calendar/lag/rolling features, chronological evaluation, seasonal-naive baseline, 7/14/30-day forecasts |
| Inventory | Current stock, replenishment policies, safety stock, reorder points, stock movement audit |
| Product growth | Equal-period comparisons, discount scenarios, support/confidence/lift product associations |
| Business insights | Ranked, explainable findings using sales, stock, forecasts and marketing evidence; CSV export |
| Platform | Argon2id + JWT revocable sessions, owner-scoped datasets, PostgreSQL background jobs, Redis forecast caching |
| Release | Docker images, Nginx same-origin gateway, health checks, migrations, CI verification |

## Architecture

```mermaid
flowchart LR
    U[Browser: React + TypeScript] -->|HTTP loopback| W[Nginx: static bundle and API proxy]
    W -->|REST JSON and multipart| A[FastAPI: auth + services]
    A --> D[(PostgreSQL 18)]
    A --> S[Raw CSV storage]
    A --> R[(Redis forecast cache)]
    J[Background Python worker] --> D
    J --> R
    J --> M[Scikit-learn Random Forest]
    G[Alembic one-shot migration] --> D
```

Nginx is the only published release port; the worker, PostgreSQL and Redis are internal. The API is a modular monolith, not a microservice system. It persists analytical history and inventory state separately. See [architecture and ER diagram](docs/ARCHITECTURE.md) and [technical implementation report](docs/IMPLEMENTATION_REPORT.md).

## Run the containerized release

Prerequisites: Docker Desktop or Docker Engine with Compose v2, Internet access for initial image builds, and a terminal. Existing installations must follow the backup-first [Module 8 upgrade guide](MODULE_8_GUIDE.md) to keep their original data. The following is for a **fresh** installation:

```powershell
Copy-Item .env.release.example .env.release
New-Item -ItemType Directory -Force .\backend\storage\uploads | Out-Null
```

Set `STOCKSENSE_DB_PASSWORD` and `JWT_SECRET` in `.env.release` to unique local secrets. Use the raw password (not URL-encoded); for an existing database it must match the stored PostgreSQL credential. Single-quote dotenv values containing special characters. Use `python -c "import secrets; print(secrets.token_hex(32))"` separately for each; never commit secrets. On native Linux use the storage owner's numeric UID/GID in the same file. Then:

```powershell
docker compose --env-file .env.release -f compose.release.yml config --quiet
docker compose --env-file .env.release -f compose.release.yml up --build -d
docker compose --env-file .env.release -f compose.release.yml ps -a
docker compose --env-file .env.release -f compose.release.yml exec api python -m app.manage create-admin admin
```

Open **http://127.0.0.1:8080** and sign in. Import `sample_business_insights.csv` for the full demonstration. The one-shot migration container should exit successfully. Readiness: `http://127.0.0.1:8080/api/v1/health/ready`. This release is loopback-only, not public hosting. See the guide before changing networking.

## Development mode (Windows)

Development uses host port 5433 for PostgreSQL, 6380 for Redis, 8000 for FastAPI, and 5173 for Vite. Stop the release stack first, without deleting volumes.

```powershell
docker compose up -d db redis
cd backend
# For a new setup only: copy .env.example to .env, create a venv and configure JWT_SECRET.
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m alembic upgrade head
# For a new DB only: .\.venv\Scripts\python.exe -m app.manage create-admin admin
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
```

Separate terminal from project root:

```powershell
cd backend
.\.venv\Scripts\python.exe -m app.worker
```

Separate frontend terminal:

```powershell
cd frontend
npm ci --include=optional
npm run build
npm run dev
```

Open http://localhost:5173. Development API docs: http://127.0.0.1:8000/docs. See [Module 7](MODULE_7_GUIDE.md) for account migration and settings.

## Test and verify

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -q
```

Run the release smoke test from the project root against the running release:

```powershell
.\backend\.venv\Scripts\python.exe scripts\smoke_release.py --bench-requests 20
```

The backend suite contains 65 tests, including credential URL parsing and cross-platform storage regression coverage. All 65 passed in the isolated Linux test environment after the storage hotfix. The final Windows Docker builds, API readiness, PostgreSQL connection, and HTTP integration smoke test passed. The final Windows pytest rerun was not included in the supplied logs.

### Measured local release performance

| Metric | Result |
|---|---:|
| Median (p50) | 38.3 ms |
| 95th percentile | 50.7 ms |
| Maximum | 54.5 ms |

Measured on the local Windows Docker release through Nginx with 20 sequential analytics overview requests. The smoke test verified CSV ingestion, sales analytics, inventory updates, marketing, business insights, background Random Forest forecasting, temporary dataset cleanup, and session revocation. This is a small latency sample, not a concurrent load test or SLA.

GitHub Actions verification has passed for the initial release, documentation updates, the `v1.0.0` release tag, and the security-policy update. The [verified CI run](https://github.com/Manikantakoushik-1/StockSense/actions/runs/46110626584) completed all three jobs (`backend`, `frontend`, and `release-integration`) successfully, including pytest, the frontend production build, the real PostgreSQL/Redis Docker stack, HTTP smoke testing, Redis and migration checks, and Chromium browser acceptance. The live [workflow history](https://github.com/Manikantakoushik-1/StockSense/actions/workflows/ci.yml) and badge show the current status; the linked run is a fixed record of the tested commit. See [release verification](docs/RELEASE_VERIFICATION.md) for historical measurements and remaining checks.

## Demo datasets

| File | Purpose |
|---|---|
| `sample_retail_upload.csv` | Import validation, basic analytics and inventory |
| `sample_marketing_baskets.csv` | Multi-product association analysis |
| `sample_business_insights.csv` | 450 rows, 270 baskets, five SKUs, 90 days; all modules |
| `sample_scale_retail.csv` | 16,730 lines, 8,702 baskets, 12 SKUs, 180 days; scale demonstration |

Reproduce the larger synthetic file under a new filename: `python scripts/generate_demo_data.py --output generated_retail.csv`. The generated CSV passed ingestion validation (zero rejected rows). It is not real business data or a measured load-test result.

## Source structure

```text
backend/app/              FastAPI routers, ORM, schemas, services, security, worker
backend/alembic/          Database revisions 0001–0003
backend/tests/            Automated backend checks
frontend/src/features/    Analytics, forecasting, inventory, marketing, insights
frontend/nginx/           Reverse proxy and security headers
compose.release.yml       Full local release stack
docker-compose.yml        Development DB and Redis only
scripts/                  HTTP smoke, latency sample, browser acceptance
.github/workflows/        CI verification
docs/                     Architecture, technical report and demonstration guide
```

## Application Screenshots

All screenshots use synthetic retail data from the locally deployed StockSense 1.0 application. The featured Business Insights screenshot is shown above.

### Sales Analytics

![Sales analytics dashboard presenting revenue, units, profit, average order value, product rankings, and period comparisons](docs/screenshots/sales-analytics.png)

### Demand Forecasting

![Demand forecasting workspace displaying 7, 14, and 30-day product forecasts, historical observations, and model results](docs/screenshots/demand-forecasting.png)

### Inventory Intelligence

![Inventory intelligence dashboard showing current stock, replenishment policies, safety stock, reorder points, and stock activity](docs/screenshots/inventory.png)

### Marketing & Product Growth

![Marketing and product growth dashboard comparing performance and discount scenarios while reviewing product association insights](docs/screenshots/marketing.png)

<details>
<summary>Additional application screenshots</summary>

### Data Management

![Data management workspace for mapping CSV columns, validating rows, reviewing previews, and identifying duplicate datasets](docs/screenshots/data-management.png)

### Authentication

![StockSense login screen displaying the account sign-in form within the application](docs/screenshots/login.png)

### Account & Security

![Account and security settings showing session management and account controls within StockSense](docs/screenshots/account-security.png)

### Automated CI Verification

![Automated CI verification dashboard displaying build, test, and container-stack status for the StockSense workflow](docs/screenshots/ci-verification.png)

</details>

## Limitations

Forecasts are product-level estimates from observed historical sales, not guaranteed demand. Zero-filled days may be missing data rather than genuine zero sales. Discounts are fixed-volume scenarios, not price-elasticity predictions. Replenishment assumes a normal-demand approximation; product associations are descriptive, not causal. The recommendation engine uses explicit thresholds, not a trained decision policy. Business insights still run selected forecasts synchronously. Production Internet deployment requires HTTPS, monitoring, backup/restore testing, resource and security hardening, and real workload benchmarking. No supplier or POS integration, cloud account, or external website is configured.

## Documentation

[Module 2](MODULE_2_GUIDE.md) · [Module 3](MODULE_3_GUIDE.md) · [Module 4](MODULE_4_GUIDE.md) · [Module 5](MODULE_5_GUIDE.md) · [Module 6](MODULE_6_GUIDE.md) · [Module 7](MODULE_7_GUIDE.md) · [Module 8](MODULE_8_GUIDE.md) · [Demo guide](docs/DEMO_GUIDE.md)

## Release notes

This source includes both post-Module-8 fixes: safe database URL construction for special-character passwords and platform-independent legacy CSV path handling. Earlier module guides record historical development checkpoints; the current README and verification report take precedence for final results.
