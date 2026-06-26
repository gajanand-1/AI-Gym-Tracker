"""
tests/test_vision.py
─────────────────────────────────────────────
Tests for image processing utilities and vision pipeline.
No real image files or Groq API calls needed.
"""

import io
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


# ── Image Processor ────────────────────────────────────────────────────────────

class TestImageProcessor:

    def _make_test_image(self, width=100, height=100, mode="RGB") -> bytes:
        """Create a simple in-memory test image."""
        from PIL import Image
        img = Image.new(mode, (width, height), color=(255, 100, 50))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        return buf.getvalue()

    def test_load_from_bytes(self):
        from app.vision.image_processor import ImageProcessor
        img_bytes = self._make_test_image()
        img = ImageProcessor.load(img_bytes)
        assert img.size == (100, 100)

    def test_normalize_rgba_to_rgb(self):
        from PIL import Image
        from app.vision.image_processor import ImageProcessor
        rgba_img = Image.new("RGBA", (50, 50), (255, 0, 0, 128))
        rgb_img = ImageProcessor.normalize(rgba_img)
        assert rgb_img.mode == "RGB"

    def test_resize_large_image(self):
        from app.vision.image_processor import ImageProcessor
        img_bytes = self._make_test_image(width=2000, height=1500)
        img = ImageProcessor.load(img_bytes)
        resized = ImageProcessor.resize_if_needed(img, max_dimension=1024)
        assert max(resized.size) <= 1024
        # Aspect ratio should be preserved
        orig_ratio = 2000 / 1500
        new_ratio = resized.size[0] / resized.size[1]
        assert abs(orig_ratio - new_ratio) < 0.01

    def test_resize_small_image_unchanged(self):
        from app.vision.image_processor import ImageProcessor
        img_bytes = self._make_test_image(width=100, height=100)
        img = ImageProcessor.load(img_bytes)
        resized = ImageProcessor.resize_if_needed(img, max_dimension=1024)
        assert resized.size == (100, 100)

    def test_to_base64_returns_data_uri(self):
        from app.vision.image_processor import ImageProcessor
        img_bytes = self._make_test_image()
        data_uri = ImageProcessor.to_base64(img_bytes)
        assert data_uri.startswith("data:image/jpeg;base64,")
        assert len(data_uri) > 100

    def test_validate_nonexistent_file(self, tmp_path):
        from app.vision.image_processor import ImageProcessor
        valid, msg = ImageProcessor.validate(tmp_path / "nonexistent.jpg")
        assert not valid
        assert "not found" in msg.lower()

    def test_validate_valid_file(self, tmp_path):
        from app.vision.image_processor import ImageProcessor
        img_bytes = self._make_test_image()
        img_file = tmp_path / "test.jpg"
        img_file.write_bytes(img_bytes)
        valid, msg = ImageProcessor.validate(img_file)
        assert valid
        assert msg == "OK"

    def test_validate_wrong_extension(self, tmp_path):
        from app.vision.image_processor import ImageProcessor
        bad_file = tmp_path / "test.bmp"
        bad_file.write_bytes(b"fake image data")
        valid, msg = ImageProcessor.validate(bad_file)
        assert not valid
        assert "bmp" in msg.lower() or "unsupported" in msg.lower()


# ── Food Detector ──────────────────────────────────────────────────────────────

class TestFoodDetector:

    def _make_test_image_bytes(self) -> bytes:
        from PIL import Image
        img = Image.new("RGB", (100, 100), color=(200, 150, 50))
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        return buf.getvalue()

    @pytest.mark.asyncio
    async def test_detect_returns_items(self):
        mock_response = MagicMock()
        mock_response.content = """{
            "items": [
                {"name": "idli", "quantity_g": 80, "quantity_desc": "2 idlis", "confidence": 0.92},
                {"name": "sambar", "quantity_g": 200, "quantity_desc": "1 bowl", "confidence": 0.88}
            ],
            "meal_type": "breakfast",
            "scene_description": "South Indian breakfast with idli and sambar",
            "image_quality": "good"
        }"""

        with patch("app.vision.food_detector.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            with patch("app.config.GROQ_API_KEY", "test-key"):
                from app.vision.food_detector import FoodDetector
                detector = FoodDetector()
                result = await detector.detect(self._make_test_image_bytes())

        assert result["error"] is None
        assert len(result["items"]) == 2
        assert result["items"][0]["name"] == "idli"
        assert result["meal_type"] == "breakfast"
        assert result["image_quality"] == "good"

    @pytest.mark.asyncio
    async def test_detect_no_api_key(self, monkeypatch):
        monkeypatch.setattr("app.config.GROQ_API_KEY", "")
        from app.vision.food_detector import FoodDetector
        detector = FoodDetector()
        result = await detector.detect(self._make_test_image_bytes())
        assert result["error"] is not None
        assert len(result["items"]) == 0

    @pytest.mark.asyncio
    async def test_detect_bad_json_triggers_retry(self):
        # First call returns bad JSON; retry should handle it
        bad_response = MagicMock()
        bad_response.content = "I can see some food in the image."

        good_response = MagicMock()
        good_response.content = """{
            "items": [{"name": "pizza", "quantity_g": 200, "quantity_desc": "1 slice", "confidence": 0.7}],
            "meal_type": "snack", "scene_description": "Pizza slice", "image_quality": "fair"
        }"""

        call_count = 0
        async def mock_invoke(messages):
            nonlocal call_count
            call_count += 1
            return bad_response if call_count == 1 else good_response

        with patch("app.vision.food_detector.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(side_effect=mock_invoke)
            with patch("app.config.GROQ_API_KEY", "test-key"):
                from importlib import reload
                import app.vision.food_detector as fd_module
                reload(fd_module)
                detector = fd_module.FoodDetector()
                result = await detector.detect(self._make_test_image_bytes())

        # After retry, should get items
        assert result["items"] is not None


# ── Vision Service ─────────────────────────────────────────────────────────────

class TestVisionService:

    @pytest.mark.asyncio
    async def test_items_to_food_items_conversion(self):
        from app.services.vision_service import VisionService
        detected = [
            {"name": "dal makhani", "quantity_g": 200.0, "quantity_desc": "1 bowl", "confidence": 0.88},
            {"name": "roti", "quantity_g": 60.0, "quantity_desc": "1 piece", "confidence": 0.92},
            {"name": "blur", "quantity_g": None, "quantity_desc": None, "confidence": 0.1},  # low conf, skip
        ]
        food_items = VisionService.items_to_food_items(detected, meal_type="dinner")
        assert len(food_items) == 2  # low confidence item filtered
        assert food_items[0].name == "dal makhani"
        assert food_items[0].source == "image"
        assert food_items[0].meal_type == "dinner"
