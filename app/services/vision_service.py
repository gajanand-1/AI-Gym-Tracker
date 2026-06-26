"""
app/services/vision_service.py
─────────────────────────────────────────────
Image → detected food items pipeline.

Flow:
  1. Load & preprocess image (PIL resize + base64 encode)
  2. Send to Groq Llama 4 Scout with structured vision prompt
  3. Parse JSON response into list of FoodItem dicts
  4. Return items ready for NutritionService
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from app import config
from app.models.food_models import FoodItem
from app.tools.vision_tools import image_to_base64, validate_image

logger = logging.getLogger(__name__)


class VisionService:

    @staticmethod
    async def detect_foods(
        image_source: str | Path | bytes,
        meal_type: str = "snack",
    ) -> dict[str, Any]:
        """
        Run the full vision pipeline on an image.

        Returns:
        {
            "items": [{"name": ..., "quantity_g": ..., "quantity_desc": ..., "confidence": ...}],
            "meal_type": str,
            "scene_description": str,
            "image_quality": str,
            "raw_response": str,
            "error": str | None
        }
        """
        from langchain_groq import ChatGroq
        from langchain_core.messages import HumanMessage, SystemMessage
        from app.prompts.vision_prompts import VISION_SYSTEM_PROMPT, VISION_USER_PROMPT
        from app.utils.helpers import extract_json_block, safe_json_loads

        if not config.GROQ_API_KEY:
            return {
                "items": [],
                "meal_type": meal_type,
                "scene_description": "",
                "image_quality": "unknown",
                "raw_response": "",
                "error": "GROQ_API_KEY not configured",
            }

        # ── Validate if file path ─────────────────────────────────────────
        if isinstance(image_source, (str, Path)):
            valid, msg = validate_image(image_source)
            if not valid:
                return {
                    "items": [],
                    "meal_type": meal_type,
                    "scene_description": "",
                    "image_quality": "poor",
                    "raw_response": "",
                    "error": msg,
                }

        # ── Encode image ──────────────────────────────────────────────────
        try:
            data_uri = image_to_base64(image_source)
        except Exception as e:
            logger.error("Image encoding failed: %s", e)
            return {
                "items": [],
                "meal_type": meal_type,
                "scene_description": "",
                "image_quality": "poor",
                "raw_response": "",
                "error": f"Image encoding failed: {e}",
            }

        # ── Call Groq Vision ──────────────────────────────────────────────
        try:
            llm = ChatGroq(
                model=config.VISION_MODEL,
                temperature=0.1,
                api_key=config.GROQ_API_KEY,
            )
            message = HumanMessage(
                content=[
                    {
                        "type": "image_url",
                        "image_url": {"url": data_uri},
                    },
                    {
                        "type": "text",
                        "text": VISION_USER_PROMPT,
                    },
                ]
            )
            response = await llm.ainvoke([
                SystemMessage(content=VISION_SYSTEM_PROMPT),
                message,
            ])
            raw = response.content

        except Exception as e:
            logger.error("Groq Vision API error: %s", e)
            return {
                "items": [],
                "meal_type": meal_type,
                "scene_description": "",
                "image_quality": "poor",
                "raw_response": str(e),
                "error": f"Vision API error: {e}",
            }

        # ── Parse response ────────────────────────────────────────────────
        json_str = extract_json_block(raw)
        data = safe_json_loads(json_str, {})

        items_raw = data.get("items", [])
        detected_items = []

        for item in items_raw:
            try:
                detected_items.append({
                    "name": str(item.get("name", "unknown food")).lower().strip(),
                    "quantity_g": float(item["quantity_g"]) if item.get("quantity_g") else None,
                    "quantity_desc": item.get("quantity_desc"),
                    "confidence": float(item.get("confidence", 0.7)),
                    "notes": item.get("notes"),
                })
            except (ValueError, TypeError) as e:
                logger.warning("Skipping malformed item %s: %s", item, e)
                continue

        detected_meal_type = data.get("meal_type", meal_type)
        if detected_meal_type not in ("breakfast", "lunch", "dinner", "snack"):
            detected_meal_type = meal_type

        logger.info(
            "Vision detected %d items (quality=%s) meal_type=%s",
            len(detected_items),
            data.get("image_quality", "?"),
            detected_meal_type,
        )

        return {
            "items": detected_items,
            "meal_type": detected_meal_type,
            "scene_description": data.get("scene_description", ""),
            "image_quality": data.get("image_quality", "good"),
            "raw_response": raw,
            "error": None,
        }

    @staticmethod
    def items_to_food_items(
        detected_items: list[dict],
        meal_type: str = "snack",
    ) -> list[FoodItem]:
        """
        Convert detected item dicts from VisionService → FoodItem list.
        Filters out items with zero or very low confidence.
        """
        result = []
        for item in detected_items:
            if item.get("confidence", 0) < 0.3:
                logger.debug("Skipping low-confidence item: %s", item)
                continue
            try:
                fi = FoodItem(
                    name=item["name"],
                    quantity_g=item.get("quantity_g"),
                    quantity_desc=item.get("quantity_desc"),
                    meal_type=meal_type,
                    source="image",
                )
                result.append(fi)
            except Exception as e:
                logger.warning("Could not create FoodItem from %s: %s", item, e)
        return result
