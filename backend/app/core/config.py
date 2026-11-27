from functools import lru_cache
from pathlib import Path
from pydantic import SecretStr, model_validator
from sqlalchemy.engine import URL
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Typed configuration loaded from environment variables or backend/.env."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "StockSense API"
    app_env: str = "development"
    api_v1_prefix: str = "/api/v1"
    database_url: str = (
        "postgresql+psycopg://stocksense:stocksense_dev@127.0.0.1:5433/stocksense"
    )
    stocksense_db_password: SecretStr | None = None
    upload_dir: str = "./storage/uploads"
    max_upload_size_mb: int = 20
    cors_origins: list[str] = ["http://localhost:5173"]
    jwt_secret: str = ""
    jwt_ttl_minutes: int = 480
    redis_url: str = ""
    forecast_cache_ttl_seconds: int = 3600
    forecast_job_limit: int = 8
    forecast_model_jobs: int = 2

    @model_validator(mode="after")
    def configure_release_database(self) -> "Settings":
        # Compose supplies the raw password separately. SQLAlchemy encodes URL
        # delimiters before the shared URL reaches the API, worker and Alembic.
        if self.stocksense_db_password is not None:
            self.database_url = URL.create(
                drivername="postgresql+psycopg",
                username="stocksense",
                password=self.stocksense_db_password.get_secret_value(),
                host="db",
                port=5432,
                database="stocksense",
            ).render_as_string(hide_password=False)
        return self

    @property
    def upload_path(self) -> Path:
        path = Path(self.upload_dir)
        path.mkdir(parents=True, exist_ok=True)
        return path.resolve()


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
