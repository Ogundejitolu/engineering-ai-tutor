from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    app_api_token: str = ""
    ai_provider: str = "ollama"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-5-5"
    ollama_base_url: str = "http://localhost:11434"
    ollama_model: str = "qwen3.5:9b"
    ollama_num_ctx: int = 8192
    ollama_keep_alive: str = "30m"
    ollama_embed_model: str = "nomic-embed-text"
    ollama_timeout_s: int = 600
    database_path: str = "data/tutor.db"
    allowed_origins: tuple[str, ...] = ("http://localhost:3000",)
    max_context_tokens: int = 5000  # history budget; local models run with a small context window
    max_output_tokens: int = 2048
    max_tool_rounds: int = 5
    rate_limit_per_min: int = 20


@lru_cache
def get_settings() -> Settings:
    origins = tuple(o.strip() for o in os.environ.get("ALLOWED_ORIGINS", "http://localhost:3000").split(",") if o.strip())
    return Settings(
        app_api_token=os.environ.get("APP_API_TOKEN", ""),
        ai_provider=os.environ.get("AI_PROVIDER", "ollama"),
        ollama_base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/"),
        ollama_model=os.environ.get("OLLAMA_MODEL", "qwen3.5:9b"),
        ollama_num_ctx=_int("OLLAMA_NUM_CTX", 8192),
        ollama_keep_alive=os.environ.get("OLLAMA_KEEP_ALIVE", "30m"),
        ollama_embed_model=os.environ.get("OLLAMA_EMBED_MODEL", "nomic-embed-text"),
        ollama_timeout_s=_int("OLLAMA_TIMEOUT_S", 600),
        anthropic_api_key=os.environ.get("ANTHROPIC_API_KEY", ""),
        anthropic_model=os.environ.get("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
        database_path=os.environ.get("DATABASE_PATH", "data/tutor.db"),
        allowed_origins=origins,
        max_context_tokens=_int("MAX_CONTEXT_TOKENS", 5000),
        max_output_tokens=_int("MAX_OUTPUT_TOKENS", 2048),
        max_tool_rounds=_int("MAX_TOOL_ROUNDS", 5),
        rate_limit_per_min=_int("RATE_LIMIT_PER_MIN", 20),
    )
