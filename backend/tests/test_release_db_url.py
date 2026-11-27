"""Verify raw release credentials survive URL and Alembic config parsing."""
import pytest
from alembic.config import Config
from sqlalchemy.engine import make_url

from app.core.config import Settings


@pytest.mark.parametrize("password", ["example@pass", "test:@/%?#$ value", "with%40literal", "unicode-é"])
def test_release_credentials_round_trip(password):
    settings = Settings(_env_file=None, stocksense_db_password=password)
    url = make_url(settings.database_url)
    assert url.host == "db"
    assert url.port == 5432
    assert url.username == "stocksense"
    assert url.database == "stocksense"
    assert url.password == password
    config = Config()
    config.set_main_option("sqlalchemy.url", settings.database_url.replace("%", "%%"))
    assert make_url(config.get_main_option("sqlalchemy.url")).password == password


def test_development_url_preserved():
    url = "sqlite+pysqlite:///:memory:"
    settings = Settings(_env_file=None, database_url=url, stocksense_db_password=None)
    assert settings.database_url == url
