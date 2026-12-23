from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    demo_mode: bool = False
    aws_region: str = "ap-south-1"
    inventory_cache_seconds: int = Field(default=15, ge=0, le=300)
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    app_title: str = "Cloud Recovery Console"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
