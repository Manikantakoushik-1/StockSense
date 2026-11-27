from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.main import app


def test_sales_analytics_endpoints_return_database_aggregates(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            root = "/api/v1/datasets/dataset-test-001/analytics"
            params = {"start_date": "2026-02-01", "end_date": "2026-02-02"}

            overview = client.get(f"{root}/overview", params=params)
            assert overview.status_code == 200
            assert overview.json()["revenue"]["current"] == 500.0
            assert overview.json()["gross_profit"]["current"] == 260.0

            trends = client.get(f"{root}/trends", params={**params, "granularity": "daily"})
            assert trends.status_code == 200
            assert len(trends.json()["points"]) == 2

            categories = client.get(f"{root}/categories", params=params)
            assert categories.status_code == 200
            assert categories.json()["total_revenue"] == 500.0

            products = client.get(f"{root}/products", params={**params, "sort_by": "revenue"})
            assert products.status_code == 200
            assert products.json()["items"][0]["product"] == "Wireless Mouse"
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_sales_analytics_rejects_invalid_date_range(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            response = client.get(
                "/api/v1/datasets/dataset-test-001/analytics/overview",
                params={"start_date": "2026-02-02", "end_date": "2026-02-01"},
            )
            assert response.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
