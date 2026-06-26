"""
app/agents/response_agent.py
─────────────────────────────────────────────
Final node in every graph execution.
Formats a clean, user-facing response and saves conversation history.
"""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage

from app.models.food_models import NutritionResult
from app.models.state_models import GymTrackerState
from app.services.nutrition_service import NutritionService
from app.services.weight_service import WeightService
from app.tools.db_tools import (
    get_daily_goals,
    get_water_today,
    save_message,
)
from app.tools.weight_tools import compute_analytics
from app.tools.db_tools import get_weight_goal, get_weight_history
from app.utils.helpers import format_calories, format_ml, format_pct

logger = logging.getLogger(__name__)


def _format_water_response(state: GymTrackerState) -> str:
    user_id = state.get("user_id", 1)
    amount_ml = state.get("water_amount_ml", 0) or 0
    total_ml = get_water_today(user_id)
    goals = get_daily_goals(user_id)
    goal_ml = goals.water_ml or 3000

    pct = min(round(total_ml / goal_ml * 100, 0), 100)
    remaining = max(goal_ml - total_ml, 0)

    if pct >= 100:
        return (
            f"💧 Logged **{format_ml(amount_ml)}** of water!\n"
            f"🎉 Daily water goal reached! Total today: **{format_ml(total_ml)}**"
        )
    return (
        f"💧 Logged **{format_ml(amount_ml)}** of water.\n"
        f"Today's total: **{format_ml(total_ml)}** / {format_ml(goal_ml)} "
        f"({pct:.0f}%)\n"
        f"Still need: **{format_ml(remaining)}** more to hit your goal."
    )


def _format_weight_response(state: GymTrackerState) -> str:
    user_id = state.get("user_id", 1)
    weight_kg = state.get("weight_kg")
    weight_date = state.get("weight_date", "today")

    if not weight_kg:
        return "Weight logged ✅"

    history = get_weight_history(user_id, limit=30)
    goal = get_weight_goal(user_id)
    analytics = compute_analytics(history, goal)

    lines = [f"⚖️ **{weight_kg:.1f} kg** logged for {weight_date} ✅"]

    if analytics and len(history) > 1:
        prev = history[1] if len(history) > 1 else None
        if prev:
            change = weight_kg - float(prev["weight_kg"])
            arrow = "📉" if change < 0 else "📈" if change > 0 else "➡️"
            lines.append(f"{arrow} Change from last entry: {change:+.1f} kg")

        if analytics.target_weight:
            lines.append(
                f"🎯 Goal: {analytics.target_weight:.1f} kg "
                f"({analytics.progress_pct:.0f}% there)"
            )
        if analytics.trend:
            lines.append(f"📊 Trend: {analytics.trend.title()}")

    return "\n".join(lines)


def _format_goal_response(state: GymTrackerState) -> str:
    goal_data = state.get("goal_data") or {}
    goal_type = goal_data.get("type", "")

    if goal_type == "nutrition_goal":
        parts = []
        for field, label in [
            ("calories", "Calories"), ("protein_g", "Protein"),
            ("carbs_g", "Carbs"), ("fat_g", "Fat"),
            ("fiber_g", "Fiber"), ("water_ml", "Water"),
        ]:
            if goal_data.get(field):
                unit = "ml" if field == "water_ml" else ("kcal" if field == "calories" else "g")
                parts.append(f"**{label}:** {goal_data[field]}{unit}")
        return "✅ Nutrition goals updated!\n" + "\n".join(parts)

    elif goal_type == "weight_goal":
        tw = goal_data.get("target_weight", "?")
        gt = goal_data.get("goal_type", "loss")
        return f"🎯 Weight goal set! Target: **{tw} kg** ({gt})"

    elif goal_type == "profile":
        return "✅ Profile updated successfully!"

    return "✅ Goal updated!"


async def response_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: format and return the final response.

    Reads:  state.intent, state.response, state.nutrition_result,
            state.water_amount_ml, state.weight_kg, state.goal_data
    Writes: state.response (finalised), state.messages (adds AIMessage)
    """
    intent = state.get("intent", "query")
    existing_response = state.get("response", "")
    error = state.get("error")

    # ── Error case ────────────────────────────────────────────────────────────
    if error and not existing_response:
        final_response = f"⚠️ {error}"

    # ── Already have a response (coach, error paths) ──────────────────────────
    elif existing_response and intent in ("query", "goal_set"):
        final_response = existing_response

    # ── Format by intent ──────────────────────────────────────────────────────
    elif intent in ("food_text", "food_image"):
        nutrition_result_dict = state.get("nutrition_result")
        if nutrition_result_dict:
            try:
                result = NutritionResult(**nutrition_result_dict)
                final_response = NutritionService.format_result_summary(result)
            except Exception:
                final_response = existing_response or "✅ Meal logged successfully!"
        else:
            final_response = existing_response or "✅ Meal logged!"

    elif intent == "water":
        final_response = _format_water_response(state)

    elif intent == "weight":
        final_response = _format_weight_response(state)

    elif intent == "goal_set":
        final_response = _format_goal_response(state)

    else:
        final_response = existing_response or "Done! Let me know if you need anything else."

    # ── Save conversation to DB ───────────────────────────────────────────────
    try:
        user_id = state.get("user_id", 1)
        session_id = state.get("session_id", "default")
        save_message(user_id, session_id, "assistant", final_response)
    except Exception as e:
        logger.warning("Could not save assistant message: %s", e)

    logger.info("Response generated (%d chars) for intent=%s", len(final_response), intent)

    return {
        "response": final_response,
        "messages": [AIMessage(content=final_response)],
        "error": None,
    }
