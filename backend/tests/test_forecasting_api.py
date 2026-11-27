from datetime import date, timedelta

from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.main import app
from app.models import SalesRecord


def _add_forecast_history(db_session):
    start = date(2025, 10, 1)
    rows = []
    for index in range(130):
        current_date = start + timedelta(days=index)
        quantity = float((index % 5) + 1)
        rows.append(SalesRecord(
            dataset_id="dataset-test-001",
            source_row_number=100 + index,
            transaction_date=current_date,
            transaction_id=f"FC-{index}",
            product_id="FC-PROD-1",
            product="Forecast Mouse",
            category="Accessories",
            quantity=quantity,
            unit_price=100.0,
            unit_cost=60.0,
            current_stock=30.0,
            revenue=quantity * 100.0,
        ))
    db_session.add_all(rows)
    db_session.commit()


def test_forecast_products_and_forecast_api(db_session):
    _add_forecast_history(db_session)

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            base = "/api/v1/datasets/dataset-test-001/forecast"
            products = client.get(f"{base}/products")
            assert products.status_code == 200
            product = next(
                item for item in products.json()["products"]
                if item["product"] == "Forecast Mouse"
            )
            assert product["eligible"] is True
            assert product["calendar_days"] == 130

            response = client.get(
                base,
                params={"product": "Forecast Mouse", "horizon_days": 7},
            )
            assert response.status_code == 200, response.text
            payload = response.json()
            assert payload["product"] == "Forecast Mouse"
            assert payload["horizon_days"] == 7
            assert len(payload["future"]) == 7
            assert payload["evaluation"]["testing_observations"] >= 6
            assert payload["evaluation"]["model_mae"] >= 0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_forecast_api_returns_not_found_for_unknown_product(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/datasets/dataset-test-001/forecast",
                params={"product": "Does Not Exist", "horizon_days": 7},
            )
            assert response.status_code == 404
    finally:
        app.dependency_overrides.pop(get_db, None)
