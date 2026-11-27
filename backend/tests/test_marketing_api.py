from datetime import date
from fastapi.testclient import TestClient

from app.api.deps import get_db
from app.main import app
from app.models import Dataset, SalesRecord


def test_marketing_api_endpoints(db_session):
    dataset = db_session.get(Dataset, "dataset-test-001")
    db_session.add_all([
        SalesRecord(
            dataset_id=dataset.id, source_row_number=10,
            transaction_date=date(2026, 2, 2), transaction_id="BASKET-1",
            product_id="P-1", product="Wireless Mouse", category="Accessories",
            quantity=1, unit_price=100, unit_cost=40, current_stock=20, revenue=100,
        ),
        SalesRecord(
            dataset_id=dataset.id, source_row_number=11,
            transaction_date=date(2026, 2, 2), transaction_id="BASKET-1",
            product_id="P-2", product="USB Hub", category="Electronics",
            quantity=1, unit_price=200, unit_cost=120, current_stock=12, revenue=200,
        ),
    ])
    db_session.commit()

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            root = "/api/v1/datasets/dataset-test-001/marketing"
            filters = client.get(f"{root}/filters")
            assert filters.status_code == 200
            assert len(filters.json()["products"]) == 2

            growth = client.get(
                f"{root}/growth",
                params={
                    "start_date": "2026-02-01",
                    "end_date": "2026-02-02",
                    "metric": "revenue",
                },
            )
            assert growth.status_code == 200
            assert growth.json()["overall_change_pct"] == 166.67

            discount = client.post(
                f"{root}/discount-simulation",
                json={
                    "product_key": "P-1",
                    "discount_pct": 20,
                    "start_date": "2026-01-30",
                    "end_date": "2026-02-02",
                },
            )
            assert discount.status_code == 200
            assert discount.json()["required_volume_uplift_pct"] == 50.0

            associations = client.get(
                f"{root}/associations",
                params={"min_support_pct": 1, "min_confidence_pct": 1},
            )
            assert associations.status_code == 200
            assert len(associations.json()["pairs"]) == 1
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_marketing_api_validates_dates_and_discount(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            root = "/api/v1/datasets/dataset-test-001/marketing"
            invalid_growth = client.get(
                f"{root}/growth",
                params={"start_date": "2026-02-02", "end_date": "2026-02-01"},
            )
            assert invalid_growth.status_code == 422

            invalid_discount = client.post(
                f"{root}/discount-simulation",
                json={"product_key": "P-1", "discount_pct": 120},
            )
            assert invalid_discount.status_code == 422
    finally:
        app.dependency_overrides.pop(get_db, None)
