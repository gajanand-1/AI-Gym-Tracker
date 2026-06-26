"""
app/tools/openfoodfacts_tool.py
─────────────────────────────────────────────
OpenFoodFacts API client — cascade layer 2.
No API key required. Best for packaged/branded foods.

API: https://world.openfoodfacts.org/api/v2/search
"""

from __future__ import annotations

import logging
from typing import Any

import httpx

from app import config
from app.models.food_models import NutritionInfo

logger = logging.getLogger(__name__)

OFF_SEARCH_URL = "https://world.openfoodfacts.org/cgi/search.pl"
OFF_HEADERS = {
    "User-Agent": config.OFF_USER_AGENT,
}


def _extract_nutriments(product: dict[str, Any]) -> dict[str, float] | None:
    """
    Extract 100g nutritional values from an OpenFoodFacts product.
    Returns None if critical values (calories) are missing.
    """
    nm = product.get("nutriments", {})

    calories = nm.get("energy-kcal_100g") or nm.get("energy_100g")
    if calories is None:
        return None

    # energy_100g may be in kJ; convert if needed
    if nm.get("energy-kcal_100g") is None and nm.get("energy_100g"):
        calories = round(float(nm["energy_100g"]) / 4.184, 1)

    return {
        "calories": round(float(calories), 1),
        "protein_g": round(float(nm.get("proteins_100g", 0) or 0), 2),
        "carbs_g": round(float(nm.get("carbohydrates_100g", 0) or 0), 2),
        "fat_g": round(float(nm.get("fat_100g", 0) or 0), 2),
        "fiber_g": round(float(nm.get("fiber_100g", 0) or 0), 2),
        "sodium_mg": round(float(nm.get("sodium_100g", 0) or 0) * 1000, 1),  # g → mg
    }


def _product_confidence(product: dict[str, Any]) -> float:
    """
    Score a product's reliability based on completeness signals.
    """
    score = 0.60  # base

    # Nutriscore / completeness hints from OFF
    completeness = product.get("completeness", 0) or 0
    if completeness > 0.8:
        score += 0.10
    elif completeness > 0.5:
        score += 0.05

    # Penalise if missing key macros
    nm = product.get("nutriments", {})
    missing = sum(
        1 for k in ("proteins_100g", "carbohydrates_100g", "fat_100g")
        if not nm.get(k)
    )
    score -= missing * 0.05

    return round(min(max(score, 0.40), 0.85), 2)


async def search_openfoodfacts(
    food_name: str,
    quantity_g: float = 100.0,
) -> NutritionInfo | None:
    """
    Search OpenFoodFacts for nutritional data.
    Returns NutritionInfo scaled to quantity_g, or None on failure.
    """
    params = {
        "search_terms": food_name,
        "search_simple": 1,
        "action": "process",
        "json": 1,
        "page_size": 5,
        "fields": "product_name,nutriments,completeness,nutriscore_grade",
    }

    try:
        async with httpx.AsyncClient(timeout=10.0, headers=OFF_HEADERS) as client:
            response = await client.get(OFF_SEARCH_URL, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.TimeoutException:
        logger.warning("OpenFoodFacts timeout for: %s", food_name)
        return None
    except Exception as e:
        logger.warning("OpenFoodFacts error: %s", e)
        return None

    products = data.get("products", [])
    if not products:
        logger.debug("OpenFoodFacts: no results for '%s'", food_name)
        return None

    # Pick the best product (most complete nutrient data)
    best = None
    best_nutrients = None
    for product in products:
        nutrients = _extract_nutriments(product)
        if nutrients and nutrients["calories"] > 0:
            best = product
            best_nutrients = nutrients
            break

    if best is None or best_nutrients is None:
        logger.debug("OpenFoodFacts: products found but no usable nutrient data for '%s'", food_name)
        return None

    confidence = _product_confidence(best)
    scale = quantity_g / 100.0

    info = NutritionInfo(
        food_name=food_name,
        quantity_g=quantity_g,
        calories=round(best_nutrients["calories"] * scale, 1),
        protein_g=round(best_nutrients["protein_g"] * scale, 2),
        carbs_g=round(best_nutrients["carbs_g"] * scale, 2),
        fat_g=round(best_nutrients["fat_g"] * scale, 2),
        fiber_g=round(best_nutrients["fiber_g"] * scale, 2),
        sodium_mg=round(best_nutrients["sodium_mg"] * scale, 1),
        nutrition_source="OpenFoodFacts",
        confidence=confidence,
    )

    logger.info(
        "OFF hit: '%s' → %.0f kcal / %.0fg (conf: %.2f)",
        food_name, info.calories, quantity_g, confidence,
    )
    return info
