"""
app/tools/nutrition_cascade.py
─────────────────────────────────────────────
The 4-layer nutrition cascade. Never fails to return a result.

Layer 1 → USDA FoodData Central       (confidence > 0.80)
Layer 2 → OpenFoodFacts               (confidence > 0.60)
Layer 3 → Indian Food DB (static)     (always available)
Layer 4 → Groq LLM Estimation         (always succeeds, flags low confidence)
"""

from __future__ import annotations

import logging

from app import config
from app.models.food_models import NutritionInfo
from app.tools.indian_food_db import IndianFoodDB
from app.tools.openfoodfacts_tool import search_openfoodfacts
from app.tools.usda_tool import search_usda
from app.utils.unit_converter import UnitConverter

logger = logging.getLogger(__name__)


async def _llm_estimate(food_name: str, quantity_g: float) -> NutritionInfo:
    """
    Layer 4: Use Groq LLM to estimate nutrition.
    Always returns something — the last resort.
    """
    from app import config as cfg
    from langchain_groq import ChatGroq
    from langchain_core.messages import HumanMessage, SystemMessage
    from app.prompts.nutrition_prompts import (
        NUTRITION_ESTIMATE_SYSTEM,
        NUTRITION_ESTIMATE_USER_TEMPLATE,
    )
    from app.utils.helpers import extract_json_block, safe_json_loads

    logger.info("LLM estimate: '%s' %.0fg", food_name, quantity_g)

    try:
        llm = ChatGroq(
            model=cfg.TEXT_MODEL,
            temperature=0.1,
            api_key=cfg.GROQ_API_KEY,
        )
        user_msg = NUTRITION_ESTIMATE_USER_TEMPLATE.format(
            food_name=food_name,
            quantity_g=round(quantity_g, 1),
        )
        response = await llm.ainvoke([
            SystemMessage(content=NUTRITION_ESTIMATE_SYSTEM),
            HumanMessage(content=user_msg),
        ])
        raw = response.content
        json_str = extract_json_block(raw)
        data = safe_json_loads(json_str, {})

        return NutritionInfo(
            food_name=food_name,
            quantity_g=quantity_g,
            calories=float(data.get("calories", 150)),
            protein_g=float(data.get("protein_g", 5)),
            carbs_g=float(data.get("carbs_g", 20)),
            fat_g=float(data.get("fat_g", 5)),
            fiber_g=float(data.get("fiber_g", 1)),
            sodium_mg=float(data.get("sodium_mg", 200)),
            nutrition_source="LLM_Estimate",
            confidence=float(data.get("confidence", 0.45)),
        )
    except Exception as e:
        logger.error("LLM estimation failed for '%s': %s — using generic fallback", food_name, e)
        # Absolute last resort: generic values
        return NutritionInfo(
            food_name=food_name,
            quantity_g=quantity_g,
            calories=round(150 * quantity_g / 100, 1),
            protein_g=round(5.0 * quantity_g / 100, 2),
            carbs_g=round(20.0 * quantity_g / 100, 2),
            fat_g=round(5.0 * quantity_g / 100, 2),
            fiber_g=round(1.5 * quantity_g / 100, 2),
            sodium_mg=round(200.0 * quantity_g / 100, 1),
            nutrition_source="LLM_Estimate",
            confidence=0.20,
        )


async def get_nutrition(
    food_name: str,
    quantity_g: float | None = None,
    quantity_desc: str | None = None,
    default_quantity_g: float = 100.0,
) -> NutritionInfo:
    """
    Main entry point for the nutrition cascade.

    Resolves quantity_g from:
    1. Explicit quantity_g param
    2. quantity_desc parsed by UnitConverter
    3. default_quantity_g (100g)

    Then runs the 4-layer cascade and returns the best result.
    """
    # ── Resolve quantity ─────────────────────────────────────────
    if quantity_g is None or quantity_g <= 0:
        if quantity_desc:
            parsed_g, _ = UnitConverter.parse_quantity(quantity_desc)
            quantity_g = parsed_g if parsed_g else default_quantity_g
        else:
            quantity_g = default_quantity_g

    logger.info("Nutrition cascade: '%s' × %.0fg", food_name, quantity_g)

    # ── Layer 1: USDA ────────────────────────────────────────────
    try:
        result = await search_usda(food_name, quantity_g)
        if result and result.confidence >= config.USDA_CONFIDENCE_THRESHOLD:
            logger.info("  → Layer 1 (USDA) succeeded (conf=%.2f)", result.confidence)
            return result
        elif result:
            logger.debug("  → Layer 1 (USDA) low confidence (%.2f) — trying next", result.confidence)
    except Exception as e:
        logger.warning("  Layer 1 (USDA) exception: %s", e)

    # ── Layer 2: OpenFoodFacts ───────────────────────────────────
    try:
        result = await search_openfoodfacts(food_name, quantity_g)
        if result and result.confidence >= config.OFF_CONFIDENCE_THRESHOLD:
            logger.info("  → Layer 2 (OpenFoodFacts) succeeded (conf=%.2f)", result.confidence)
            return result
        elif result:
            logger.debug("  → Layer 2 (OFF) low confidence (%.2f) — trying next", result.confidence)
    except Exception as e:
        logger.warning("  Layer 2 (OpenFoodFacts) exception: %s", e)

    # ── Layer 3: Indian Food DB ──────────────────────────────────
    try:
        result = IndianFoodDB.lookup(food_name, quantity_g)
        if result:
            logger.info("  → Layer 3 (IndianDB) succeeded (conf=%.2f)", result.confidence)
            return result
    except Exception as e:
        logger.warning("  Layer 3 (IndianDB) exception: %s", e)

    # ── Layer 4: LLM Estimation ──────────────────────────────────
    logger.info("  → Layer 4 (LLM) — all other sources failed")
    return await _llm_estimate(food_name, quantity_g)


async def get_nutrition_batch(
    items: list[dict],
) -> list[NutritionInfo]:
    """
    Run the cascade for a list of food items in parallel.

    items: list of dicts with keys: name, quantity_g (optional), quantity_desc (optional)
    """
    import asyncio

    tasks = [
        get_nutrition(
            food_name=item["name"],
            quantity_g=item.get("quantity_g"),
            quantity_desc=item.get("quantity_desc"),
        )
        for item in items
    ]
    return await asyncio.gather(*tasks)
