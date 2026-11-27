# StockSense final demonstration and interview guide

## Demo flow (5–7 minutes)

1. Show the six running/one-shot release services with `docker compose --env-file .env.release -f compose.release.yml ps -a`. Explain that `migrate` exits successfully and the browser accesses Nginx on loopback.
2. Sign in with a demo account. Import `sample_business_insights.csv`: 450 line items, 270 order IDs, 90 days, five products. Show data quality and preview. Do not display passwords, JWT secrets, raw private data or a database backup.
3. Open Sales analytics. Explain revenue, gross profit, AOV using distinct order IDs, equal-length period comparison and SQL aggregation.
4. Open Demand forecasting. Select Wireless Mouse, show MAE/RMSE, seasonal-naive comparison, lag features and 7/14/30-day horizons. Explain job submission and polling. Never call the holdout score percentage accuracy.
5. Open Inventory. Show Webcam out of stock and current stock positions. Use only a demo dataset for a receipt and issue; explain audit trail and row locking. A stock recommendation is not an actual purchase order.
6. Open Product growth. Show a discount scenario at constant volume and market-basket lift. Explain association is not causation.
7. Open Business insights. Use 30 days; show the ranked action center, evidence, cautions and CSV export. Forecast screening is conservative and limited to three products.
8. Demonstrate logout, account isolation with a separate member, automated tests and the CI workflow. Report only tests actually executed; do not describe an unrun GitHub workflow as green.

## Interview answer structure

- Problem: small retailers have fragmented transaction histories and struggle to connect analytics with demand and stock decisions.
- Solution: one authenticated data-to-decision platform, with domain services separated from REST endpoints and presentation.
- Engineering: PostgreSQL relational data, transactional stock movements, SHA-256 import idempotence per owner, persisted forecast job leases, Redis fallback, separate deployable images and CI gates.
- Evaluation: describe 60 passing automated backend tests in isolated SQLite, the synthetic dataset, chronological forecasting evaluation, baseline comparison and real HTTP proxy/worker smoke. After your own deployment/CI checks pass, add that evidence separately.
- Limitations: synthetic data, missing-day assumptions, no causal discount learning, no guarantee of real customer demand, synchronous cross-module forecasts, no public hosting or external security certification.

## Resume-ready summary (adapt to your actual contribution)

StockSense — Retail Intelligence Platform | React, TypeScript, FastAPI, PostgreSQL, Redis, Docker, scikit-learn

- Implemented a modular retail analytics platform spanning validated CSV ingestion, sales KPIs, product growth, inventory replenishment and explainable decision support.
- Integrated Random Forest demand forecasts with temporal features, chronological holdout evaluation and a seasonal-naive baseline; built persistent job execution and owner-scoped Redis caching.
- Added JWT/Argon2id authentication, account-level dataset isolation, transactional inventory audit trails and a Docker/Nginx release configuration; verified 60 backend regression tests in an isolated test environment.

Use these only for work you personally understand and contributed to. Add deployment, browser and CI results only after successful execution. Do not invent user counts, production uptime, latency improvements, commercial adoption or model accuracy.

For an optional scale demonstration, import `sample_scale_retail.csv` (16,730 validated rows, 8,702 baskets, 12 SKUs, 180 days). Its deterministic generator is in `scripts/generate_demo_data.py`. Report measured response times from your own runtime rather than extrapolating them from dataset size.
