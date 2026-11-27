from datetime import timedelta
from pathlib import Path
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker
import jwt
import pytest
from app.api.deps import get_db
from app.api.v1.endpoints import auth
from app.core.config import settings
from app.core.security import hasher, utcnow
from app.main import app
from app.models import Dataset, User, AuthSession, ForecastJob
from app.services import forecast_cache
from app.worker import run_one, claim

PASSWORD = 'test-password-123!'
BASE = '/api/v1'
DATA = BASE + '/datasets/dataset-test-001'

@pytest.fixture
def secure_client(db_session, monkeypatch, tmp_path):
    admin = db_session.get(User, 'test-owner')
    admin.password_hash = hasher.hash(PASSWORD)
    db_session.add(User(id='member-id', username='member', password_hash=hasher.hash(PASSWORD), role='member', active=True))
    db_session.commit()
    monkeypatch.setattr(settings, 'upload_dir', str(tmp_path))
    auth._attempts.clear()
    def override(): yield db_session
    app.dependency_overrides[get_db] = override
    try:
        with TestClient(app) as c: yield c
    finally:
        app.dependency_overrides.pop(get_db, None)
        auth._attempts.clear()


def login(c, name='legacy-test'):
    response = c.post(BASE+'/auth/login', json={'username':name,'password':PASSWORD})
    assert response.status_code == 200, response.text
    token = response.json()['access_token']
    assert 'password' not in response.json()['user']
    return {'Authorization':'Bearer '+token}


def test_authentication_and_revocation(secure_client, db_session):
    c=secure_client
    assert c.get(BASE+'/health/live').status_code == 200
    assert c.get(BASE+'/datasets').status_code == 401
    assert c.post(BASE+'/auth/login',json={'username':'legacy-test','password':'incorrect'}).status_code == 401
    assert c.post(BASE+'/auth/login',json={'username':'does-not-exist','password':'incorrect'}).status_code == 401
    h=login(c)
    assert c.get(BASE+'/auth/me', headers=h).json()['role']=='admin'
    assert c.get(BASE+'/datasets', headers=h).status_code==200
    assert c.get(BASE+'/datasets',headers={'Authorization':'Bearer invalid'}).status_code==401
    token=h['Authorization'].split(' ')[1]
    claims=jwt.decode(token, settings.jwt_secret, algorithms=['HS256'], audience='stocksense-api', issuer='stocksense')
    expired=jwt.encode({**claims,'exp':utcnow()-timedelta(seconds=1)},settings.jwt_secret,algorithm='HS256')
    assert c.get(BASE+'/datasets',headers={'Authorization':'Bearer '+expired}).status_code==401
    wrong=jwt.encode(claims,'bad-secret-'*4,algorithm='HS256')
    assert c.get(BASE+'/datasets',headers={'Authorization':'Bearer '+wrong}).status_code==401
    assert c.post(BASE+'/auth/logout',headers=h).status_code==204
    assert db_session.get(AuthSession,claims['jti']) is None
    assert c.get(BASE+'/datasets',headers=h).status_code==401


def test_all_scoped_routes_reject_other_owner(secure_client):
    c=secure_client; admin=login(c); member=login(c,'member')
    assert len(c.get(BASE+'/datasets',headers=admin).json())==1
    assert c.get(BASE+'/datasets',headers=member).json()==[]
    paths=['','/preview','/analytics/overview','/analytics/products','/forecast/products','/forecast?product=Wireless%20Mouse','/inventory/overview','/inventory/items','/marketing/filters','/marketing/growth','/marketing/associations','/insights?include_forecasts=false','/forecast/jobs/fake']
    for suffix in paths:
        r=c.get(DATA+suffix,headers=member)
        assert r.status_code==404,(suffix,r.status_code,r.text)
        assert c.get(DATA+suffix).status_code==401,suffix
    assert c.put(DATA+'/inventory/items/P-1/policy',headers=member,json={'lead_time_days':7,'service_level':0.95,'review_period_days':7}).status_code==404
    assert c.post(DATA+'/inventory/items/P-1/movements',headers=member,json={'movement_type':'receipt','quantity':1,'reason':'test'}).status_code==404
    assert c.post(DATA+'/marketing/discount-simulation',headers=member,json={'product_key':'P-1','discount_pct':10}).status_code==404
    assert c.post(DATA+'/forecast/jobs',headers=member,json={'product':'Wireless Mouse'}).status_code==404
    assert c.delete(DATA,headers=member).status_code==404
    assert c.get(DATA,headers=admin).status_code==200


