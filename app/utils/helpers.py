"""
app/utils/helpers.py
─────────────────────────────────────────────
General-purpose helper functions used across the app.
No imports from other app modules (zero circular-import risk).
"""

from __future__ import annotations

import hashlib
import logging
import re
import uuid
from typing import Any

logger = logging.getLogger(__name__)


# ── Formatting ────────────────────────────────────────────────────────────────

def format_calories(value: float, decimals: int = 0) -> str:
    """'2450' → '2,450 kcal'"""
    return f"{value:,.{decimals}f} kcal"


def format_weight(value: float, unit: str = "kg") -> str:
    """Format weight with unit label."""
    if unit == "kg":
        return f"{value:.1f} kg"
    elif unit == "lbs":
        return f"{value:.1f} lbs"
    return f"{value:.1f} {unit}"


def format_ml(ml: float) -> str:
    """Format water volume: ml under 1L, else litres."""
    if ml < 1000:
        return f"{ml:.0f} ml"
    return f"{ml / 1000:.1f} L"


def format_macro(value: float, unit: str = "g") -> str:
    """'123.4g'"""
    return f"{value:.1f}{unit}"


def format_pct(value: float) -> str:
    """'78.5%'"""
    return f"{value:.1f}%"


def pct_color(pct: float) -> str:
    """Return a CSS / Streamlit-compatible color for progress pcts."""
    if pct >= 100:
        return "#2ecc71"   # green — goal met
    elif pct >= 75:
        return "#3498db"   # blue — on track
    elif pct >= 50:
        return "#f39c12"   # orange — halfway
    else:
        return "#e74c3c"   # red — low


def truncate_text(text: str, max_len: int = 80, ellipsis: str = "…") -> str:
    """Shorten long strings for display."""
    text = text.strip()
    if len(text) <= max_len:
        return text
    return text[: max_len - len(ellipsis)] + ellipsis


# ── Math ─────────────────────────────────────────────────────────────────────

def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Division that returns `default` instead of ZeroDivisionError."""
    if denominator == 0:
        return default
    return numerator / denominator


def clamp(value: float, lo: float, hi: float) -> float:
    """Clamp value between lo and hi."""
    return max(lo, min(hi, value))


def round_half_up(value: float, decimals: int = 0) -> float:
    """Standard rounding (Python's built-in round uses banker's rounding)."""
    import math
    factor = 10 ** decimals
    return math.floor(value * factor + 0.5) / factor


# ── String utilities ──────────────────────────────────────────────────────────

def slugify(text: str) -> str:
    """Convert text to a lowercase slug: 'Chicken Biryani' → 'chicken_biryani'"""
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"[\s-]+", "_", text)
    return text


def clean_food_name(name: str) -> str:
    """Normalize food names for lookup (lowercase, strip punctuation)."""
    name = name.lower().strip()
    name = re.sub(r"[^a-z0-9\s]", "", name)
    name = re.sub(r"\s+", " ", name)
    return name


def extract_number(text: str) -> float | None:
    """Extract the first numeric value from a string."""
    match = re.search(r"(\d+(?:\.\d+)?)", text)
    if match:
        return float(match.group(1))
    return None


# ── ID / session helpers ─────────────────────────────────────────────────────

def new_session_id() -> str:
    """Generate a new UUID session ID."""
    return str(uuid.uuid4())


def short_hash(text: str, length: int = 8) -> str:
    """Return a short deterministic hash of `text`."""
    return hashlib.md5(text.encode()).hexdigest()[:length]


# ── JSON helpers ─────────────────────────────────────────────────────────────

def safe_json_loads(text: str, default: Any = None) -> Any:
    """Parse JSON without raising; returns `default` on failure."""
    import json
    try:
        return json.loads(text)
    except (json.JSONDecodeError, TypeError):
        return default


def extract_json_block(text: str) -> str:
    """
    Extract the first JSON object or array from a string that may contain
    markdown code fences or surrounding prose.
    """
    # Try to find ```json ... ``` block
    fence = re.search(r"```(?:json)?\s*(\{[\s\S]*?\}|\[[\s\S]*?\])\s*```", text)
    if fence:
        return fence.group(1)

    # Fall back: first { ... } or [ ... ] block
    obj = re.search(r"(\{[\s\S]*\})", text)
    if obj:
        return obj.group(1)

    arr = re.search(r"(\[[\s\S]*\])", text)
    if arr:
        return arr.group(1)

    return text  # return as-is and let caller handle parse failure


# ── Logging setup ─────────────────────────────────────────────────────────────

def setup_logging(level: str = "INFO") -> None:
    """Configure root logger. Call once from main.py."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%H:%M:%S",
    )
