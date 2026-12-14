import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    llm_provider: str = "groq"  # groq | openai | anthropic | ollama | fake
    llm_model: str = ""
    llm_temperature: float = 0.2
    groq_api_key: str = ""
    openai_api_key: str = ""
    anthropic_api_key: str = ""

    embeddings_provider: str = "fastembed"  # fastembed | openai | hash
    embeddings_model: str = ""

    profile_dir: Path = BACKEND_DIR / "data" / "profile"
    chroma_dir: Path = BACKEND_DIR / ".chroma"
    collection_name: str = "profile"
    database_path: Path = BACKEND_DIR / "data" / "applications.db"

    evidence_per_requirement: int = 3
    evidence_min_score: float = 0.35  # below this a requirement counts as a gap
    max_revisions: int = 2

    cors_origins: str = "http://localhost:5173"


DEFAULT_MODELS = {
    "groq": "llama-3.3-70b-versatile",
    "openai": "gpt-4o-mini",
    "anthropic": "claude-haiku-5-5",
    "ollama": "llama3.1",
}


@lru_cache
def get_settings() -> Settings:
    settings = Settings()
    for var, value in (
        ("GROQ_API_KEY", settings.groq_api_key),
        ("OPENAI_API_KEY", settings.openai_api_key),
        ("ANTHROPIC_API_KEY", settings.anthropic_api_key),
    ):
        if value and not os.environ.get(var):
            os.environ[var] = value
    return settings
