"""
app/agents/nutrition_agent.py
─────────────────────────────────────────────
Runs the 4-layer nutrition cascade for all food_items in state.
Aggregates into a NutritionResult and stages it for db_agent.
"""

from __future__ import annotations

import logging

from app.models.food_models import FoodItem, NutritionResult
from app.models.state_models import GymTrackerState
from app.services.nutrition_service import NutritionService

logger = logging.getLogger(__name__)


async def nutrition_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: run nutrition cascade for all food items.

    Reads:  state.food_items (list of dicts)
    Writes: state.nutrition_result (dict), state.next_node
    """
    raw_items = state.get("food_items", [])

    if not raw_items:
        logger.warning("nutrition_node called with empty food_items")
        return {
            "nutrition_result": None,
            "next_node": "response",
            "error": "No food items to process",
            "response": "No food items found to calculate nutrition for.",
        }

    # Convert raw dicts back to FoodItem objects
    food_items: list[FoodItem] = []
    meal_type = "snack"

    for item in raw_items:
        try:
            fi = FoodItem(
                name=item["name"],
                quantity_g=item.get("quantity_g"),
                quantity_desc=item.get("quantity_desc"),
                meal_type=item.get("meal_type", "snack"),
                source=item.get("source", "text"),
            )
            food_items.append(fi)
            if fi.meal_type != "snack":
                meal_type = fi.meal_type
        except Exception as e:
            logger.warning("Skipping invalid food item %s: %s", item, e)
            continue

    if not food_items:
        return {
            "nutrition_result": None,
            "next_node": "response",
            "error": "All food items were invalid",
        }

    user_id = state.get("user_id", 1)
    image_path = state.get("image_path")

    try:
        result = await NutritionService.process_food_items(
            food_items=food_items,
            user_id=user_id,
            meal_type=meal_type,
            image_path=image_path,
            save_to_db=True,  # db_agent will also update summary
        )

        logger.info(
            "Nutrition node: %.0f kcal P:%.0fg C:%.0fg F:%.0fg meal_id=%s",
            result.total_calories, result.total_protein,
            result.total_carbs, result.total_fat,
            result.meal_id,
        )

        return {
            "nutrition_result": result.to_dict(),
            "next_node": "response",   # skip db_node (already saved in service)
            "error": None,
        }

    except Exception as e:
        logger.error("Nutrition node failed: %s", e)
        return {
            "nutrition_result": None,
            "next_node": "response",
            "error": f"Nutrition calculation error: {e}",
            "response": "I had trouble calculating nutrition for your meal. Please try again.",
        }
