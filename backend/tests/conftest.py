"""Use isolated SQLite for tests; production/dev configuration remains PostgreSQL."""
import os

os.environ["DATABASE_URL"] = "sqlite+pysqlite:///:memory:"

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.database import Base
from app.models import Dataset, SalesRecord, InventoryItem, InventoryPolicy, User
from app.core.security import get_current_user
from app.main import app
from app.core.config import settings

TEST_USER = User(id="test-owner", username="legacy-test", password_hash="unused", role="admin", active=True)

@pytest.fixture(autouse=True)
def legacy_test_principal(request, monkeypatch):
    monkeypatch.setattr(settings, "jwt_secret", "test-only-secret-" * 4)
    monkeypatch.setattr(settings, "redis_url", "")
    if request.module.__name__.endswith("test_platform"):
        yield
        return
    app.dependency_overrides[get_current_user] = lambda: TEST_USER
    try: yield
    finally: app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def db_session():
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    @event.listens_for(engine, "connect")
    def enable_fk(connection, _):
        connection.execute("PRAGMA foreign_keys=ON")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(User(id=TEST_USER.id, username=TEST_USER.username, password_hash=TEST_USER.password_hash, role=TEST_USER.role, active=True))
        session.flush()
        dataset = Dataset(
            owner_id=TEST_USER.id,
            id="dataset-test-001",
            name="Analytics Test Dataset",
            original_filename="analytics_test.csv",
            storage_path="/tmp/analytics_test.csv",
            content_sha256="a" * 64,
            status="ready",
            rows_received=4,
            accepted_rows=4,
            rejected_rows=0,
            columns=["Date", "Product", "Quantity", "Unit Price", "Unit Cost", "Current Stock", "Category", "Transaction ID"],
            quality_report={},
            date_min=__import__("datetime").date(2026, 2, 1),
            date_max=__import__("datetime").date(2026, 2, 2),
        )
        session.add(dataset)
        session.flush()
        rows = [
            # Previous comparable window: Jan 30–31 (2 days)
            SalesRecord(dataset_id=dataset.id, source_row_number=2, transaction_date=__import__("datetime").date(2026, 1, 30), transaction_id="OLD-1", product_id="P-1", product="Wireless Mouse", category="Accessories", quantity=1, unit_price=100, unit_cost=40, current_stock=20, revenue=100),
            SalesRecord(dataset_id=dataset.id, source_row_number=3, transaction_date=__import__("datetime").date(2026, 1, 31), transaction_id="OLD-2", product_id="P-2", product="USB Hub", category="Electronics", quantity=2, unit_price=100, unit_cost=40, current_stock=12, revenue=200),
            # Current window: Feb 1–2
            SalesRecord(dataset_id=dataset.id, source_row_number=4, transaction_date=__import__("datetime").date(2026, 2, 1), transaction_id="NEW-1", product_id="P-1", product="Wireless Mouse", category="Accessories", quantity=3, unit_price=100, unit_cost=40, current_stock=20, revenue=300),
            SalesRecord(dataset_id=dataset.id, source_row_number=5, transaction_date=__import__("datetime").date(2026, 2, 2), transaction_id="NEW-2", product_id="P-2", product="USB Hub", category="Electronics", quantity=1, unit_price=200, unit_cost=120, current_stock=12, revenue=200),
        ]
        session.add_all(rows)
        session.add_all([
            InventoryItem(dataset_id="dataset-test-001", product_key="P-1", product="Wireless Mouse", category="Accessories", on_hand_quantity=20.0, reserved_quantity=0.0, on_order_quantity=0.0, unit_cost=40.0, source="imported"),
            InventoryItem(dataset_id="dataset-test-001", product_key="P-2", product="USB Hub", category="Electronics", on_hand_quantity=12.0, reserved_quantity=0.0, on_order_quantity=0.0, unit_cost=40.0, source="imported"),
            InventoryPolicy(dataset_id="dataset-test-001", product_key="P-1", lead_time_days=7, service_level=0.95, review_period_days=7),
            InventoryPolicy(dataset_id="dataset-test-001", product_key="P-2", lead_time_days=7, service_level=0.95, review_period_days=7),
        ])
        session.commit()
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()
