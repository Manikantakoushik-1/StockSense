from fastapi.testclient import TestClient
from app.api.deps import get_db
from app.main import app
from app.models import InventoryItem


def test_inventory_overview_items_policy_and_movements(db_session):
    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            base = "/api/v1/datasets/dataset-test-001/inventory"
            overview = client.get(f"{base}/overview")
            assert overview.status_code == 200, overview.text
            overview_data = overview.json()
            assert overview_data["summary"]["sku_count"] == 2
            assert overview_data["summary"]["stock_value"] == 1280.0

            items = client.get(f"{base}/items")
            assert items.status_code == 200, items.text
            assert items.json()["total"] == 2
            mouse = next(row for row in items.json()["items"] if row["product_key"] == "P-1")
            assert mouse["on_hand_quantity"] == 20.0
            assert mouse["policy"]["lead_time_days"] == 7

            policy = client.put(
                f"{base}/items/P-1/policy",
                json={"lead_time_days": 12, "service_level": 0.99, "review_period_days": 10},
            )
            assert policy.status_code == 200, policy.text
            assert policy.json()["service_level"] == 0.99

            receipt = client.post(
                f"{base}/items/P-1/movements",
                json={"movement_type": "receipt", "quantity": 5, "reason": "Supplier delivery received"},
            )
            assert receipt.status_code == 201, receipt.text
            assert receipt.json()["quantity_after"] == 25.0

            issue = client.post(
                f"{base}/items/P-1/movements",
                json={"movement_type": "issue", "quantity": 2, "reason": "Damaged stock write-off"},
            )
            assert issue.status_code == 201, issue.text
            assert issue.json()["quantity_after"] == 23.0

            count_adjustment = client.post(
                f"{base}/items/P-1/movements",
                json={"movement_type": "count_adjustment", "quantity": 18, "reason": "Cycle count reconciliation"},
            )
            assert count_adjustment.status_code == 201, count_adjustment.text
            assert count_adjustment.json()["quantity_after"] == 18.0

            history = client.get(f"{base}/items/P-1/movements")
            assert history.status_code == 200
            assert len(history.json()["movements"]) == 3

            refreshed = client.get(f"{base}/items", params={"search": "Mouse"})
            assert refreshed.status_code == 200
            assert refreshed.json()["items"][0]["on_hand_quantity"] == 18.0
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_inventory_movement_cannot_issue_reserved_stock(db_session):
    def override_db():
        yield db_session

    item = db_session.query(InventoryItem).filter_by(product_key="P-1").one()
    item.reserved_quantity = 18.0
    db_session.commit()
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/datasets/dataset-test-001/inventory/items/P-1/movements",
                json={"movement_type": "issue", "quantity": 3, "reason": "Test issue"},
            )
            assert response.status_code == 409
            assert "unreserved" in response.json()["detail"]
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_new_csv_import_creates_inventory_positions_and_default_policies(db_session, tmp_path, monkeypatch):
    from app.core.config import settings
    monkeypatch.setattr(settings, "upload_dir", str(tmp_path / "uploads"))

    def override_db():
        yield db_session

    app.dependency_overrides[get_db] = override_db
    csv_content = (
        "Date,Product ID,Product,Category,Quantity,Unit Price,Unit Cost,Current Stock\n"
        "2026-01-01,SKU-NEW,New Mouse,Accessories,2,100,60,15\n"
        "2026-01-02,SKU-NEW,New Mouse,Accessories,1,100,60,12\n"
        "2026-01-02,SKU-HUB,New Hub,Electronics,1,200,120,8\n"
    )
    try:
        with TestClient(app) as client:
            response = client.post(
                "/api/v1/datasets/upload",
                files={"file": ("inventory_seed.csv", csv_content, "text/csv")},
            )
            assert response.status_code == 201, response.text
            dataset_id = response.json()["dataset"]["id"]
            overview = client.get(f"/api/v1/datasets/{dataset_id}/inventory/overview")
            assert overview.status_code == 200, overview.text
            assert overview.json()["summary"]["sku_count"] == 2

            items = client.get(f"/api/v1/datasets/{dataset_id}/inventory/items")
            assert items.status_code == 200
            mouse = next(row for row in items.json()["items"] if row["product_key"] == "SKU-NEW")
            assert mouse["on_hand_quantity"] == 12.0
            assert mouse["policy"]["lead_time_days"] == 7
    finally:
        app.dependency_overrides.pop(get_db, None)
