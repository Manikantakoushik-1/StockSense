"""Generate an offline public snapshot from StockSense's deterministic sample and forecast service.
Run with the backend's requirements installed: python demo/build_snapshot.py
"""
import csv
import json
import sys
import tempfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path
from statistics import mean, stdev

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "scripts"))
from generate_demo_data import generate
from app.services.forecasting import generate_product_forecast


def build():
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "data.csv"
        lines, baskets = generate(path, 180, 45, 42, date(2026, 10, 29))
        rows = list(csv.DictReader(path.open(encoding="utf-8", newline="")))
    days = defaultdict(lambda: [0, 0, 0, set()])
    sku = {}
    series = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
    for row in rows:
        d = row["Date"]
        key = row["Product ID"]
        qty = int(row["Quantity"])
        revenue = round(float(row["Unit Price"]) * 100) * qty
        profit = revenue - round(float(row["Unit Cost"]) * 100) * qty
        a = days[d]
        a[0] += revenue
        a[1] += profit
        a[2] += qty
        a[3].add(row["Transaction ID"])
        b = series[key][d]
        b[0] += revenue
        b[1] += profit
        b[2] += qty
        sku[key] = {"id": key, "name": row["Product"], "category": row["Category"],
                    "stock": int(row["Current Stock"]), "cost": float(row["Unit Cost"])}
    dates = sorted(days)
    products = []
    for key, entry in sorted(sku.items()):
        points = series[key]
        observations = [(date.fromisoformat(d), v[2]) for d, v in sorted(points.items())]
        forecast = generate_product_forecast(observations, entry["name"], 30)
        forecast.pop("computed_at")
        forecast.pop("recent_history")
        first = min(points)
        demand = [points[d][2] for d in dates if d >= first]
        entry.update({"daily": [points[d] for d in dates], "mean": mean(demand),
                      "std": stdev(demand), "forecast": forecast})
        products.append(entry)
    assert len(rows) == lines == 16730 and baskets == 8702
    assert sum(len(days[d][3]) for d in dates) == baskets
    assert len(products) == 12 and len(dates) == 180
    return {"schema": 1, "currency": "INR", "seed": 42, "lines": lines, "baskets": baskets,
            "dates": dates, "daily": [[*days[d][:3], len(days[d][3])] for d in dates],
            "products": products}


if __name__ == "__main__":
    result = build()
    (Path(__file__).resolve().parent / "snapshot.json").write_text(
        json.dumps(result, default=str, separators=(",", ":")) + "\n", encoding="utf-8"
    )
    print(f"Generated {result['lines']:,} lines, {result['baskets']:,} orders, {len(result['products'])} forecasts")
