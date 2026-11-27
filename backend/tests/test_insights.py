from datetime import date, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import select
from app.api.deps import get_db
from app.core.config import settings
from app.main import app
from app.models import Dataset, InventoryItem, SalesRecord
from app.services.insights import build_insights
from app.services import insights


def fixture_dataset(db):
    dataset = db.get(Dataset, 'dataset-test-001')
    # Shared fixture metadata excludes the earlier two rows; align it to real uploaded dataset semantics.
    dataset.date_min = date(2026, 1, 30)
    db.flush()
    return dataset


def test_insights_cross_module_kpis_and_period(db_session):
    report = build_insights(db_session, fixture_dataset(db_session), include_forecasts=False)
    assert report['window_days'] == 2
    assert report['comparison_available'] is True
    assert report['sales']['revenue']['current'] == 500
    assert report['sales']['revenue']['previous'] == 300
    assert report['sales']['revenue']['change_pct'] == 66.67
    assert report['forecasts'] == []
    assert report['inventory']['sku_count'] == 2
    assert report['products'][0]['product_key'] == 'P-1'
    assert report['products'][0]['revenue_share_pct'] == 60
    assert sum(report['counts'].values()) == len(report['recommendations'])
    assert all(r['evidence'] and r['action'] and r['reason'] for r in report['recommendations'])
    assert len({r['id'] for r in report['recommendations']}) == len(report['recommendations'])


def test_inventory_alert_is_prioritized_without_writing_stock(db_session):
    item = db_session.scalar(select(InventoryItem).where(InventoryItem.product_key == 'P-1'))
    item.on_hand_quantity = 0
    db_session.commit()
    report = build_insights(db_session, fixture_dataset(db_session), include_forecasts=False)
    assert report['recommendations'][0]['priority'] == 'High'
    assert any(r['area'] == 'Inventory' and r['product_key'] == 'P-1' and r['priority'] == 'High' for r in report['recommendations'])
    assert item.on_hand_quantity == 0
    assert report['inventory']['out_of_stock_count'] == 1


def test_missing_comparison_suppresses_growth_and_false_decline(db_session):
    dataset = fixture_dataset(db_session)
    dataset.date_min = dataset.date_max
    db_session.commit()
    report = build_insights(db_session, dataset, include_forecasts=False)
    assert report['comparison_available'] is False
    assert report['sales']['revenue']['previous'] is None
    assert all(p['growth_pct'] is None for p in report['products'])
    assert not any('declin' in r['title'].lower() for r in report['recommendations'])


def test_missing_cost_and_insufficient_forecast_history(db_session):
    dataset = fixture_dataset(db_session)
    dataset.columns = [c for c in dataset.columns if c != 'Unit Cost']
    db_session.commit()
    report = build_insights(db_session, dataset)
    assert report['sales']['gross_profit'] is None
    assert any(r['title'] == 'Complete unit-cost data' for r in report['recommendations'])
    assert len(report['forecasts']) == 2
    assert all(f['status'] == 'Unavailable' for f in report['forecasts'])


def test_forecast_shortfall_gates_on_dates_and_baseline(db_session, monkeypatch):
    dataset = fixture_dataset(db_session)
    item = db_session.scalar(select(InventoryItem).where(InventoryItem.product_key == 'P-1'))
    item.on_hand_quantity = 1
    db_session.commit()
    monkeypatch.setattr(insights, 'get_forecast_products', lambda *a: [{'product': 'Wireless Mouse', 'eligible': True}])
    f = {'future': [{'date': dataset.date_max + timedelta(days=i), 'predicted_demand': 2.0} for i in range(1,8)],
         'coverage': {'last_sale_date': dataset.date_max, 'sales_day_coverage_pct': 90},
         'evaluation': {'model_mae': 0.8, 'baseline_mae': 1.0, 'model_beats_baseline': True}, 'warnings': []}
    monkeypatch.setattr(insights, 'generate_product_forecast', lambda *a, **k: f)
    report = build_insights(db_session, dataset)
    assert report['forecasts'][0]['status'] == 'Review risk'
    assert any(r['area'] == 'Forecast' for r in report['recommendations'])
    f['evaluation']['model_beats_baseline'] = False
    report = build_insights(db_session, dataset)
    assert report['forecasts'][0]['status'] == 'Caution'
    assert not any(r['area'] == 'Forecast' for r in report['recommendations'])
    f['evaluation']['model_beats_baseline'] = True
    f['coverage']['last_sale_date'] -= timedelta(days=1)
    assert build_insights(db_session, dataset)['forecasts'][0]['status'] == 'Caution'


