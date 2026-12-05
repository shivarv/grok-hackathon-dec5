from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings, loaded from environment variables."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Grok Hackathon API"
    api_prefix: str = "/api"
    database_url: str = "postgresql+psycopg://app:app@localhost:5432/app"
    cors_origins: str = "http://localhost:5173"

    # Tipping Point (bridges track)
    bridge_data_dir: str = str(Path(__file__).resolve().parents[2] / "data" / "bridges")
    # Module paths for teammates' code. Defaults are the labeled mocks.
    prediction_module: str = "person2.prediction_engine"  # Person 2 (mock: app.tipping_point.mocks.prediction)
    agent_module: str = "app.tipping_point.mocks.agent"  # Person 1
    audit_log_path: str = str(Path(__file__).resolve().parents[2] / "data" / "audit_log.jsonl")

    @field_validator("database_url")
    @classmethod
    def use_psycopg_driver(cls, v: str) -> str:
        # Hosts like Render/Heroku hand out postgres:// or postgresql:// URLs.
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
