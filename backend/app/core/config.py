from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "ReconcileIQ"
    app_env: str = "development"
    database_url: str = ""
    frontend_url: str = "http://localhost:3000"
    webhook_secret: str = "dev-webhook-secret-change-me"
    data_dir: str = "../data"
    cors_origins: str = "*"
    default_timezone: str = "Asia/Kolkata"
    log_level: str = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
