from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

CLOUDVAULT_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    app_title: str = "CloudVault"
    cors_origins: str = "http://localhost:5174,http://127.0.0.1:5174"
    cloudvault_storage_path: Path = CLOUDVAULT_ROOT / "storage" / "blobs"
    cloudvault_database_path: Path = CLOUDVAULT_ROOT / "storage" / "cloudvault.sqlite3"
    cloudvault_max_file_size_bytes: int = Field(default=25 * 1024 * 1024, gt=0)
    storage_backend: Literal["local", "s3"] = Field(
        default="local",
        description="Active CloudVault blob backend. AWS credentials use boto3's default credential chain.",
    )
    aws_region: str = Field(default="ap-south-1", description="AWS region for the CloudVault S3 bucket.")
    s3_bucket_name: str = Field(
        default="cloudvault-backup-ap-south-1",
        description="S3 bucket used when STORAGE_BACKEND=s3.",
    )

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @property
    def allowed_origins(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
