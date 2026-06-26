"""
app/graph/state.py
─────────────────────────────────────────────
State factory helpers for the LangGraph workflow.
The actual TypedDict lives in app/models/state_models.py;
this module provides initialisation utilities.
"""

from __future__ import annotations

from langchain_core.messages import HumanMessage, SystemMessage

from app import config
from app.models.state_models import GymTrackerState
from app.utils.helpers import new_session_id

# Re-export for convenience
__all__ = ["GymTrackerState", "make_initial_state", "make_state_with_image"]

_SYSTEM_PROMPT = (
    "You are an AI fitness and nutrition tracking assistant. "
    "Help the user log meals, water, weight, set goals, and get coaching insights."
)


def make_initial_state(
    user_message: str,
    user_id: int | None = None,
    session_id: str | None = None,
) -> GymTrackerState:
    """
    Create a fresh GymTrackerState for a text-based user message.

    Args:
        user_message: The user's typed message.
        user_id:      Defaults to config.DEFAULT_USER_ID (1).
        session_id:   Defaults to a new UUID.
    """
    uid = user_id or config.DEFAULT_USER_ID
    sid = session_id or new_session_id()

    return GymTrackerState(
        user_id=uid,
        session_id=sid,
        messages=[HumanMessage(content=user_message)],
        intent="",
        food_items=[],
        image_path=None,
        image_base64=None,
        confirmed_quantities=False,
        nutrition_result=None,
        water_amount_ml=None,
        weight_kg=None,
        weight_date=None,
        goal_data=None,
        response="",
        error=None,
        next_node="",
    )


def make_state_with_image(
    image_path: str,
    image_base64: str | None = None,
    user_message: str = "What food is in this image?",
    meal_type: str = "snack",
    user_id: int | None = None,
    session_id: str | None = None,
    confirmed_items: list[dict] | None = None,
) -> GymTrackerState:
    """
    Create a GymTrackerState for an image-based food log.

    If confirmed_items is provided (user edited the quantity table),
    food_items is pre-populated and confirmed_quantities=True.
    """
    uid = user_id or config.DEFAULT_USER_ID
    sid = session_id or new_session_id()

    food_items = confirmed_items or []
    confirmed = bool(confirmed_items)

    return GymTrackerState(
        user_id=uid,
        session_id=sid,
        messages=[HumanMessage(content=user_message)],
        intent="food_image",
        food_items=food_items,
        image_path=image_path,
        image_base64=image_base64,
        confirmed_quantities=confirmed,
        nutrition_result=None,
        water_amount_ml=None,
        weight_kg=None,
        weight_date=None,
        goal_data=None,
        response="",
        error=None,
        next_node="vision" if not confirmed else "nutrition",
    )
