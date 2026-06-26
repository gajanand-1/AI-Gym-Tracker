"""
app/config.py
─────────────────────────────────────────────
Central configuration loader.
Works in both local dev (.env) and Streamlit Cloud (st.secrets).
All other modules import from here — never read env vars directly.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

# Load .env for local development (no-op on Streamlit Cloud)
load_dotenv()

# ── Try to import Streamlit secrets ──────────
try:
    import streamlit as st

    def _secret(section: str, key: str, default: str = "") -> str:
        try:
            return st.secrets[section][key]
        except (KeyError, AttributeError, FileNotFoundError):
            return os.getenv(key, default)

    def _secret_int(section: str, key: str, default: int = 0) -> int:
        try:
            return int(st.secrets[section][key])
        except (KeyError, AttributeError, FileNotFoundError, ValueError):
            return int(os.getenv(key, str(default)))

    def _secret_bool(section: str, key: str, default: bool = False) -> bool:
        try:
            val = st.secrets[section][key]
            if isinstance(val, bool):
                return val
            return str(val).lower() in ("true", "1", "yes")
        except (KeyError, AttributeError, FileNotFoundError):
            return os.getenv(key, str(default)).lower() in ("true", "1", "yes")

except ImportError:
    def _secret(section: str, key: str, default: str = "") -> str:  # type: ignore[misc]
        return os.getenv(key, default)

    def _secret_int(section: str, key: str, default: int = 0) -> int:  # type: ignore[misc]
        return int(os.getenv(key, str(default)))

    def _secret_bool(section: str, key: str, default: bool = False) -> bool:  # type: ignore[misc]
        return os.getenv(key, str(default)).lower() in ("true", "1", "yes")


# ── Project root ─────────────────────────────
ROOT_DIR = Path(__file__).parent.parent
DATA_DIR = ROOT_DIR / "data"
UPLOADS_DIR = DATA_DIR / "uploads"

# ── API Keys ─────────────────────────────────
GROQ_API_KEY: str = _secret("api_keys", "GROQ_API_KEY")
USDA_API_KEY: str = _secret("api_keys", "USDA_API_KEY")

# ── Database ─────────────────────────────────
_db_path_raw = _secret("app", "DB_PATH", str(DATA_DIR / "gym_tracker.db"))
DB_PATH = Path(_db_path_raw)
DB_PATH.parent.mkdir(parents=True, exist_ok=True)

# ── Upload directory ─────────────────────────
_upload_dir_raw = _secret("app", "UPLOAD_DIR", str(UPLOADS_DIR))
UPLOAD_DIR = Path(_upload_dir_raw)
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# ── App settings ─────────────────────────────
LOG_LEVEL: str = _secret("app", "LOG_LEVEL", "INFO").upper()
DEFAULT_USER_ID: int = _secret_int("app", "DEFAULT_USER_ID", 1)
DEBUG: bool = _secret_bool("app", "DEBUG", False)

# ── Groq Model Names ─────────────────────────
VISION_MODEL = "meta-llama/llama-4-scout-17b-16e-instruct"
TEXT_MODEL = "llama-3.3-70b-versatile"
FAST_MODEL = "llama3-8b-8192"

# ── USDA API ─────────────────────────────────
USDA_BASE_URL = "https://api.nal.usda.gov/fdc/v1"
USDA_PAGE_SIZE = 5

# ── OpenFoodFacts ────────────────────────────
OFF_BASE_URL = "https://world.openfoodfacts.org"
OFF_USER_AGENT = "AIGymTracker/1.0 (contact@example.com)"

# ── Indian Foods DB ──────────────────────────
INDIAN_FOODS_JSON = Path(__file__).parent / "data" / "indian_foods.json"

# ── LangGraph ────────────────────────────────
LANGGRAPH_CHECKPOINT_TYPE: str = os.getenv("LANGGRAPH_CHECKPOINT_TYPE", "memory")

# ── Nutrition confidence thresholds ──────────
USDA_CONFIDENCE_THRESHOLD = 0.80
OFF_CONFIDENCE_THRESHOLD = 0.60

# ── Daily defaults (used when no goal set) ───
DEFAULT_CALORIES_GOAL = 2000.0
DEFAULT_PROTEIN_GOAL = 150.0
DEFAULT_CARBS_GOAL = 250.0
DEFAULT_FAT_GOAL = 65.0
DEFAULT_FIBER_GOAL = 30.0
DEFAULT_WATER_GOAL = 3000.0  # ml

# ── Image settings ───────────────────────────
MAX_IMAGE_SIZE_MB = 10
SUPPORTED_IMAGE_TYPES = ["jpg", "jpeg", "png", "webp"]
IMAGE_MAX_DIMENSION = 1024  # pixels (resize larger images)

# ── Validation ───────────────────────────────
def validate_config() -> list[str]:
    """Return list of missing required config values."""
    issues: list[str] = []
    if not GROQ_API_KEY:
        issues.append("GROQ_API_KEY is missing — set it in .env or Streamlit secrets")
    if not USDA_API_KEY:
        issues.append(
            "USDA_API_KEY is missing — USDA lookups will be skipped (fallbacks active)"
        )
    return issues
