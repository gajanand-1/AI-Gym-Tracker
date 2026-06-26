"""
app/agents/supervisor.py
─────────────────────────────────────────────
Routing function used as a conditional edge in the LangGraph.
Reads state.next_node (set by intent_agent) and returns
the name of the next graph node to execute.
"""

from __future__ import annotations

import logging

from app.models.state_models import GymTrackerState

logger = logging.getLogger(__name__)

# Map of next_node values → actual graph node names
_ROUTE_MAP: dict[str, str] = {
    "food_text":  "food_text_node",
    "vision":     "vision_node",
    "water":      "water_node",
    "weight":     "weight_node",
    "nutrition":  "nutrition_node",
    "db":         "db_node",
    "coach":      "coach_node",
    "response":   "response_node",
}

_DEFAULT_ROUTE = "coach_node"


def route_intent(state: GymTrackerState) -> str:
    """
    LangGraph conditional edge function.
    Called after intent_node. Returns the name of the next node.

    This function is passed to add_conditional_edges() in graph/builder.py.
    """
    next_node = state.get("next_node", "coach")
    route = _ROUTE_MAP.get(next_node, _DEFAULT_ROUTE)

    logger.debug("Supervisor routing: '%s' → '%s'", next_node, route)
    return route


def route_after_processing(state: GymTrackerState) -> str:
    """
    Conditional edge called after a processing node (food_text, water, weight).
    Decides whether to go to nutrition_node or directly to db_node.
    """
    intent = state.get("intent", "query")
    food_items = state.get("food_items", [])

    # Food intents need nutrition lookup
    if intent in ("food_text", "food_image") and food_items:
        return "nutrition_node"

    # All other intents go directly to DB
    return "db_node"


def route_after_nutrition(state: GymTrackerState) -> str:
    """
    Conditional edge called after nutrition_node.
    Always routes to db_node (nutrition result needs saving).
    """
    return "db_node"


def route_after_db(state: GymTrackerState) -> str:
    """
    Conditional edge called after db_node.
    Always routes to response_node.
    """
    return "response_node"
