"""
app/tools/usda_tool.py
─────────────────────────────────────────────
USDA FoodData Central API client.
Cascade layer 1 — most accurate source (~900k+ foods).

Docs: https://fdc.nal.usda.gov/api-guide.html
Free key: https://fdc.nal.usda.gov/api-key-signup.html
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app import config
from app.models.food_models import NutritionInfo

logger = logging.getLogger(__name__)

# ── USDA nutrient IDs ──────────────────────────────────────────────────────────
_NUTRIENT_MAP = {
    1008: "calories",       # Energy (kcal)
    1003: "protein_g",      # Protein
    1005: "carbs_g",        # Carbohydrates, by difference
    1004: "fat_g",          # Total lipid (fat)
    1079: "fiber_g",        # Fiber, total dietary
    1093: "sodium_mg",      # Sodium
}

# ── Data type preference order ─────────────────────────────────────────────────
# SR Legacy and Foundation foods have the most complete nutrient profiles
_PREFERRED_DATA_TYPES = [
    "SR Legacy",
    "Foundation",
    "Survey (FNDDS)",
    "Branded",
]


def _extract_nutrients(food: dict[str, Any]) -> dict[str, float]:
    """Extract key nutrients from a USDA food object."""
    result: dict[str, float] = {
        "calories": 0.0,
        "protein_g": 0.0,
        "carbs_g": 0.0,
        "fat_g": 0.0,
        "fiber_g": 0.0,
        "sodium_mg": 0.0,
    }

    for nutrient in food.get("foodNutrients", []):
        nutrient_id = nutrient.get("nutrientId") or nutrient.get("nutrient", {}).get("id")
        value = nutrient.get("value") or nutrient.get("amount", 0)

        if nutrient_id in _NUTRIENT_MAP and value is not None:
            field = _NUTRIENT_MAP[nutrient_id]
            result[field] = round(float(value), 2)

    return result


def _confidence_for_type(data_type: str | None) -> float:
    """Higher confidence for curated data types."""
    if data_type in ("SR Legacy", "Foundation"):
        return 0.95
    elif data_type == "Survey (FNDDS)":
        return 0.88
    elif data_type == "Branded":
        return 0.85
    return 0.75


def _sort_key(food: dict) -> int:
    """Sort foods by preferred data type."""
    dt = food.get("dataType", "")
    try:
        return _PREFERRED_DATA_TYPES.index(dt)
    except ValueError:
        return len(_PREFERRED_DATA_TYPES)


async def search_usda(
    food_name: str,
    quantity_g: float = 100.0,
) -> NutritionInfo | None:
    """
    Search USDA FoodData Central for nutritional data.

    Returns NutritionInfo scaled to quantity_g, or None if:
    - No API key configured
    - Network error
    - No matching food found
    """
    if not config.USDA_API_KEY:
        logger.debug("USDA_API_KEY not set — skipping USDA lookup")
        return None

    url = f"{config.USDA_BASE_URL}/foods/search"
    params = {
        "query": food_name,
        "api_key": config.USDA_API_KEY,
        "pageSize": config.USDA_PAGE_SIZE,
        "dataType": "SR Legacy,Foundation,Survey (FNDDS),Branded",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException:
        logger.warning("USDA API timeout for query: %s", food_name)
        return None
    except httpx.HTTPStatusError as e:
        logger.warning("USDA API HTTP error %d for query: %s", e.response.status_code, food_name)
        return None
    except Exception as e:
        logger.warning("USDA API error: %s", e)
        return None

    foods = data.get("foods", [])
    if not foods:
        logger.debug("USDA: no results for '%s'", food_name)
        return None

    # Sort by preferred data type and pick the best match
    foods_sorted = sorted(foods, key=_sort_key)
    best = foods_sorted[0]

    nutrients = _extract_nutrients(best)
    confidence = _confidence_for_type(best.get("dataType"))

    # Values from USDA are per 100g; scale to requested quantity
    scale = quantity_g / 100.0

    info = NutritionInfo(
        food_name=food_name,
        quantity_g=quantity_g,
        calories=round(nutrients["calories"] * scale, 1),
        protein_g=round(nutrients["protein_g"] * scale, 2),
        carbs_g=round(nutrients["carbs_g"] * scale, 2),
        fat_g=round(nutrients["fat_g"] * scale, 2),
        fiber_g=round(nutrients["fiber_g"] * scale, 2),
        sodium_mg=round(nutrients["sodium_mg"] * scale, 1),
        nutrition_source="USDA",
        confidence=confidence,
    )

    logger.info(
        "USDA hit: '%s' → %.0f kcal / %.0fg (source: %s, conf: %.2f)",
        food_name, info.calories, quantity_g,
        best.get("dataType", "?"), confidence,
    )
    return info
