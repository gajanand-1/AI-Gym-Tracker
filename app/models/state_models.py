"""
app/models/state_models.py
─────────────────────────────────────────────
LangGraph state schema.
GymTrackerState is the single source of truth passed through every node.

NOTE: Uses Optional[X] instead of X | None for Python 3.9 compatibility.
"""

from __future__ import annotations

from typing import Annotated, Any, Dict, List, Optional

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


class GymTrackerState(TypedDict):
    """
    The shared state for the GymTracker LangGraph workflow.

    Lifecycle
    ---------
    1.  User input arrives → intent is blank
    2.  intent_agent fills `intent`
    3.  supervisor routes to the correct processing node
    4.  Processing node(s) fill their output fields
    5.  db_agent persists results
    6.  response_agent fills `response`
    7.  The graph returns the final state to the caller
    """

    # ── Identity ─────────────────────────────
    user_id: int                         # always 1 in single-user mode
    session_id: str                      # UUID per UI session

    # ── Conversation ─────────────────────────
    # Annotated with add_messages so LangGraph appends (not replaces) messages
    messages: Annotated[List[BaseMessage], add_messages]

    # ── Routing ──────────────────────────────
    # One of: food_text | food_image | water | weight | goal_set | query
    intent: str

    # ── Food logging ─────────────────────────
    # List of dicts matching FoodItem schema (kept as dicts for serialisability)
    food_items: List[Any]

    # ── Vision / Image ───────────────────────
    image_path: Optional[str]            # local filesystem path
    image_base64: Optional[str]          # base64-encoded image for Groq

    # Set to True after the user confirms the editable quantity table
    confirmed_quantities: bool

    # ── Nutrition result ─────────────────────
    # Dict matching NutritionResult schema
    nutrition_result: Optional[Any]

    # ── Water ────────────────────────────────
    water_amount_ml: Optional[float]

    # ── Weight ───────────────────────────────
    weight_kg: Optional[float]
    weight_date: Optional[str]           # ISO 8601 date string

    # ── Goal setting ─────────────────────────
    goal_data: Optional[Any]

    # ── Final output ─────────────────────────
    response: str                        # human-readable answer shown in UI
    error: Optional[str]                 # non-None means something went wrong

    # ── Internal routing hint ────────────────
    # Some nodes set this to tell the supervisor where to go next
    next_node: str
