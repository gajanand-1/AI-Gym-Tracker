"""
app/agents/vision_agent.py
─────────────────────────────────────────────
Processes food images using Groq Llama 4 Scout.
Populates food_items for downstream nutrition lookup.

Note: Human-in-the-loop confirmation (editable table) is handled
at the Streamlit UI layer (image_logger.py), NOT inside this node.
This node runs AFTER the user has confirmed/edited quantities.
"""

from __future__ import annotations

import logging

from app import config
from app.models.food_models import FoodItem
from app.models.state_models import GymTrackerState
from app.services.vision_service import VisionService
from app.utils.date_utils import meal_time_label

logger = logging.getLogger(__name__)


async def vision_node(state: GymTrackerState) -> dict:
    """
    LangGraph node: detect food items in an image.

    Reads:  state.image_path or state.image_base64
            state.confirmed_quantities (if True, food_items already set by UI)
    Writes: state.food_items (detected items or UI-confirmed items)
            state.next_node
    """
    # If the user already confirmed/edited quantities in the UI,
    # food_items is already populated — skip detection
    if state.get("confirmed_quantities") and state.get("food_items"):
        logger.info("Vision: quantities already confirmed by user — skipping re-detection")
        return {
            "next_node": "nutrition",
            "error": None,
        }

    image_source = state.get("image_base64") or state.get("image_path")

    if not image_source:
        return {
            "food_items": [],
            "next_node": "response",
            "error": "No image provided",
            "response": "Please upload a food image to use image-based logging.",
        }

    meal_type = meal_time_label()

    try:
        result = await VisionService.detect_foods(image_source, meal_type=meal_type)

        if result.get("error"):
            return {
                "food_items": [],
                "next_node": "response",
                "error": result["error"],
                "response": f"Image analysis failed: {result['error']}. Please try again or log manually.",
            }

        detected_items = result.get("items", [])
        detected_meal_type = result.get("meal_type", meal_type)

        if not detected_items:
            return {
                "food_items": [],
                "next_node": "response",
                "error": None,
                "response": (
                    "I couldn't identify any food in this image. "
                    "The image may be unclear or not show food. "
                    "Try uploading a clearer photo or log manually."
                ),
            }

        logger.info(
            "Vision detected %d items. Scene: %s",
            len(detected_items),
            result.get("scene_description", ""),
        )

        # Store detected items in state — UI will show editable table
        # food_items stores raw dicts; confirmed_quantities = False signals UI confirmation needed
        food_items = [
            {
                "name": item["name"],
                "quantity_g": item.get("quantity_g"),
                "quantity_desc": item.get("quantity_desc"),
                "meal_type": detected_meal_type,
                "source": "image",
                "confidence": item.get("confidence", 0.7),
            }
            for item in detected_items
        ]

        return {
            "food_items": food_items,
            "confirmed_quantities": False,   # UI must confirm
            "next_node": "nutrition",        # will be skipped until confirmed
            "error": None,
            # Store scene info for UI display
            "response": result.get("scene_description", "Food detected in image."),
        }

    except Exception as e:
        logger.error("Vision node error: %s", e)
        return {
            "food_items": [],
            "next_node": "response",
            "error": f"Vision error: {e}",
            "response": "Sorry, image analysis failed. Please try again.",
        }
