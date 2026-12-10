"""Configuration settings for FindBack."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent.parent
IS_VERCEL = bool(os.getenv("VERCEL") or os.getenv("VERCEL_ENV"))
if IS_VERCEL:
    RUNTIME_DATA_DIR = Path("/tmp/findback_data")
else:
    try:
        RUNTIME_DATA_DIR = BASE_DIR / "data"
        RUNTIME_DATA_DIR.mkdir(parents=True, exist_ok=True)
    except OSError:
        RUNTIME_DATA_DIR = Path("/tmp/findback_data")
RUNTIME_DATA_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class Settings:
    env: str = field(default_factory=lambda: os.getenv("FINDBACK_ENV", "development"))
    database_url: str = field(
        default_factory=lambda: os.getenv(
            "DATABASE_URL", f"sqlite:///{(RUNTIME_DATA_DIR / 'findback.db').as_posix()}"
        )
    )
    storage_dir: Path = field(
        default_factory=lambda: (
            RUNTIME_DATA_DIR / "uploads"
            if IS_VERCEL
            else BASE_DIR / os.getenv("FINDBACK_STORAGE_DIR", "data/uploads")
        )
    )
    llm_provider: str = field(default_factory=lambda: os.getenv("FINDBACK_LLM_PROVIDER", "local"))
    clip_provider: str = field(default_factory=lambda: os.getenv("FINDBACK_CLIP_PROVIDER", "local"))
    text_provider: str = field(default_factory=lambda: os.getenv("FINDBACK_TEXT_PROVIDER", "local"))
    openai_api_key: str = field(default_factory=lambda: os.getenv("OPENAI_API_KEY", ""))
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", ""))
    max_claim_attempts: int = field(
        default_factory=lambda: int(os.getenv("FINDBACK_MAX_CLAIM_ATTEMPTS", "3"))
    )
    low_confidence_threshold: float = field(
        default_factory=lambda: float(os.getenv("FINDBACK_LOW_CONFIDENCE_THRESHOLD", "0.72"))
    )
    min_match_threshold: float = field(
        default_factory=lambda: float(os.getenv("FINDBACK_MIN_MATCH_THRESHOLD", "0.38"))
    )
    high_value_categories: tuple[str, ...] = (
        "laptop",
        "phone",
        "tablet",
        "camera",
        "watch",
        "jewelry",
        "wallet",
        "headphones",
    )
    id_categories: tuple[str, ...] = ("id_card", "passport", "driver_license", "badge")


settings = Settings()
settings.storage_dir.mkdir(parents=True, exist_ok=True)
