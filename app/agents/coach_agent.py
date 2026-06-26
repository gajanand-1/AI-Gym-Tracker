"""
app/agents/coach_agent.py
─────────────────────────────────────────────
AI fitness & nutrition coach.
Handles: general queries, insights, summaries, goal parsing.
Uses llama-3.3-70b-versatile for highest quality reasoning.
"""

from __future__ import annotations

import logging

from langchain_core.messages import HumanMessage
from langchain_groq import ChatGroq

from app import config
from app.models.state_models import GymTrackerState
from app.prompts.coach_prompts import (
    COACH_CONTEXT_TEMPLATE,
    COACH_NO_DATA_PROMPT,
    COACH_SYSTEM_PROMPT,
    GOAL_AGENT_SYSTEM,
)
from app.services.summary_service import SummaryService
from app.utils.helpers import extract_json_block, safe_json_loads

logger = logging.getLogger(__name__)


def _latest_human_message(state: GymTrackerState) -> str:
    for msg in reversed(state.get("messages", [])):
        if isinstance(msg, HumanMessage):
            return str(msg.content)
    return ""


async def _parse_goal(user_message: str) -> dict | None:
    """Use LLM to extract goal data from a goal_set message."""
    try:
        llm = ChatGroq(
            model=config.FAST_MODEL,
            temperature=0.0,
            api_key=config.GROQ_API_KEY,
        )
        response = await llm.ainvoke([
            {"role": "system", "content": GOAL_AGENT_SYSTEM},
            {"role": "user", "content": user_message},
        ])
        data = safe_json_loads(extract_json_block(response.content), {})
        if data.get("type") and data["type"] != "unknown":
            return data
    except Exception as e:
        logger.warning("Goal parsing failed: %s", e)
    return None


async def coach_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: AI coaching, query answering, goal parsing.

    Reads:  state.messages, state.intent, state.user_id
    Writes: state.response, state.goal_data (if goal_set), state.next_node
    """
    intent = state.get("intent", "query")
    user_id = state.get("user_id", 1)
    user_message = _latest_human_message(state)

    updates: dict = {}

    # ── Goal parsing ──────────────────────────────────────────────────────────
    if intent == "goal_set":
        goal_data = await _parse_goal(user_message)
        if goal_data:
            updates["goal_data"] = goal_data
            updates["next_node"] = "db"
            # Generate confirmation message after DB save
            logger.info("Goal parsed: %s", goal_data)
            # response_node will handle the confirmation message
            return updates
        else:
            updates["response"] = (
                "I couldn't understand that goal. Try something like:\n"
                "• 'Set my calorie goal to 1800'\n"
                "• 'My target weight is 65kg'\n"
                "• 'I am 175cm tall, 28 years old, moderately active'"
            )
            updates["next_node"] = "response"
            return updates

    # ── Build context for coach ───────────────────────────────────────────────
    try:
        ctx = SummaryService.build_coach_context(user_id)
        has_data = ctx.get("calories_eaten", 0) > 0 or ctx.get("days_tracked", 0) > 0
    except Exception as e:
        logger.warning("Could not build coach context: %s", e)
        ctx = {}
        has_data = False

    # ── Call Coach LLM ────────────────────────────────────────────────────────
    try:
        llm = ChatGroq(
            model=config.TEXT_MODEL,
            temperature=0.3,
            api_key=config.GROQ_API_KEY,
        )

        if has_data:
            context_str = COACH_CONTEXT_TEMPLATE.format(**ctx)
        else:
            context_str = COACH_NO_DATA_PROMPT

        response = await llm.ainvoke([
            {"role": "system", "content": COACH_SYSTEM_PROMPT},
            {"role": "user", "content": context_str if not has_data else
             COACH_CONTEXT_TEMPLATE.format(**ctx)},
        ])

        coach_response = response.content.strip()

        logger.info("Coach response generated (%d chars) for intent=%s", len(coach_response), intent)

        return {
            **updates,
            "response": coach_response,
            "next_node": "response",
            "error": None,
        }

    except Exception as e:
        logger.error("Coach agent error: %s", e)
        return {
            **updates,
            "response": (
                "I'm having trouble connecting to the AI right now. "
                "Please check your GROQ_API_KEY and try again."
            ),
            "next_node": "response",
            "error": f"Coach error: {e}",
        }
