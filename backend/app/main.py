import logging
from time import perf_counter
from uuid import uuid4
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.exceptions import RequestValidationError
from sqlalchemy.exc import OperationalError
from fastapi.middleware.cors import CORSMiddleware
from app.core.config import settings
from app.api.v1.router import api_router

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="StockSense retail intelligence and authenticated decision-support API.",
    docs_url=None if settings.app_env.lower() == "production" else "/docs",
    redoc_url=None if settings.app_env.lower() == "production" else "/redoc",
    openapi_url=None if settings.app_env.lower() == "production" else "/openapi.json",
)


@app.exception_handler(OperationalError)
async def database_operational_error(request: Request, exc: OperationalError):
    # Connection failures and other database operational failures should not
    # expose connection details to API clients.
    return JSONResponse(status_code=503, content={
        "detail": "Database operation unavailable. Check PostgreSQL and retry."
    })


logger = logging.getLogger('uvicorn.error')

@app.middleware('http')
async def request_tracking(request: Request, call_next):
    request_id = uuid4().hex
    started = perf_counter()
    status = 500
    try:
        try:
            response = await call_next(request)
        except Exception:
            logger.exception("Unhandled API failure request_id=%s", request_id)
            response = JSONResponse(status_code=500, content={"detail": "Unexpected server error. Contact the operator.", "request_id": request_id})
        status = response.status_code
        response.headers['X-Request-ID'] = request_id
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Cache-Control'] = 'no-store'
        return response
    finally:
        route = request.scope.get('route')
        logger.info('request_id=%s method=%s route=%s status=%d duration_ms=%.1f', request_id,
                    request.method, getattr(route, 'path', 'unmatched'), status, (perf_counter()-started)*1000)

@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, exc: RequestValidationError):
    # Do not echo submitted passwords, tokens or uploaded input values.
    detail = [{"loc": err["loc"], "msg": err["msg"], "type": err["type"]} for err in exc.errors()]
    return JSONResponse(status_code=422, content={"detail": detail})

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


app.include_router(api_router, prefix=settings.api_v1_prefix)


@app.get("/", tags=["Root"])
def root():
    return {
        "name": settings.app_name,
        "version": "1.0.0",
        "docs": app.docs_url,
        "health": f"{settings.api_v1_prefix}/health/live",
    }
