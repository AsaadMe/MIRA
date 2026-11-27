from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    service_name: str = "api"
    log_level: str = "INFO"
    database_url: str = "postgresql+psycopg://mira:mira_dev_password@postgres:5432/mira"
    redis_url: str = "redis://redis:6379/0"
    upload_dir: str = "/app/data/uploads"
    export_dir: str = "/app/data/exports"
    poster_dir: str = "/app/data/posters"
    max_upload_mb: int = 20
    imdb_sync_timeout_seconds: int = 20

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings()
