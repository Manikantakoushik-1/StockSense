# Public interactive StockSense demo

Live: https://manikantakoushik-1.github.io/Portfolio/stocksense/

The static demo is a separate, read-only interview surface, not the FastAPI deployment. The source application and Docker release remain unchanged. Sales measures derive from `scripts/generate_demo_data.py` with seed 42, 180 days ending 2026-10-29, 45 average orders/day and native INR prices. Revenue and gross profit use integer paise, orders are distinct transaction IDs, and date filtering reconciles product and daily totals. All 12 forecasts are produced by the original `generate_product_forecast` function, using scikit-learn 1.8.0 in the generation environment. They are precomputed, with 80/20 chronological one-step holdout evaluation and 30-day recursive prediction; display can select the first 7/14/30 days. Inventory planner applies the same periodic-review formula as the backend using the sample's last observed stock and demand statistics; no changes are persisted. Missing dates are zero-filled within the source model's observed range. Synthetic data is not observed business performance. No guarantee of accuracy or live infrastructure scale.

## Reproduce

Install backend requirements. From the repository root run `python demo/build_snapshot.py`; outputs `demo/snapshot.json`. Run `node --test demo/test.mjs`. Serve with `python -m http.server 8000 --directory demo`. The portfolio's GitHub Pages copy includes exactly the five public assets (index, stylesheet, app, core, snapshot).
