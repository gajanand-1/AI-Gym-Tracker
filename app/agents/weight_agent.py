"""
app/agents/weight_agent.py
─────────────────────────────────────────────
Extracts body weight + date from user message.
Uses LLM for accurate parsing (handles kg/lbs, relative dates).
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq

from app import config
from app.models.state_models import GymTrackerState
from app.prompts.weight_prompts import WEIGHT_EXTRACT_EXAMPLES, WEIGHT_EXTRACT_SYSTEM
from app.utils.date_utils import today_str
from app.utils.helpers import extract_json_block, safe_json_loads
from app.tools.weight_tools import parse_weight_from_text

logger = logging.getLogger(__name__)


def _latest_human_message(state: GymTrackerState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


async def weight_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: extract weight + date from message.

    Reads:  state.messages
    Writes: state.weight_kg, state.weight_date, state.next_node
    """
    user_message = _latest_human_message(state)

    if not user_message.strip():
        return {"weight_kg": None, "next_node": "response", "error": "Empty message"}

    # ── Fast parse: regex-based weight extraction ─────────────────────────────
    quick_kg, _ = parse_weight_from_text(user_message)
    if quick_kg and 20 <= quick_kg <= 500:
        logger.info("Weight (fast-parse): %.1f kg", quick_kg)
        return {
            "weight_kg": quick_kg,
            "weight_date": today_str(),
            "next_node": "db",
            "error": None,
        }

    # ── LLM parsing ───────────────────────────────────────────────────────────
    try:
        llm = ChatGroq(
            model=config.FAST_MODEL,
            temperature=0.0,
            api_key=config.GROQ_API_KEY,
        )

        messages = [
            {"role": "system", "content": WEIGHT_EXTRACT_SYSTEM},
            *WEIGHT_EXTRACT_EXAMPLES,
            {"role": "user", "content": user_message},
        ]

        response = await llm.ainvoke(messages)
        raw = response.content
        data = safe_json_loads(extract_json_block(raw), {})

        if "error" in data or not data.get("weight_kg"):
            return {
                "weight_kg": None,
                "next_node": "response",
                "error": None,
                "response": (
                    "I couldn't find a weight measurement in your message. "
                    "Try: 'weighed 73.5 kg today' or '162 lbs this morning'."
                ),
            }

        weight_kg = round(float(data["weight_kg"]), 2)
        weight_date = str(data.get("date") or today_str())

        # Sanity check
        if not (20 <= weight_kg <= 500):
            return {
                "weight_kg": None,
                "next_node": "response",
                "error": None,
                "response": f"Weight {weight_kg}kg seems outside the valid range (20–500 kg). Please check your entry.",
            }

        logger.info("Weight (LLM): %.1f kg on %s", weight_kg, weight_date)
        return {
            "weight_kg": weight_kg,
            "weight_date": weight_date,
            "next_node": "db",
            "error": None,
        }

    except Exception as e:
        logger.error("Weight agent error: %s", e)
        return {
            "weight_kg": None,
            "next_node": "response",
            "error": f"Weight parsing error: {e}",
            "response": "Sorry, I couldn't log your weight. Please try again.",
        }
