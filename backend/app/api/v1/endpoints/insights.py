from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from app.api.deps import get_db
from app.models import Dataset
from app.schemas.insights import InsightsResponse
from app.services.insights import build_insights, InsightsError

router = APIRouter(prefix='/datasets/{dataset_id}/insights', tags=['Business Insights'])


@router.get('', response_model=InsightsResponse)
def get_insights(dataset_id: str, window_days: int = Query(default=30, ge=1, le=90),
                 include_forecasts: bool = True, db: Session = Depends(get_db)):
    dataset = db.get(Dataset, dataset_id)
    if dataset is None:
        raise HTTPException(status_code=404, detail='Dataset not found.')
    try:
        return build_insights(db, dataset, window_days=window_days, include_forecasts=include_forecasts)
    except InsightsError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
