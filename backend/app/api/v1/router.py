from fastapi import APIRouter, Depends
from app.core.security import require_dataset_owner
from app.api.v1.endpoints import auth, jobs
from app.api.v1.endpoints import (
    health, datasets, analytics, forecasting, inventory, marketing, insights,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(jobs.router, dependencies=[Depends(require_dataset_owner)])
api_router.include_router(datasets.router)
api_router.include_router(analytics.router, dependencies=[Depends(require_dataset_owner)])
api_router.include_router(forecasting.router, dependencies=[Depends(require_dataset_owner)])
api_router.include_router(inventory.router, dependencies=[Depends(require_dataset_owner)])
api_router.include_router(marketing.router, dependencies=[Depends(require_dataset_owner)])

api_router.include_router(insights.router, dependencies=[Depends(require_dataset_owner)])
