"""Centralized configuration for EduPath AI Engine."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv

AI_ENGINE_DIR = Path(__file__).resolve().parent
DATA_DIR = AI_ENGINE_DIR / "data"
MODELS_DIR = AI_ENGINE_DIR / "models"
PROMPTS_DIR = AI_ENGINE_DIR / "prompts"
MOCK_DIR = AI_ENGINE_DIR / "mock"
EVALUATION_DIR = AI_ENGINE_DIR / "evaluation"

# Load .env if present without overriding explicit environment variables
load_dotenv(AI_ENGINE_DIR / ".env", override=False)


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class EngineConfig:
    """Immutable runtime settings loaded from environment variables."""

    version: str = "1.0"
    offline_mode: bool = True
    llm_provider: str = "ollama"
    llm_model: str = "llama3.2"
    llm_api_key: str = ""
    llm_base_url: str = "http://localhost:11434"
    llm_timeout: float = 5.0
    llm_max_retries: int = 1
    llm_cache_ttl_seconds: int = 300
    llm_cache_max_size: int = 256
    max_resume_file_bytes: int = 5 * 1024 * 1024
    enable_sentence_transformers: bool = False


def get_config() -> EngineConfig:
    """Read current environment configuration dynamically for testability."""
    return EngineConfig(
        version=os.getenv("AI_ENGINE_VERSION", "1.0"),
        offline_mode=_env_bool("AI_OFFLINE_MODE", True),
        llm_provider=os.getenv("LLM_PROVIDER", "ollama").strip().lower(),
        llm_model=os.getenv("LLM_MODEL", "llama3.2").strip(),
        llm_api_key=os.getenv("LLM_API_KEY", "").strip(),
        llm_base_url=os.getenv("LLM_BASE_URL", "http://localhost:11434").strip().rstrip("/"),
        llm_timeout=float(os.getenv("LLM_TIMEOUT", "5")),
        llm_max_retries=int(os.getenv("LLM_MAX_RETRIES", "1")),
        llm_cache_ttl_seconds=int(os.getenv("LLM_CACHE_TTL_SECONDS", "300")),
        llm_cache_max_size=int(os.getenv("LLM_CACHE_MAX_SIZE", "256")),
        max_resume_file_bytes=int(os.getenv("MAX_RESUME_FILE_BYTES", str(5 * 1024 * 1024))),
        enable_sentence_transformers=_env_bool("ENABLE_SENTENCE_TRANSFORMERS", False),
    )
