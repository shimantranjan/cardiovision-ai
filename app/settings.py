"""Runtime settings for the API and its private SQLite store."""

from pathlib import Path
import os

from pydantic import BaseModel, Field

from src.config import Config


class Settings(BaseModel):
    runtime_dir: Path
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    trusted_hosts: tuple[str, ...] = ("localhost", "127.0.0.1", "[::1]")
    max_upload_bytes: int = Field(default=10 * 1024 * 1024, ge=1024)
    max_batch: int = Field(default=8, ge=1, le=32)
    media_retention_hours: int = Field(default=0, ge=0, le=720)
    research_enabled: bool = True

    @classmethod
    def from_env(cls, config: Config) -> "Settings":
        overrides = {
            field: os.environ[variable]
            for field, variable in {
                "runtime_dir": "CARDIOVISION_RUNTIME_DIR",
                "max_upload_bytes": "CARDIOVISION_MAX_UPLOAD_BYTES",
                "max_batch": "CARDIOVISION_MAX_BATCH",
                "media_retention_hours": "CARDIOVISION_MEDIA_RETENTION_HOURS",
                "research_enabled": "CARDIOVISION_RESEARCH_ENABLED",
            }.items()
            if variable in os.environ
        }
        for field, variable in (("cors_origins", "CARDIOVISION_ORIGINS"),
                                ("trusted_hosts", "CARDIOVISION_TRUSTED_HOSTS")):
            if variable in os.environ:
                overrides[field] = tuple(value.strip() for value in os.environ[variable].split(",") if value.strip())
        overrides.setdefault("runtime_dir", config.audit_report.parent / "api")
        return cls(**overrides)
