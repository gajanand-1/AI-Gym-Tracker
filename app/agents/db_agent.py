"""
app/agents/db_agent.py
─────────────────────────────────────────────
Persistence layer node. Saves water/weight/goal data to SQLite.
(Food/nutrition is already saved by nutrition_node via NutritionService.)
"""

from __future__ import annotations

import logging

from app.models.state_models import GymTrackerState
from app.tools.db_tools import (
    get_daily_goals,
    log_water,
    log_weight,
    save_weight_goal,
    update_daily_goals,
    update_user,
)
from app.utils.helpers import safe_json_loads

logger = logging.getLogger(__name__)


async def db_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: persist data based on intent.

    Reads:  state.intent, state.water_amount_ml, state.weight_kg,
            state.weight_date, state.goal_data, state.user_id
    Writes: state.next_node (always "response")
    """
    intent = state.get("intent", "query")
    user_id = state.get("user_id", 1)
    updates: dict = {}

    try:
        # ── Water ─────────────────────────────────────────────────────────────
        if intent == "water":
            amount_ml = state.get("water_amount_ml")
            if amount_ml and amount_ml > 0:
                log_id = log_water(user_id, amount_ml)
                logger.info("DB: water logged %.0fml user=%d id=%d", amount_ml, user_id, log_id)
            else:
                logger.warning("DB: no water_amount_ml in state for water intent")

        # ── Weight ────────────────────────────────────────────────────────────
        elif intent == "weight":
            weight_kg = state.get("weight_kg")
            weight_date = state.get("weight_date")
            if weight_kg:
                log_id = log_weight(user_id, weight_kg, weight_date)
                logger.info("DB: weight logged %.1fkg on %s user=%d", weight_kg, weight_date, user_id)

        # ── Goal setting ──────────────────────────────────────────────────────
        elif intent == "goal_set":
            goal_data = state.get("goal_data") or {}
            if isinstance(goal_data, str):
                goal_data = safe_json_loads(goal_data, {})

            goal_type = goal_data.get("type", "")

            if goal_type == "nutrition_goal":
                nutrition_fields = {
                    k: v for k, v in goal_data.items()
                    if k in ("calories", "protein_g", "carbs_g", "fat_g", "fiber_g", "water_ml")
                    and v is not None
                }
                if nutrition_fields:
                    update_daily_goals(user_id, nutrition_fields)
                    logger.info("DB: nutrition goals updated %s user=%d", nutrition_fields, user_id)

            elif goal_type == "weight_goal":
                target_w = goal_data.get("target_weight")
                if target_w:
                    save_weight_goal(
                        user_id=user_id,
                        target_weight=float(target_w),
                        goal_type=goal_data.get("goal_type", "loss"),
                        target_date=goal_data.get("target_date"),
                    )
                    logger.info("DB: weight goal saved %.1fkg user=%d", target_w, user_id)

            elif goal_type == "profile":
                profile_fields = {
                    k: v for k, v in goal_data.items()
                    if k in ("name", "age", "height_cm", "gender", "activity_level")
                    and v is not None
                }
                if profile_fields:
                    update_user(user_id, profile_fields)
                    logger.info("DB: profile updated %s user=%d", profile_fields, user_id)

        # ── Query / other intents ─────────────────────────────────────────────
        else:
            logger.debug("DB node: no-op for intent '%s'", intent)

    except Exception as e:
        logger.error("DB node error (intent=%s): %s", intent, e)
        updates["error"] = f"Database error: {e}"

    return {
        **updates,
        "next_node": "response",
    }
