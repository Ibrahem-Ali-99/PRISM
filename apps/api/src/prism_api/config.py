from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[4]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=ROOT / ".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql+psycopg://prism:prism_dev_only@127.0.0.1:5433/prism"
    redis_url: str = "redis://127.0.0.1:6379/0"
    jwt_secret: str = "prism-dev-jwt-change-me"
    jwt_algorithm: str = "HS256"
    jwt_exp_minutes: int = 60 * 12
    storage_root: Path = ROOT / "storage"
    cors_origins: str = "http://127.0.0.1:3000,http://localhost:3000"
    odoo_url: str = "http://127.0.0.1:8069"
    odoo_db: str = "prism_phase1a"
    odoo_username: str = "admin"
    odoo_password: str = "admin"
    odoo_integration_username: str = Field(default="prism_integration", validation_alias="ODOO_INTEGRATION_USERNAME")
    odoo_integration_password: str = Field(
        default="prism_integration_dev_only", validation_alias="ODOO_INTEGRATION_PASSWORD"
    )
    # Phase 3A/3B feature toggles (env: PRISM_ENABLE_SEMANTIC_MATCHING=true)
    enable_semantic_matching: bool = Field(default=False, validation_alias="PRISM_ENABLE_SEMANTIC_MATCHING")
    max_upload_bytes: int = 25 * 1024 * 1024
    # Recovery of processing jobs the worker never ran; an interval of 0 turns it off.
    job_recovery_interval_seconds: int = 15
    job_requeue_after_seconds: int = 30
    job_fail_after_seconds: int = 1800

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()