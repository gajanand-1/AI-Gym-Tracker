"""
app/graph/builder.py
─────────────────────────────────────────────
Constructs the LangGraph StateGraph and wires all nodes + edges.

Graph topology:
  START
    │
    ▼
  intent_node ──(route by intent)──▶  food_text_node ─▶ nutrition_node ─▶ response_node ─▶ END
                                   ▶  vision_node    ─▶ nutrition_node ─▶ response_node
                                   ▶  water_node     ─▶ db_node        ─▶ response_node
                                   ▶  weight_node    ─▶ db_node        ─▶ response_node
                                   ▶  coach_node     ─▶ db_node        ─▶ response_node
                                                      └─▶ response_node (direct)
"""

from __future__ import annotations

import logging
from typing import Any

from langgraph.graph import END, START, StateGraph

from app.agents.coach_agent import coach_node
from app.agents.db_agent import db_node
from app.agents.food_text_agent import food_text_node
from app.agents.intent_agent import intent_node
from app.agents.nutrition_agent import nutrition_node
from app.agents.response_agent import response_node
from app.agents.vision_agent import vision_node
from app.agents.water_agent import water_node
from app.agents.weight_agent import weight_node
from app.models.state_models import GymTrackerState

logger = logging.getLogger(__name__)


# ── Routing functions (used as conditional edge callbacks) ────────────────────

def _route_after_intent(state: GymTrackerState) -> str:
    """Route from intent_node → appropriate processing node."""
    next_n = state.get("next_node", "coach")
    mapping = {
        "food_text": "food_text_node",
        "vision":    "vision_node",
        "water":     "water_node",
        "weight":    "weight_node",
        "coach":     "coach_node",
        "response":  "response_node",  # edge case: intent failed
    }
    route = mapping.get(next_n, "coach_node")
    logger.debug("Route after intent: next_node='%s' → '%s'", next_n, route)
    return route


def _route_after_processing(state: GymTrackerState) -> str:
    """
    Route from food_text_node / vision_node.
    Goes to nutrition_node if food_items present, else response_node.
    """
    next_n = state.get("next_node", "")
    if next_n == "nutrition" and state.get("food_items"):
        return "nutrition_node"
    return "response_node"


def _route_after_data_node(state: GymTrackerState) -> str:
    """
    Route from water_node / weight_node / coach_node / db_node.
    Most go to db_node or response_node based on next_node.
    """
    next_n = state.get("next_node", "response")
    if next_n == "db":
        return "db_node"
    return "response_node"


def _route_after_nutrition(state: GymTrackerState) -> str:
    """Nutrition always goes to response (data already saved in service)."""
    return "response_node"


def _route_after_db(state: GymTrackerState) -> str:
    """DB node always flows to response_node."""
    return "response_node"


# ── Graph constructor ─────────────────────────────────────────────────────────

def build_graph(checkpointer: Any = None) -> Any:
    """
    Build and compile the GymTracker LangGraph.

    Args:
        checkpointer: LangGraph checkpointer for conversation memory.
                      Pass MemorySaver() for in-memory, or SqliteSaver for persistent.

    Returns:
        Compiled LangGraph application.
    """
    workflow = StateGraph(GymTrackerState)

    # ── Add all nodes ──────────────────────────────────────────────────────────
    workflow.add_node("intent_node",    intent_node)
    workflow.add_node("food_text_node", food_text_node)
    workflow.add_node("vision_node",    vision_node)
    workflow.add_node("nutrition_node", nutrition_node)
    workflow.add_node("water_node",     water_node)
    workflow.add_node("weight_node",    weight_node)
    workflow.add_node("coach_node",     coach_node)
    workflow.add_node("db_node",        db_node)
    workflow.add_node("response_node",  response_node)

    # ── Entry point ───────────────────────────────────────────────────────────
    workflow.add_edge(START, "intent_node")

    # ── Conditional: intent → processing node ─────────────────────────────────
    workflow.add_conditional_edges(
        "intent_node",
        _route_after_intent,
        {
            "food_text_node": "food_text_node",
            "vision_node":    "vision_node",
            "water_node":     "water_node",
            "weight_node":    "weight_node",
            "coach_node":     "coach_node",
            "response_node":  "response_node",
        },
    )

    # ── Food text → nutrition or response ─────────────────────────────────────
    workflow.add_conditional_edges(
        "food_text_node",
        _route_after_processing,
        {
            "nutrition_node": "nutrition_node",
            "response_node":  "response_node",
        },
    )

    # ── Vision → nutrition or response ────────────────────────────────────────
    workflow.add_conditional_edges(
        "vision_node",
        _route_after_processing,
        {
            "nutrition_node": "nutrition_node",
            "response_node":  "response_node",
        },
    )

    # ── Nutrition → response (already saved; skip db_node) ────────────────────
    workflow.add_conditional_edges(
        "nutrition_node",
        _route_after_nutrition,
        {"response_node": "response_node"},
    )

    # ── Water → db or response ────────────────────────────────────────────────
    workflow.add_conditional_edges(
        "water_node",
        _route_after_data_node,
        {
            "db_node":       "db_node",
            "response_node": "response_node",
        },
    )

    # ── Weight → db or response ───────────────────────────────────────────────
    workflow.add_conditional_edges(
        "weight_node",
        _route_after_data_node,
        {
            "db_node":       "db_node",
            "response_node": "response_node",
        },
    )

    # ── Coach → db (goal_set) or response (query) ────────────────────────────
    workflow.add_conditional_edges(
        "coach_node",
        _route_after_data_node,
        {
            "db_node":       "db_node",
            "response_node": "response_node",
        },
    )

    # ── DB → response ─────────────────────────────────────────────────────────
    workflow.add_conditional_edges(
        "db_node",
        _route_after_db,
        {"response_node": "response_node"},
    )

    # ── Response → END ────────────────────────────────────────────────────────
    workflow.add_edge("response_node", END)

    # ── Compile ───────────────────────────────────────────────────────────────
    if checkpointer:
        app = workflow.compile(checkpointer=checkpointer)
    else:
        app = workflow.compile()

    logger.info("GymTracker LangGraph compiled successfully.")
    return app
