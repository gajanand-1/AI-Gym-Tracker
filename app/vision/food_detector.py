"""
app/vision/food_detector.py
─────────────────────────────────────────────
Groq Llama 4 Scout wrapper for food detection.
Sends the preprocessed image to the vision LLM and parses the JSON response.

This is a lower-level class used by VisionService.
"""

from __future__ import annotations

import logging
from typing import Any

from app import config
from app.vision.image_processor import ImageProcessor

logger = logging.getLogger(__name__)


class FoodDetector:
    """
    Stateless wrapper around Groq Llama 4 Scout for food image analysis.
    """

    def __init__(self, model: str | None = None) -> None:
        self.model = model or config.VISION_MODEL

    async def detect(
        self,
        image_source: Any,
        system_prompt: str | None = None,
        user_prompt: str | None = None,
        temperature: float = 0.1,
    ) -> dict[str, Any]:
        """
        Send image to Groq vision model and return parsed JSON.

        Returns dict with:
          items, meal_type, scene_description, image_quality, raw, error
        """
        from langchain_groq import ChatGroq
        from langchain_core.messages import HumanMessage, SystemMessage
        from app.prompts.vision_prompts import VISION_SYSTEM_PROMPT, VISION_USER_PROMPT
        from app.utils.helpers import extract_json_block, safe_json_loads

        sys_prompt = system_prompt or VISION_SYSTEM_PROMPT
        usr_prompt = user_prompt or VISION_USER_PROMPT

        if not config.GROQ_API_KEY:
            return self._error_result("GROQ_API_KEY not configured")

        # Encode image to base64 data URI
        try:
            data_uri = ImageProcessor.to_base64(image_source)
        except Exception as e:
            logger.error("Image encoding error: %s", e)
            return self._error_result(f"Image encoding failed: {e}")

        # Build multimodal message
        multimodal_content = [
            {"type": "image_url", "image_url": {"url": data_uri}},
            {"type": "text", "text": usr_prompt},
        ]

        try:
            llm = ChatGroq(
                model=self.model,
                temperature=temperature,
                api_key=config.GROQ_API_KEY,
            )
            response = await llm.ainvoke([
                SystemMessage(content=sys_prompt),
                HumanMessage(content=multimodal_content),
            ])
            raw = response.content

        except Exception as e:
            logger.error("Groq API error: %s", e)
            return self._error_result(f"Vision API error: {e}")

        # Parse response
        json_str = extract_json_block(raw)
        data = safe_json_loads(json_str, {})

        if not data or not isinstance(data.get("items"), list):
            logger.warning("Vision response missing 'items'. Raw: %s", raw[:200])
            # Try fallback prompt
            return await self._retry_with_fallback(image_source, raw)

        items = self._parse_items(data.get("items", []))
        meal_type = data.get("meal_type", "snack")
        if meal_type not in ("breakfast", "lunch", "dinner", "snack"):
            meal_type = "snack"

        return {
            "items": items,
            "meal_type": meal_type,
            "scene_description": data.get("scene_description", ""),
            "image_quality": data.get("image_quality", "good"),
            "raw": raw,
            "error": None,
        }

    async def _retry_with_fallback(self, image_source: Any, first_raw: str) -> dict[str, Any]:
        """Retry with a simpler fallback prompt if the first attempt gave bad JSON."""
        from langchain_groq import ChatGroq
        from langchain_core.messages import HumanMessage, SystemMessage
        from app.prompts.vision_prompts import VISION_FALLBACK_PROMPT
        from app.utils.helpers import extract_json_block, safe_json_loads

        logger.info("Vision: retrying with fallback prompt")
        try:
            data_uri = ImageProcessor.to_base64(image_source)
            llm = ChatGroq(
                model=self.model,
                temperature=0.0,
                api_key=config.GROQ_API_KEY,
            )
            response = await llm.ainvoke([
                SystemMessage(content=VISION_FALLBACK_PROMPT),
                HumanMessage(content=[
                    {"type": "image_url", "image_url": {"url": data_uri}},
                    {"type": "text", "text": "Describe the food in this image as JSON."},
                ]),
            ])
            data = safe_json_loads(extract_json_block(response.content), {})
            items = self._parse_items(data.get("items", []))
            return {
                "items": items,
                "meal_type": data.get("meal_type", "snack"),
                "scene_description": data.get("scene_description", ""),
                "image_quality": "fair",
                "raw": response.content,
                "error": None,
            }
        except Exception as e:
            return self._error_result(f"Fallback detection failed: {e}")

    @staticmethod
    def _parse_items(raw_items: list) -> list[dict]:
        """Normalise detected item dicts from the LLM response."""
        items = []
        for item in raw_items:
            try:
                items.append({
                    "name": str(item.get("name", "unknown")).lower().strip(),
                    "quantity_g": float(item["quantity_g"]) if item.get("quantity_g") else None,
                    "quantity_desc": item.get("quantity_desc"),
                    "confidence": float(item.get("confidence", 0.7)),
                    "notes": item.get("notes"),
                })
            except (TypeError, ValueError) as e:
                logger.debug("Skipping malformed item %s: %s", item, e)
        return items

    @staticmethod
    def _error_result(msg: str) -> dict[str, Any]:
        return {
            "items": [],
            "meal_type": "snack",
            "scene_description": "",
            "image_quality": "poor",
            "raw": "",
            "error": msg,
        }
