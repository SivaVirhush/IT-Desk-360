from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )
    database_url: str
    test_database_url: str = ""
    jwt_secret: str = Field(min_length=32)
    redis_url: str = "redis://127.0.0.1:56379/0"
    test_redis_url: str = "redis://127.0.0.1:56379/1"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_starttls: bool = True
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""


settings = Settings()
