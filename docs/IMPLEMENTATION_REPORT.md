# StockSense — Smart Retail Analytics & Product Growth System

## Final technical implementation report | Release 1.0

This is an updated technical report based on the implemented source through Module 8. It is a standalone replacement/supplement for implementation and testing chapters, not a revision of the original college-formatted document. Student names, institution details, approval statements and verified live deployment results should be supplied separately.

## Abstract

Retail businesses collect transaction data but may lack integrated tools to analyze performance, forecast demand, manage stock and evaluate promotion decisions. StockSense implements an authenticated full-stack retail intelligence application that validates CSV inputs, stores records in PostgreSQL, calculates sales metrics and product growth, and forecasts daily product demand with Random Forest Regression. It estimates inventory replenishment requirements from historical demand and policy assumptions, records stock movement history, calculates market-basket associations and combines cross-module signals into explainable recommendations. The system uses React and TypeScript, FastAPI, SQLAlchemy, Alembic, scikit-learn, PostgreSQL and Redis. A persistent background worker executes standalone forecast jobs; a containerized release configuration and automated CI checks support reproducible verification. Results are decision-support estimates, not autonomous actions or proof of commercial effectiveness.

## 1. Problem statement and objectives

Retail transaction exports are often separated from stock records and business analysis. Manual interpretation can delay identifying declining sales, replenishment needs and pricing trade-offs. The objectives are to validate heterogeneous retail CSV files; store clean sales and current stock independently; calculate consistent KPIs; evaluate demand forecasts against a simple baseline; explain actionable inventory and marketing signals; isolate accounts and their data; and provide a deployable, testable release.

## 2. Requirements and scope

Required input columns: Date, Product, Quantity and Unit Price. Optional columns include Transaction ID, Product ID, Category, Unit Cost and Current Stock. Missing costs prevent complete gross-profit calculations; absent transaction identifiers limit basket analysis. Data uploads are capped at 20 MB by the application. Users upload, view and delete their own datasets, inspect forecasts and stock, update stock policies, and export business findings. Administrators can provision members but cannot bypass ownership checks. The current application is single-host and uses synthetic demonstration datasets; POS/supplier integrations, payments, public SaaS deployment and causal promotion modeling are outside the implemented scope.

## 3. Architecture and implementation

The system is a modular monolith with a React/TypeScript frontend communicating through versioned REST APIs with FastAPI. SQLAlchemy maps entities to PostgreSQL. Pydantic defines request and response structures. Alembic revisions 0001–0003 manage schema evolution. Raw files are preserved on a mounted upload directory while normalized sales and operational stock are separate database tables. See ARCHITECTURE.md for deployment and entity-relationship diagrams.

| Module | Implementation |
|---|---|
| 1. Data foundation | Pandas parsing, recognized column aliases, required-field validation, rejected-row accounting, SHA-256 hashing, transactional bulk insert |
| 2. Sales analytics | SQL filtering and aggregation for revenue, units, orders, AOV, margin, trends, category and product performance |
| 3. Forecasting | Calendar and shifted lag/rolling features, RandomForestRegressor with 200 trees and max depth 8, chronological 80/20 holdout, recursive horizon, MAE/RMSE and seasonal-naive baseline |
| 4. Inventory | Stock snapshot, historical daily demand statistics, safety stock, reorder/target levels, policy controls, transactionally recorded movements |
| 5. Marketing | Equal-window growth thresholds, fixed-volume discount what-if, pairwise support, confidence and lift |
| 6. Business insights | Read-only cross-module aggregation, priority-ranked deterministic rules, evidence, forecast eligibility and model quality checks, report CSV |
| 7. Platform engineering | Argon2id password hashing, signed JWT with revocable sessions, owner-scoped queries, PostgreSQL job queue, Redis forecast caching and fallback |
| 8. Release | Backend and frontend images, Nginx same-origin routing, network separation, health checks, backup-first instructions, CI, HTTP smoke and browser test scripts |

## 4. Data processing and algorithms

CSV ingestion normalizes headings and parses dates and numeric values. Rows with invalid dates, blank products, nonpositive quantities or negative/invalid selling prices are rejected. Invalid optional costs/stock become unavailable. Per-row revenue = quantity × price; valid data and initial stock positions are persisted together. The upload hash identifies identical files within an account, not duplicate transactions across different files.

Revenue = sum(quantity × selling price). Gross profit = sum(quantity × (selling price − unit cost)) where costs are complete. AOV = revenue / distinct identified orders when order data supports it. Equal-length comparisons use (current − previous) / previous × 100 only when a usable baseline exists.

Forecasting aggregates units by calendar day and zero-fills missing dates under an explicit assumption. Calendar features, lagged values and shifted rolling averages are used to avoid target leakage. Training and evaluation follow chronological order. The holdout uses actual historical observations before each evaluated date; it is not a complete recursive multi-step backtest. A seasonal-naive prediction from seven days earlier provides the benchmark. MAE = mean absolute error; RMSE = square root of mean squared error. The final model is refit and produces nonnegative recursive forecasts. Error metrics are not percentages of accuracy.

Inventory uses available stock = on hand − reserved; inventory position = on hand − reserved + on order. Safety stock = z × daily-demand standard deviation × sqrt(lead time). Reorder point = mean demand × lead time + safety stock. Target = mean demand × (lead time + review period) + safety stock; order quantity rounds the positive gap from inventory position upward. This historical-demand approximation does not directly use the Random Forest forecast as input. Stock movement and audit rows are transactionally updated. PostgreSQL row locks reduce concurrent lost-update risks.