def test_roles_and_duplicate_scope(secure_client, db_session):
    c=secure_client; admin=login(c); member=login(c,'member')
    new={'username':'new-member','password':PASSWORD}
    assert c.post(BASE+'/auth/users',headers=member,json=new).status_code==403
    assert c.post(BASE+'/auth/users',headers=admin,json=new).status_code==201
    assert c.post(BASE+'/auth/users',headers=admin,json=new).status_code==409
    stored=db_session.scalar(select(User).where(User.username=='new-member'))
    assert stored.role=='member' and stored.password_hash != PASSWORD and hasher.verify(stored.password_hash,PASSWORD)
    csv=b'Date,Product,Quantity,Unit Price\n2026-01-01,Test Mouse,2,50\n'
    def upload(h): return c.post(BASE+'/datasets/upload',headers=h,files={'file':('test.csv',csv,'text/csv')})
    a=upload(admin); b=upload(member); again=upload(admin)
    assert a.status_code==201 and b.status_code==201 and again.status_code==201
    assert a.json()['dataset']['id'] != b.json()['dataset']['id']
    assert again.json()['duplicate'] and again.json()['dataset']['id']==a.json()['dataset']['id']
    assert c.get(BASE+'/datasets/'+b.json()['dataset']['id'],headers=admin).status_code==404


def test_unassigned_legacy_not_visible(secure_client, db_session):
    c=secure_client; h=login(c)
    d=db_session.get(Dataset,'dataset-test-001'); d.owner_id=None; db_session.commit()
    assert c.get(BASE+'/datasets',headers=h).json()==[]
    assert c.get(DATA,headers=h).status_code==404
    d.owner_id='test-owner';db_session.commit()
    assert c.get(DATA,headers=h).status_code==200


def test_real_background_forecast_and_cache(secure_client, db_session, monkeypatch):
    c=secure_client; h=login(c); member=login(c,'member')
    # Exercise real upload, real ML, queue persistence and cache hit.
    sample=Path(__file__).resolve().parents[2]/'sample_business_insights.csv'
    up=c.post(BASE+'/datasets/upload',headers=h,files={'file':(sample.name,sample.read_bytes(),'text/csv')})
    assert up.status_code==201, up.text
    dataset_id=up.json()['dataset']['id']; path=f'{BASE}/datasets/{dataset_id}/forecast'
    body={'product':'Webcam','horizon_days':7}
    r=c.post(path+'/jobs',headers=h,json=body)
    assert r.status_code==202,r.text
    j=r.json(); assert j['state']=='queued'
    assert c.post(path+'/jobs',headers=h,json=body).json()['id']==j['id']
    assert c.get(path+'/jobs/'+j['id'],headers=member).status_code==404
    class FakeRedis:
        def __init__(self): self.entries={}
        def get(self,key): return self.entries.get(key)
        def setex(self,key,ttl,value): assert ttl>0; self.entries[key]=value
    cache=FakeRedis(); monkeypatch.setattr(forecast_cache,'redis_client',lambda _:cache)
    factory=sessionmaker(bind=db_session.get_bind(),expire_on_commit=False)
    assert run_one(factory)
    db_session.expire_all()
    done=c.get(path+'/jobs/'+j['id'],headers=h).json()
    assert done['state']=='completed',done
    assert len(done['result']['future'])==7 and len(cache.entries)==1
    def no_training(*args,**kwargs): raise AssertionError('Cache hit must not retrain')
    monkeypatch.setattr(forecast_cache,'generate_product_forecast',no_training)
    synced=c.get(path,headers=h,params=body)
    assert synced.status_code==200,synced.text
    assert synced.json()==done['result']
    # Owner-scoped cache keys and horizon isolation.
    d=db_session.get(Dataset,dataset_id)
    key=forecast_cache.cache_key(d,'Webcam',7)
    assert key!=forecast_cache.cache_key(d,'Webcam',14)
    d.owner_id='member-id'; assert key!=forecast_cache.cache_key(d,'Webcam',7); db_session.rollback()


