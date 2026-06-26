"""
app/agents/intent_agent.py
─────────────────────────────────────────────
Classifies the user's latest message into one of 6 intents.
First node in every graph execution.

Intents: food_text | food_image | water | weight | goal_set | query
Model: llama3-8b-8192 (fast, lightweight classification)
"""

from __future__ import annotations

import logging

from langchain_core.messages import AIMessage, HumanMessage
from langchain_groq import ChatGroq

from app import config
from app.models.state_models import GymTrackerState
from app.prompts.intent_prompts import (
    INTENT_EXAMPLES,
    INTENT_SYSTEM_PROMPT,
    INTENT_USER_TEMPLATE,
)
from app.utils.helpers import extract_json_block, safe_json_loads

logger = logging.getLogger(__name__)

_VALID_INTENTS = {"food_text", "food_image", "water", "weight", "goal_set", "query"}


def _latest_human_message(state: GymTrackerState) -> str:
    """Extract the most recent HumanMessage content from state.messages."""
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


async def intent_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: classify user intent.

    Reads:  state.messages (last HumanMessage)
    Writes: state.intent, state.next_node
    """
    user_message = _latest_human_message(state)

    # Fast-path: if image is already in state, intent is food_image
    if state.get("image_path") or state.get("image_base64"):
        logger.info("Intent fast-path: food_image (image in state)")
        return {
            "intent": "food_image",
            "next_node": "vision",
            "error": None,
        }

    if not user_message.strip():
        return {
            "intent": "query",
            "next_node": "coach",
            "error": "Empty message received",
        }

    try:
        llm = ChatGroq(
            model=config.FAST_MODEL,
            temperature=0.0,
            api_key=config.GROQ_API_KEY,
        )

        # Build messages: system + few-shot examples + actual query
        messages = [
            {"role": "system", "content": INTENT_SYSTEM_PROMPT},
            *INTENT_EXAMPLES,
            {
                "role": "user",
                "content": INTENT_USER_TEMPLATE.format(message=user_message),
            },
        ]

        response = await llm.ainvoke(messages)
        raw = response.content

        json_str = extract_json_block(raw)
        data = safe_json_loads(json_str, {})
        intent = data.get("intent", "query")

        if intent not in _VALID_INTENTS:
            logger.warning("LLM returned unknown intent '%s' — defaulting to query", intent)
            intent = "query"

        logger.info(
            "Intent classified: '%s' (conf=%.2f) for message: '%s...'",
            intent,
            float(data.get("confidence", 0.9)),
            user_message[:60],
        )

        # Map intent to next node name
        next_node_map = {
            "food_text": "food_text",
            "food_image": "vision",
            "water": "water",
            "weight": "weight",
            "goal_set": "coach",   # coach handles goal parsing + saving
            "query": "coach",
        }

        return {
            "intent": intent,
            "next_node": next_node_map.get(intent, "coach"),
            "error": None,
        }

    except Exception as e:
        logger.error("Intent classification failed: %s", e)
        return {
            "intent": "query",
            "next_node": "coach",
            "error": f"Intent error: {e}",
        }