Growth compares revenue or units across equal-length windows with a configurable band. Discount simulation uses observed weighted price and cost and assumes unchanged volume; it calculates required volume to maintain baseline gross profit when the discounted margin is positive. Market-basket support = joint baskets / total baskets, confidence(A→B) = joint baskets / baskets with A, lift = confidence / support(B). Only product pairs are mined, not the full Apriori algorithm.

The insights engine combines current recorded stock, recent historical sales and full-history basket associations. It does not treat these scopes as identical. Up to three products receive demand screening, subject to data coverage and holdout checks. Findings use explicit priority rules and evidence; they do not automatically purchase, discount or change inventory.

## 5. Security and deployment

User passwords are hashed with Argon2id. JWT credentials carry user/session identifiers, issuer, audience and expiry, and protected routes check the current session and dataset owner. The frontend keeps the token in memory. The forecast worker claims persistent jobs using PostgreSQL row locks and expiring leases, caches forecast results with dataset/owner/model-specific keys, and can continue without Redis. Business insights remains synchronous. Nginx serves the React bundle and proxies `/api/v1` on the same origin, caps uploads, limits request rates and sets browser security headers. The release does not expose API, DB or Redis ports, and binds only to local loopback. Automatic migration gates startup; readiness checks verify schema connectivity, signing configuration and writable raw storage. Health checks and rotating logs aid diagnosis. Docker/CI definitions do not constitute a public deployment or security certification.

## 6. Test design and results

The backend suite contains 60 passing automated tests in isolated SQLite test sessions at the time of release preparation. Coverage includes data validation, sales analytics, forecast outputs, replenishment, stock movements, marketing, insights, authentication, owner isolation, job execution, cache fallback and storage portability. TypeScript compilation passed. Nginx configuration syntax was validated and an actual local Nginx → FastAPI → separate worker smoke test passed using SQLite, no Redis and a static HTML fixture. It imported a disposable 450-row demo CSV, exercised analytics, inventory policy and movement, marketing, insights, worker forecasting and logout. The 20-request local latency sample measured p50 5.5 ms and p95 9.1 ms (max 26.0 ms); these measurements are not production capacity or a comparison with another system.

| Verification | Evidence status |
|---|---|
| Backend regression tests | 60 passed |
| TypeScript | Compilation passed |
| Nginx configuration | Syntax passed; real local proxy smoke passed |
| Docker image build, Compose startup | Config files authored/static checks passed; run on target |
| PostgreSQL migration and actual Redis | Module 7 user-reported acceptance; final release runtime/CI pending |
| Chromium UI and live load test | Browser test provided; actual release browser run and load/soak testing pending |

The larger seeded synthetic dataset generated for Module 8 has 16,730 transaction lines, 8,702 baskets, 12 SKUs and 180 days; ingestion validation accepted every row. This is not a load test. The 90-day synthetic business dataset has 450 records, 270 baskets and five SKUs and is designed to exercise stockout, decline, forecast and bundle cases. Earlier local sample results included 60 valid rows, two rejected rows, ₹211,320 revenue and ₹93,870 gross profit; these are example data results, not real retailer outcomes. Evaluation must use representative real data and additional time-series backtesting before commercial reliance.

**Post-hotfix update:** The isolated Linux regression suite reached 65 passing tests. The local Windows Docker release built and started successfully, connected to PostgreSQL, and passed the HTTP smoke test. The deployed 20-request sequential latency sample measured p50 38.3 ms, p95 50.7 ms, and maximum 54.5 ms. Final Windows regression output and GitHub-hosted CI results were not supplied. See `RELEASE_VERIFICATION.md` for evidence scope.

## 7. Limitations and future scope

Sales may underestimate latent demand during stockouts, and missing days may not mean zero sales. Forecast accuracy varies with history and product; recursive errors can compound. Replenishment assumes a simplified demand distribution and fixed supplier lead time. Discount analysis does not model elasticity. Associations are not causal; insights thresholds are not learned probabilities. The single-host design needs HTTPS, stronger distributed abuse controls, external monitoring, backups and restore drills, dependency pinning, resource quotas and real load tests before public use. Future extensions include POS APIs, holiday/promotion signals, multi-warehouse stock, rolling-origin evaluation, forecast-aware reorder policies and asynchronous insights jobs.

## 8. Conclusion

StockSense integrates retail data engineering, analytical querying, machine learning, operational inventory and explainable recommendations behind a secured API and interactive frontend. The code through Module 8, including both hotfixes, has been deployed and smoke-tested locally in Docker. Public deployment and full browser/CI acceptance have not been independently verified. The project demonstrates a complete data-to-decision workflow while clearly separating measured results from business assumptions.

## References and implementation resources

- Project source: `backend/app/services/`, `backend/app/models/`, `frontend/src/features/`, `compose.release.yml`, and `MODULE_2_GUIDE.md` through `MODULE_8_GUIDE.md`.
- FastAPI documentation: https://fastapi.tiangolo.com/
- Scikit-learn RandomForestRegressor API: https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestRegressor.html
- PostgreSQL documentation: https://www.postgresql.org/docs/
- SQLAlchemy documentation: https://docs.sqlalchemy.org/
- Docker Compose documentation: https://docs.docker.com/compose/

These references are technical documentation pointers, not a claim that a new literature survey or external benchmarking was conducted.
