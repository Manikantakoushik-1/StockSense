from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text, select
from tempfile import NamedTemporaryFile
from app.core.config import settings
from app.models import User, ForecastJob, Dataset, AuthSession
from app.core.security import secret
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.schemas.dataset import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health/live", response_model=HealthResponse)
def liveness():
    return HealthResponse(status="ok", service="stocksense-api")


@router.get("/health/ready", response_model=HealthResponse)
def readiness(db: Session = Depends(get_db)):
    secret()
    try:
        db.execute(text("SELECT 1"))
        for column in (User.id, AuthSession.id, Dataset.owner_id, ForecastJob.id):
            db.execute(select(column).limit(1))
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database is not ready.") from exc
    if settings.app_env.lower() == "production":
        try:
            # Verify the mounted upload directory really is writable by the API user.
            with NamedTemporaryFile(dir=settings.upload_path, prefix=".ready-"):
                pass
        except OSError as exc:
            raise HTTPException(status_code=503, detail="Upload storage is not writable.") from exc
    return HealthResponse(status="ready", service="stocksense-api", database="connected")
