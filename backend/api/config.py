"""Environment-based settings. Values come from the process environment,
optionally loaded from backend/.env. See backend/.env.example."""

import os
from collections.abc import Mapping
from pathlib import Path

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict

ENV_FILE = Path(__file__).resolve().parent.parent / ".env"


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True)

    app_name: str = "INTERLOCK API"
    environment: str = "development"
    cors_origins: tuple[str, ...] = ("http://localhost:3000",)
    log_level: str = "INFO"

    @classmethod
    def from_env(cls, environ: Mapping[str, str]) -> "Settings":
        values: dict[str, object] = {}
        if "APP_NAME" in environ:
            values["app_name"] = environ["APP_NAME"]
        if "ENVIRONMENT" in environ:
            values["environment"] = environ["ENVIRONMENT"]
        if "CORS_ORIGINS" in environ:
            values["cors_origins"] = tuple(
                origin.strip() for origin in environ["CORS_ORIGINS"].split(",") if origin.strip()
            )
        if "LOG_LEVEL" in environ:
            values["log_level"] = environ["LOG_LEVEL"].upper()
        return cls(**values)


def load_settings() -> Settings:
    load_dotenv(ENV_FILE)
    return Settings.from_env(os.environ)