def test_job_failure_queue_limit_and_lease_recovery(secure_client, db_session, monkeypatch):
    c=secure_client; h=login(c); monkeypatch.setattr(settings,'forecast_job_limit',1)
    body={'product':'Wireless Mouse','horizon_days':7}
    path=DATA+'/forecast/jobs'
    j=c.post(path,headers=h,json=body).json()
    assert c.post(path,headers=h,json={**body,'horizon_days':14}).status_code==429
    assert c.post(path,headers=h,json={'product':'No such product'}).status_code==404
    claimed=claim(db_session); assert claimed[0]==j['id']
    row=db_session.get(ForecastJob,j['id']); row.lease_until=utcnow()-timedelta(minutes=1); db_session.commit()
    factory=sessionmaker(bind=db_session.get_bind(),expire_on_commit=False)
    assert run_one(factory)
    db_session.expire_all()
    job=c.get(path+'/'+j['id'],headers=h).json()
    assert job['state']=='failed' and job['error']
    assert db_session.get(ForecastJob,j['id']).attempts==2
    assert c.post(path,headers=h,json={**body,'horizon_days':14}).status_code==202


def test_cache_failure_falls_back(secure_client, db_session, monkeypatch):
    c=secure_client; h=login(c)
    def unavailable(*args): raise ConnectionError('redis unavailable')
    monkeypatch.setattr(forecast_cache,'redis_client',unavailable)
    # The error must come from forecasting history checks, not Redis.
    r=c.get(DATA+'/forecast',headers=h,params={'product':'Wireless Mouse','horizon_days':7})
    assert r.status_code==422,r.text
    assert 'redis' not in r.text.lower()


def test_security_headers_and_throttle(secure_client, monkeypatch):
    c=secure_client
    r=c.get(BASE+'/health/live'); assert r.headers['cache-control']=='no-store' and r.headers['x-request-id']
    # Avoid repeated expensive hashes in the throttle unit exercise.
    monkeypatch.setattr(auth,'verify_password',lambda *a:False)
    for _ in range(15): assert c.post(BASE+'/auth/login',json={'username':'invalid','password':'invalid'}).status_code==401
    assert c.post(BASE+'/auth/login',json={'username':'invalid','password':'invalid'}).status_code==429


def test_dataset_delete_cascades_jobs_and_blocks_access(secure_client, db_session):
    c=secure_client; h=login(c)
    j=c.post(DATA+'/forecast/jobs',headers=h,json={'product':'Wireless Mouse'}).json()
    assert c.delete(DATA,headers=h).status_code==204
    db_session.expire_all()
    assert db_session.get(ForecastJob,j['id']) is None
    assert c.get(DATA+'/forecast/jobs/'+j['id'],headers=h).status_code==404


def test_auth_config_and_validation_do_not_leak_input(secure_client, monkeypatch):
    c=secure_client
    assert c.get(BASE+'/health/ready').status_code==200
    r=c.post(BASE+'/auth/login',json={'username':'x','password':'too-long-'*20})
    assert r.status_code==422 and 'too-long' not in r.text
    monkeypatch.setattr(settings,'jwt_secret','')
    assert c.get(BASE+'/health/ready').status_code==503
    assert c.post(BASE+'/auth/login',json={'username':'legacy-test','password':PASSWORD}).status_code==503
