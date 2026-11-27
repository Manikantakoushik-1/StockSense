from datetime import datetime
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select, func
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.core.config import settings
from app.core.security import get_current_user
from app.models import ForecastJob, User, SalesRecord
from app.schemas.forecasting import ForecastResponse

router = APIRouter(prefix='/datasets/{dataset_id}/forecast/jobs', tags=['Forecast Jobs'])
class JobCreate(BaseModel):
    product: str = Field(min_length=1, max_length=255)
    horizon_days: int = Field(default=7, ge=1, le=30)
class JobRead(BaseModel):
    id: str
    dataset_id: str
    product: str
    horizon_days: int
    state: str
    created_at: datetime
    finished_at: datetime | None
    result: ForecastResponse | None
    error: str | None

@router.post('', response_model=JobRead, status_code=202)
def submit(dataset_id: str, payload: JobCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    product = payload.product.strip()
    if db.scalar(select(SalesRecord.id).where(SalesRecord.dataset_id == dataset_id, SalesRecord.product == product).limit(1)) is None:
        raise HTTPException(404, 'Product not found in this dataset.')
    # Serialize submissions per owner on PostgreSQL so the queue limit cannot race.
    db.scalar(select(User).where(User.id == user.id).with_for_update())
    active = ('queued','running')
    existing = db.scalar(select(ForecastJob).where(ForecastJob.owner_id == user.id, ForecastJob.dataset_id == dataset_id,
        ForecastJob.product == product, ForecastJob.horizon_days == payload.horizon_days, ForecastJob.state.in_(active)).order_by(ForecastJob.created_at).limit(1))
    if existing: return existing
    count = db.scalar(select(func.count(ForecastJob.id)).where(ForecastJob.owner_id == user.id, ForecastJob.state.in_(active))) or 0
    if count >= max(1, settings.forecast_job_limit): raise HTTPException(429, 'Forecast queue is full. Retry after current jobs finish.')
    job = ForecastJob(id=str(uuid4()), owner_id=user.id, dataset_id=dataset_id, product=product, horizon_days=payload.horizon_days, state='queued', attempts=0)
    db.add(job); db.commit(); db.refresh(job)
    return job

@router.get('/{job_id}', response_model=JobRead)
def poll(dataset_id: str, job_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    job = db.get(ForecastJob, job_id)
    if not job or job.owner_id != user.id or job.dataset_id != dataset_id:
        raise HTTPException(404, 'Forecast job not found.')
    return job
