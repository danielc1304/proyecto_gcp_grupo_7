from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(case_sensitive=False, env_file=".env", extra="ignore")

    google_cloud_project: str = ""
    firestore_database: str = "(default)"
    telemetry_topic: str = "fleetmonitor-telemetry-events"
    db_instance_connection_name: str = ""
    db_iam_user: str = ""
    db_name: str = "fleetmonitor"
    upload_bucket: str = ""
    upload_allowed_origins: str = ""
    max_upload_bytes: int = 5 * 1024 * 1024
    speed_limit_kph: float = 80


@lru_cache
def get_settings() -> Settings:
    return Settings()
