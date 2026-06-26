"""
app/agents/water_agent.py
─────────────────────────────────────────────
Parses water intake from text, validates, stages for db_agent.
Uses fast llama3-8b-8192 + UnitConverter fallback.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq

from app import config
from app.models.state_models import GymTrackerState
from app.prompts.weight_prompts import WATER_EXTRACT_SYSTEM
from app.tools.water_tools import validate_water_amount
from app.utils.helpers import extract_json_block, safe_json_loads
from app.utils.unit_converter import UnitConverter

logger = logging.getLogger(__name__)


def _latest_human_message(state: GymTrackerState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


async def water_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: extract water amount from message.

    Reads:  state.messages
    Writes: state.water_amount_ml, state.next_node
    """
    user_message = _latest_human_message(state)

    if not user_message.strip():
        return {"water_amount_ml": None, "next_node": "response", "error": "Empty message"}

    # ── Try UnitConverter first (fast, no API call) ───────────────────────────
    quick = UnitConverter.parse_water_text(user_message)
    if quick and quick > 0:
        valid, msg = validate_water_amount(quick)
        if valid:
            logger.info("Water (fast-parse): %.0fml", quick)
            return {
                "water_amount_ml": quick,
                "next_node": "db",
                "error": None,
            }

    # ── Fallback: LLM parsing ─────────────────────────────────────────────────
    try:
        llm = ChatGroq(
            model=config.FAST_MODEL,
            temperature=0.0,
            api_key=config.GROQ_API_KEY,
        )
        response = await llm.ainvoke([
            {"role": "system", "content": WATER_EXTRACT_SYSTEM},
            {"role": "user", "content": user_message},
        ])
        raw = response.content
        data = safe_json_loads(extract_json_block(raw), {})

        if "error" in data:
            return {
                "water_amount_ml": None,
                "next_node": "response",
                "error": None,
                "response": "I couldn't find a water amount in your message. Try: 'drank 2 glasses of water'.",
            }

        amount_ml = float(data.get("amount_ml", 0))
        valid, validation_msg = validate_water_amount(amount_ml)

        if not valid:
            return {
                "water_amount_ml": None,
                "next_node": "response",
                "error": None,
                "response": f"Invalid water amount: {validation_msg}",
            }

        logger.info("Water (LLM parse): %.0fml from '%s'", amount_ml, user_message[:60])
        return {
            "water_amount_ml": amount_ml,
            "next_node": "db",
            "error": None,
        }

    except Exception as e:
        logger.error("Water agent error: %s", e)
        return {
            "water_amount_ml": None,
            "next_node": "response",
            "error": f"Water parsing error: {e}",
            "response": "Sorry, I couldn't log your water. Please try again.",
        }
