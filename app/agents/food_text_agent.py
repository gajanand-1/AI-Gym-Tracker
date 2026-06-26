"""
app/agents/food_text_agent.py
─────────────────────────────────────────────
Extracts food items from natural language text.
Uses Groq llama-3.3-70b-versatile for accurate NLP parsing.

Input:  "had 2 rotis with dal makhani and a glass of lassi"
Output: [FoodItem(name="roti", ...), FoodItem(name="dal makhani", ...), ...]
"""

from __future__ import annotations

import logging
from typing import Any

from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq

from app import config
from app.models.food_models import FoodItem
from app.models.state_models import GymTrackerState
from app.prompts.nutrition_prompts import (
    FOOD_EXTRACT_EXAMPLES,
    FOOD_EXTRACT_SYSTEM,
    FOOD_EXTRACT_USER_TEMPLATE,
)
from app.utils.date_utils import meal_time_label
from app.utils.helpers import extract_json_block, safe_json_loads

logger = logging.getLogger(__name__)


def _latest_human_message(state: GymTrackerState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


def _parse_food_items(data: dict[str, Any], fallback_meal_type: str) -> list[dict]:
    """Convert LLM JSON output into a list of food item dicts."""
    items_raw = data.get("items", [])
    meal_type = data.get("meal_type", fallback_meal_type)
    if meal_type not in ("breakfast", "lunch", "dinner", "snack"):
        meal_type = fallback_meal_type

    result = []
    for item in items_raw:
        name = str(item.get("name", "")).strip().lower()
        if not name:
            continue
        result.append({
            "name": name,
            "quantity_g": float(item["quantity_g"]) if item.get("quantity_g") else None,
            "quantity_desc": item.get("quantity_desc"),
            "meal_type": meal_type,
            "source": "text",
        })

    return result


async def food_text_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: extract food items from text.

    Reads:  state.messages (last HumanMessage)
    Writes: state.food_items, state.next_node
    """
    user_message = _latest_human_message(state)
    fallback_meal_type = meal_time_label()

    if not user_message.strip():
        return {
            "food_items": [],
            "next_node": "response",
            "error": "No message to parse",
        }

    try:
        llm = ChatGroq(
            model=config.TEXT_MODEL,
            temperature=0.1,
            api_key=config.GROQ_API_KEY,
        )

        messages = [
            {"role": "system", "content": FOOD_EXTRACT_SYSTEM},
            *FOOD_EXTRACT_EXAMPLES,
            {
                "role": "user",
                "content": FOOD_EXTRACT_USER_TEMPLATE.format(message=user_message),
            },
        ]

        response = await llm.ainvoke(messages)
        raw = response.content

        json_str = extract_json_block(raw)
        data = safe_json_loads(json_str, {})

        food_items = _parse_food_items(data, fallback_meal_type)

        if not food_items:
            logger.warning("No food items extracted from: '%s'", user_message[:80])
            return {
                "food_items": [],
                "next_node": "response",
                "response": (
                    "I couldn't identify any food items in your message. "
                    "Try something like: '2 rotis with dal' or '150g chicken breast'."
                ),
                "error": None,
            }

        logger.info(
            "Food text extracted: %d items from '%s...'",
            len(food_items), user_message[:60],
        )

        return {
            "food_items": food_items,
            "next_node": "nutrition",
            "error": None,
        }

    except Exception as e:
        logger.error("Food text extraction failed: %s", e)
        return {
            "food_items": [],
            "next_node": "response",
            "error": f"Food parsing error: {e}",
            "response": "Sorry, I had trouble parsing your food entry. Please try again.",
        }
