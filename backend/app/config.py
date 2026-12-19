"""Application configuration, loaded from environment / .env file."""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent
DATA_DIR = BACKEND_DIR / "data"
SEED_DIR = DATA_DIR / "seed"
# Runtime data (DB, index, uploads) can be redirected, e.g. tests use a temp folder.
_RUNTIME_ROOT = Path(os.environ.get("ATS_RUNTIME_ROOT", str(DATA_DIR)))
UPLOAD_DIR = _RUNTIME_ROOT / "uploads"
INDEX_DIR = _RUNTIME_ROOT / "index"
RUNTIME_DIR = _RUNTIME_ROOT / "runtime"
EVAL_DIR = BACKEND_DIR / "eval"
DOCS_DIR = ROOT_DIR / "docs"
WEIGHTS_FILE = BACKEND_DIR / "app" / "ranking" / "weights.json"

for _d in (UPLOAD_DIR, INDEX_DIR, RUNTIME_DIR):
    _d.mkdir(parents=True, exist_ok=True)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Agentic ATS"
    database_url: str = f"sqlite:///{(RUNTIME_DIR / 'ats.db').as_posix()}"
    jwt_secret: str = "dev-secret-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 12

    openrouter_api_key: str = ""
    openrouter_model: str = "openai/gpt-4.1-mini"
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    llm_timeout_s: float = 15.0

    embedding_model: str = "BAAI/bge-small-en-v1.5"
    reranker_model: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    rerank_top_n: int = 50
    retrieve_top_k: int = 100
    rrf_k: int = 60

    max_agent_steps: int = 25
    max_tool_retries: int = 2
    run_timeout_s: float = 300.0

    retention_days: int = 365
    rate_limit: str = "120/minute"
    # Set ATS_LIGHT_MODELS=1 in tests to skip loading neural models.
    ats_light_models: bool = False

    @property
    def llm_enabled(self) -> bool:
        return bool(self.openrouter_api_key.strip())


@lru_cache
def get_settings() -> Settings:
    return Settings()


def load_default_weights() -> dict[str, float]:
    return json.loads(WEIGHTS_FILE.read_text(encoding="utf-8"))
