"""
app/services/nutrition_service.py
─────────────────────────────────────────────
Orchestrates the full food logging pipeline:
  1. Takes a list of FoodItems
  2. Runs the 4-layer nutrition cascade for each
  3. Aggregates into a NutritionResult
  4. Persists meal + items to DB
  5. Updates daily summary cache
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime

from app.models.food_models import FoodItem, NutritionInfo, NutritionResult
from app.tools.db_tools import (
    add_meal_items,
    create_meal,
    _recompute_daily_summary,
)
from app.tools.nutrition_cascade import get_nutrition
from app.utils.date_utils import today_str

logger = logging.getLogger(__name__)


class NutritionService:
    """Stateless service — all methods are class methods."""

    @classmethod
    async def process_food_items(
        cls,
        food_items: list[FoodItem],
        user_id: int = 1,
        meal_type: str = "snack",
        image_path: str | None = None,
        notes: str | None = None,
        save_to_db: bool = True,
    ) -> NutritionResult:
        """
        Main entry point: process a list of FoodItems → NutritionResult.

        Steps:
        1. Run cascade for each item (in parallel)
        2. Build NutritionResult with totals
        3. Optionally save to DB
        """
        if not food_items:
            return NutritionResult(items=[], meal_type=meal_type)

        # Infer meal_type from items (use first item's meal_type if available)
        resolved_meal_type = meal_type
        for item in food_items:
            if item.meal_type and item.meal_type != "snack":
                resolved_meal_type = item.meal_type
                break

        # Run cascade in parallel for all items
        logger.info(
            "Processing %d food items for user=%d meal=%s",
            len(food_items), user_id, resolved_meal_type,
        )

        nutrition_infos = await cls._cascade_all(food_items)

        # Build the aggregated result
        result = NutritionResult(
            items=nutrition_infos,
            meal_type=resolved_meal_type,
        )

        if save_to_db:
            meal_id = cls._save_meal(
                user_id=user_id,
                result=result,
                image_path=image_path,
                notes=notes,
            )
            result = result.model_copy(update={"meal_id": meal_id})
            # Refresh daily summary cache
            _recompute_daily_summary(user_id, today_str())

        logger.info(
            "Nutrition processed: %.0f kcal | P:%.0fg C:%.0fg F:%.0fg",
            result.total_calories, result.total_protein,
            result.total_carbs, result.total_fat,
        )
        return result

    @classmethod
    async def _cascade_all(cls, food_items: list[FoodItem]) -> list[NutritionInfo]:
        """Run the 4-layer cascade for all items concurrently."""
        tasks = [
            get_nutrition(
                food_name=item.name,
                quantity_g=item.quantity_g,
                quantity_desc=item.quantity_desc,
            )
            for item in food_items
        ]
        return list(await asyncio.gather(*tasks))

    @classmethod
    def _save_meal(
        cls,
        user_id: int,
        result: NutritionResult,
        image_path: str | None,
        notes: str | None,
    ) -> int:
        """Create meal + items in DB and return meal_id."""
        meal_id = create_meal(
            user_id=user_id,
            meal_type=result.meal_type,
            image_path=image_path,
            notes=notes,
        )
        add_meal_items(meal_id, result)
        return meal_id

    @staticmethod
    def format_result_summary(result: NutritionResult) -> str:
        """Format NutritionResult as a readable summary string."""
        lines = [f"**{result.meal_type.title()} logged** ✅\n"]
        for item in result.items:
            conf_note = " ⚠️ *estimate*" if item.low_confidence else ""
            qty = f"{item.quantity_g:.0f}g" if item.quantity_g else "?"
            lines.append(
                f"• **{item.food_name.title()}** ({qty}) — "
                f"{item.calories:.0f} kcal | "
                f"P:{item.protein_g:.0f}g C:{item.carbs_g:.0f}g F:{item.fat_g:.0f}g"
                f"{conf_note}"
            )

        lines.append(
            f"\n**Total: {result.total_calories:.0f} kcal** | "
            f"Protein: {result.total_protein:.0f}g | "
            f"Carbs: {result.total_carbs:.0f}g | "
            f"Fat: {result.total_fat:.0f}g"
        )

        if result.has_low_confidence_items():
            lines.append(
                "\n⚠️ *Some values are AI estimates — "
                "actual nutrition may vary.*"
            )
        return "\n".join(lines)
