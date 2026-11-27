import hashlib
import json
import logging
import sklearn
from functools import lru_cache
from fastapi.encoders import jsonable_encoder
from app.core.config import settings
from app.schemas.forecasting import ForecastResponse
from app.services.forecasting import get_product_observations, generate_product_forecast

log = logging.getLogger(__name__)
CACHE_VERSION = 'forecast-v1'
@lru_cache(maxsize=4)
def redis_client(url):
    if not url: return None
    import redis
    return redis.Redis.from_url(url, socket_connect_timeout=1, socket_timeout=1, decode_responses=True)

def cache_key(dataset, product, horizon):
    raw = json.dumps([CACHE_VERSION, sklearn.__version__, dataset.owner_id, dataset.id, dataset.content_sha256, product, horizon], separators=(',', ':'))
    return 'stocksense:forecast:' + hashlib.sha256(raw.encode()).hexdigest()

def get_cached_forecast(db, dataset, product, horizon):
    key = cache_key(dataset, product, horizon)
    client = None
    try:
        client = redis_client(settings.redis_url)
        if client:
            payload = client.get(key)
            if payload:
                result = ForecastResponse.model_validate_json(payload)
                if result.dataset_id == dataset.id and result.product == product and result.horizon_days == horizon:
                    return result.model_dump(mode='json')
    except Exception:
        log.warning('Forecast cache unavailable; proceeding without cached result.')
        client = None
    observations = get_product_observations(db, dataset.id, product)
    if not observations: raise LookupError('Product not found in this dataset.')
    result = ForecastResponse.model_validate({'dataset_id':dataset.id, **generate_product_forecast(observations, product, horizon_days=horizon)})
    payload = result.model_dump_json()
    if client:
        try: client.setex(key, max(1, min(settings.forecast_cache_ttl_seconds, 86400)), payload)
        except Exception: log.warning('Forecast cache write unavailable.')
    return jsonable_encoder(result)
