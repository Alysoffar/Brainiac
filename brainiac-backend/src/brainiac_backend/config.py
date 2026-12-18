from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class BackendSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="BRAINIAC_", extra="ignore")

    groq_api_key: str = ""
    groq_fast_model: str = "openai/gpt-oss-20b"
    groq_fallback_model: str = "openai/gpt-oss-120b"
    blueprints_dir: Path = Path("blueprints")
    artifacts_dir: Path = Path("artifacts")