def test_duplicate_product_name_suppresses_ambiguous_forecast(db_session, monkeypatch):
    dataset = fixture_dataset(db_session)
    db_session.add(SalesRecord(dataset_id=dataset.id, source_row_number=20, transaction_date=date(2026,2,2), transaction_id='new', product_id='OTHER', product='Wireless Mouse', category='Accessories', quantity=1, unit_price=100, unit_cost=50, revenue=100))
    db_session.commit()
    monkeypatch.setattr(insights, 'get_forecast_products', lambda *a: [{'product': 'Wireless Mouse', 'eligible': True}])
    def unexpected(*a, **k): raise AssertionError('Ambiguous SKU should not train')
    monkeypatch.setattr(insights, 'generate_product_forecast', unexpected)
    report = build_insights(db_session, dataset)
    assert all(f['status'] == 'Unavailable' for f in report['forecasts'])


def test_insights_api_and_real_sample_upload(db_session, tmp_path, monkeypatch):
    fixture_dataset(db_session)
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    sample = Path(__file__).resolve().parents[2] / 'sample_marketing_baskets.csv'
    def override(): yield db_session
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            root = '/api/v1/datasets'
            assert client.get(root + '/nonexistent/insights').status_code == 404
            assert client.get(root + '/dataset-test-001/insights?window_days=0').status_code == 422
            first = client.get(root + '/dataset-test-001/insights?include_forecasts=false').json()
            assert first['sales']['revenue']['current'] == 500
            upload = client.post(root + '/upload', files={'file': (sample.name, sample.read_bytes(), 'text/csv')})
            assert upload.status_code == 201, upload.text
            dataset = upload.json()['dataset']
            response = client.get(root + f'/{dataset["id"]}/insights?window_days=30&include_forecasts=true')
            assert response.status_code == 200, response.text
            report = response.json()
            assert report['dataset_id'] == dataset['id']
            assert len(report['forecasts']) <= 3
            assert report['forecast_enabled'] is True
            assert report['sales']['sales_records'] <= 120
            assert client.get(root + '/dataset-test-001/insights?include_forecasts=false').json()['sales']['revenue']['current'] == 500
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_demo_dataset_exercises_actual_models_discount_and_bundles(db_session, tmp_path, monkeypatch):
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    sample = Path(__file__).resolve().parents[2] / 'sample_business_insights.csv'
    def override(): yield db_session
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as client:
            upload = client.post('/api/v1/datasets/upload', files={'file': (sample.name, sample.read_bytes(), 'text/csv')})
            assert upload.status_code == 201, upload.text
            dataset = upload.json()['dataset']
            assert dataset['accepted_rows'] == 450
            root = f'/api/v1/datasets/{dataset["id"]}/insights'
            report = client.get(root).json()
            assert report['window_days'] == 30
            assert report['inventory']['out_of_stock_count'] == 1
            assert report['recommendations'][0]['priority'] == 'High'
            assert any('promotion' in r['title'] for r in report['recommendations'])
            assert sum('bundle' in r['title'] for r in report['recommendations']) == 2
            assert len(report['forecasts']) == 3
            assert all(f['predicted_units'] is not None for f in report['forecasts'])
            assert report['forecasts'][0]['product'] == 'Webcam'
            assert all(f['coverage_pct'] == 100 for f in report['forecasts'])
            print('DEMO:', report['sales']['revenue'], report['counts'], [(f['product'], f['status'], f['predicted_units']) for f in report['forecasts']])
    finally:
        app.dependency_overrides.pop(get_db, None)
