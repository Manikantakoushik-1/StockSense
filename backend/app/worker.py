"""Durable PostgreSQL job worker. Run separately: python -m app.worker."""
import logging
import time
from datetime import timedelta
from uuid import uuid4
from sqlalchemy import select, update, delete, and_, or_
from app.core.database import SessionLocal
from app.core.security import utcnow
from app.models import Dataset, ForecastJob, User
from app.services.forecast_cache import get_cached_forecast
from app.services.forecasting import ForecastError

log = logging.getLogger('stocksense.worker')
LEASE_MINUTES = 15
MAX_ATTEMPTS = 3

def claim(db):
    now = utcnow()
    db.execute(update(ForecastJob).where(ForecastJob.state == 'running', ForecastJob.lease_until <= now, ForecastJob.attempts >= MAX_ATTEMPTS)
        .values(state='failed', error='Worker retry limit reached.', finished_at=now, lease_id=None, lease_until=None))
    job = db.scalar(select(ForecastJob).where(or_(ForecastJob.state == 'queued', and_(ForecastJob.state == 'running', ForecastJob.lease_until <= now)),
        ForecastJob.attempts < MAX_ATTEMPTS).order_by(ForecastJob.created_at, ForecastJob.id).with_for_update(skip_locked=True).limit(1))
    if not job: db.commit(); return None
    lease = str(uuid4()); job.state='running'; job.attempts += 1; job.lease_id=lease; job.lease_until=now+timedelta(minutes=LEASE_MINUTES)
    job_id = job.id; db.commit(); return job_id, lease

def run_one(session_factory=SessionLocal):
    with session_factory() as db:
        claimed = claim(db)
    if not claimed: return False
    job_id, lease = claimed
    result = None; error = None
    try:
        with session_factory() as db:
            job = db.get(ForecastJob, job_id)
            if not job or job.lease_id != lease: return True
            dataset = db.get(Dataset, job.dataset_id); user = db.get(User, job.owner_id)
            if not dataset or not user or not user.active or dataset.owner_id != job.owner_id:
                raise LookupError('Dataset or owner is unavailable.')
            result = get_cached_forecast(db, dataset, job.product, job.horizon_days)
    except (ForecastError, LookupError) as exc:
        error = str(exc)
    except Exception:
        log.exception('Forecast execution failed for job %s', job_id)
        error = 'Forecast execution failed. Check worker logs and retry.'
    with session_factory() as db:
        db.execute(update(ForecastJob).where(ForecastJob.id == job_id, ForecastJob.lease_id == lease, ForecastJob.state == 'running')
            .values(state='failed' if error else 'completed', result=result, error=error, finished_at=utcnow(), lease_id=None, lease_until=None))
        db.commit()
    return True

def main():
    logging.basicConfig(level=logging.INFO, format='%(asctime)s %(levelname)s %(name)s %(message)s')
    log.info('Forecast worker started; polling PostgreSQL.')
    last_cleanup = 0.0
    while True:
        try:
            if time.monotonic() - last_cleanup > 60:
                with SessionLocal() as db:
                    db.execute(delete(ForecastJob).where(ForecastJob.finished_at < utcnow()-timedelta(days=1))); db.commit()
                last_cleanup = time.monotonic()
            if not run_one(): time.sleep(1)
        except KeyboardInterrupt: break
        except Exception:
            log.exception('Worker database operation failed; retrying.'); time.sleep(5)

if __name__ == '__main__': main()
