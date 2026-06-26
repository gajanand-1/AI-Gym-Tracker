"""
app/tools/indian_food_db.py
─────────────────────────────────────────────
Static Indian food database lookup — cascade layer 3.
Always available (no network, no API key).
Loads app/data/indian_foods.json once at import time.
"""

from __future__ import annotations

import json
import logging
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from app import config
from app.models.food_models import NutritionInfo

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _load_db() -> list[dict[str, Any]]:
    """Load and cache the Indian foods JSON. Called once."""
    path = config.INDIAN_FOODS_JSON
    if not Path(path).exists():
        logger.warning("Indian foods DB not found at %s", path)
        return []
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    foods = data.get("foods", [])
    logger.info("Indian foods DB loaded: %d items", len(foods))
    return foods


def _normalize(text: str) -> str:
    """Lowercase, strip punctuation for fuzzy matching."""
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9\s]", "", text)
    text = re.sub(r"\s+", " ", text)
    return text


def _match_score(query: str, food: dict[str, Any]) -> float:
    """
    Return a match score 0–1 between the query and a food entry.

    Scoring:
    - Exact name match          → 1.0
    - Exact alias match         → 0.95
    - Name starts with query    → 0.85
    - Name contains query       → 0.75
    - Alias starts with query   → 0.80
    - Alias contains query      → 0.65
    - Word overlap score        → proportional
    """
    q = _normalize(query)
    name = _normalize(food.get("name", ""))
    aliases = [_normalize(a) for a in food.get("aliases", [])]

    # Exact match
    if q == name:
        return 1.0
    if q in aliases:
        return 0.95

    # Prefix match
    if name.startswith(q) or q.startswith(name):
        return 0.85
    for alias in aliases:
        if alias.startswith(q) or q.startswith(alias):
            return 0.80

    # Substring match
    if q in name:
        return 0.75
    for alias in aliases:
        if q in alias:
            return 0.65

    # Word overlap score
    q_words = set(q.split())
    name_words = set(name.split())
    all_alias_words = {w for a in aliases for w in a.split()}

    overlap_name = len(q_words & name_words) / max(len(q_words | name_words), 1)
    overlap_alias = len(q_words & all_alias_words) / max(len(q_words | all_alias_words), 1)
    best_overlap = max(overlap_name, overlap_alias)

    if best_overlap >= 0.5:
        return round(0.5 + best_overlap * 0.3, 2)  # 0.65–0.80 range

    return 0.0


class IndianFoodDB:
    """Singleton-style wrapper around the static Indian food database."""

    _foods: list[dict[str, Any]] | None = None

    @classmethod
    def _get_foods(cls) -> list[dict[str, Any]]:
        if cls._foods is None:
            cls._foods = _load_db()
        return cls._foods

    @classmethod
    def lookup(
        cls,
        food_name: str,
        quantity_g: float = 100.0,
        min_score: float = 0.50,
    ) -> NutritionInfo | None:
        """
        Find the best matching food and return NutritionInfo scaled to quantity_g.
        Returns None if no match above min_score.
        """
        foods = cls._get_foods()
        if not foods:
            return None

        best_score = 0.0
        best_food: dict[str, Any] | None = None

        for food in foods:
            score = _match_score(food_name, food)
            if score > best_score:
                best_score = score
                best_food = food

        if best_food is None or best_score < min_score:
            logger.debug(
                "IndianDB: no match for '%s' (best=%.2f < %.2f)",
                food_name, best_score, min_score,
            )
            return None

        per100 = best_food.get("per_100g", {})
        scale = quantity_g / 100.0

        info = NutritionInfo(
            food_name=food_name,
            quantity_g=quantity_g,
            calories=round(per100.get("calories", 0) * scale, 1),
            protein_g=round(per100.get("protein_g", 0) * scale, 2),
            carbs_g=round(per100.get("carbs_g", 0) * scale, 2),
            fat_g=round(per100.get("fat_g", 0) * scale, 2),
            fiber_g=round(per100.get("fiber_g", 0) * scale, 2),
            sodium_mg=round(per100.get("sodium_mg", 0) * scale, 1),
            nutrition_source="IndianDB",
            confidence=round(best_score * 0.90, 2),  # cap at 0.90 for static DB
        )

        logger.info(
            "IndianDB hit: '%s' → '%s' (score=%.2f) → %.0f kcal",
            food_name, best_food.get("name"), best_score, info.calories,
        )
        return info

    @classmethod
    def all_names(cls) -> list[str]:
        """Return all food names (useful for autocomplete)."""
        return [f["name"] for f in cls._get_foods()]

    @classmethod
    def search_suggestions(cls, partial: str, limit: int = 10) -> list[str]:
        """Return food names that start with or contain the partial query."""
        partial = _normalize(partial)
        results = []
        for food in cls._get_foods():
            name = _normalize(food["name"])
            if name.startswith(partial):
                results.insert(0, food["name"])  # prioritise prefix matches
            elif partial in name:
                results.append(food["name"])
            if len(results) >= limit:
                break
        return results[:limit]
