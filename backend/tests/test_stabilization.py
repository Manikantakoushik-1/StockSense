from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError
from app.api.deps import get_db
from app.core.config import settings
from app.main import app


def test_inventory_policy_cors_preflight():
    with TestClient(app) as client:
        response = client.options('/api/v1/datasets/example/inventory/items/SKU/policy', headers={
            'Origin': settings.cors_origins[0],
            'Access-Control-Request-Method': 'PUT',
            'Access-Control-Request-Headers': 'content-type',
        })
    assert response.status_code == 200
    assert 'PUT' in response.headers['access-control-allow-methods']


def test_database_error_is_service_unavailable():
    def fail_db():
        raise OperationalError('SELECT 1', {}, RuntimeError('private database detail'))
    app.dependency_overrides[get_db] = fail_db
    try:
        with TestClient(app) as client:
            response = client.get('/api/v1/datasets')
        assert response.status_code == 503
        assert 'private database detail' not in response.text
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_sample_basket_upload_and_marketing(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    sample = Path(__file__).resolve().parents[2] / 'sample_marketing_baskets.csv'
    def override_db():
        yield db_session
    app.dependency_overrides[get_db] = override_db
    try:
        with TestClient(app) as client:
            upload = client.post('/api/v1/datasets/upload', files={'file': (sample.name, sample.read_bytes(), 'text/csv')})
            assert upload.status_code == 201, upload.text
            dataset = upload.json()['dataset']
            assert dataset['accepted_rows'] == 120
            root = f"/api/v1/datasets/{dataset['id']}/marketing"
            filters = client.get(root + '/filters').json()
            assert filters['identified_basket_count'] == 60
            pairs = client.get(root + '/associations').json()
            assert len(pairs['pairs']) == 3
            growth = client.get(root + '/growth', params={'start_date':dataset['date_min'],'end_date':dataset['date_max']})
            assert growth.status_code == 200
            discount = client.post(root + '/discount-simulation',json={'product_key':filters['products'][0]['product_key'],'discount_pct':10})
            assert discount.status_code == 200, discount.text
            assert discount.json()['unit_cost_available']
    finally:
        app.dependency_overrides.pop(get_db, None)
