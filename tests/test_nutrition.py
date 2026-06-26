"""
tests/test_nutrition.py
─────────────────────────────────────────────
Tests for nutrition tools: Indian food DB, unit converter, cascade logic.
No real API calls — external APIs are mocked.
"""

import pytest
from unittest.mock import AsyncMock, patch


# ── Indian Food DB ─────────────────────────────────────────────────────────────

class TestIndianFoodDB:

    def test_exact_name_match(self):
        from app.tools.indian_food_db import IndianFoodDB
        result = IndianFoodDB.lookup("idli", 100.0)
        assert result is not None
        assert result.food_name == "idli"
        assert result.calories > 0
        assert result.nutrition_source == "IndianDB"
        assert result.confidence >= 0.8

    def test_alias_match(self):
        from app.tools.indian_food_db import IndianFoodDB
        result = IndianFoodDB.lookup("chapati", 60.0)
        assert result is not None
        # Should match "roti"
        assert result.calories > 0

    def test_partial_match(self):
        from app.tools.indian_food_db import IndianFoodDB
        result = IndianFoodDB.lookup("chicken biryani", 250.0)
        assert result is not None
        assert result.quantity_g == 250.0
        # Scaling should work: 250g should give ~2.5x the 100g values
        assert result.calories > 100

    def test_scaling(self):
        from app.tools.indian_food_db import IndianFoodDB
        r100 = IndianFoodDB.lookup("idli", 100.0)
        r200 = IndianFoodDB.lookup("idli", 200.0)
        assert r100 is not None and r200 is not None
        assert abs(r200.calories - r100.calories * 2) < 1.0
        assert abs(r200.protein_g - r100.protein_g * 2) < 0.1

    def test_no_match(self):
        from app.tools.indian_food_db import IndianFoodDB
        result = IndianFoodDB.lookup("xyzzy_nonexistent_food_9999", 100.0)
        assert result is None

    def test_suggestions(self):
        from app.tools.indian_food_db import IndianFoodDB
        suggestions = IndianFoodDB.search_suggestions("dal", limit=5)
        assert len(suggestions) > 0
        assert any("dal" in s.lower() for s in suggestions)

    def test_all_names(self):
        from app.tools.indian_food_db import IndianFoodDB
        names = IndianFoodDB.all_names()
        assert len(names) >= 150


# ── Unit Converter ────────────────────────────────────────────────────────────

class TestUnitConverter:

    def test_water_glasses_to_ml(self):
        from app.utils.unit_converter import UnitConverter
        assert UnitConverter.water_to_ml(2, "glasses") == 500.0
        assert UnitConverter.water_to_ml(1, "liter") == 1000.0
        assert UnitConverter.water_to_ml(500, "ml") == 500.0

    def test_water_text_parsing(self):
        from app.utils.unit_converter import UnitConverter
        assert UnitConverter.parse_water_text("drank 3 glasses") == 750.0
        assert UnitConverter.parse_water_text("500ml water") == 500.0
        assert UnitConverter.parse_water_text("2 liters") == 2000.0
        assert UnitConverter.parse_water_text("1 bottle") == 500.0

    def test_water_unknown_unit(self):
        from app.utils.unit_converter import UnitConverter
        assert UnitConverter.water_to_ml(1, "unknown_unit") is None

    def test_food_grams(self):
        from app.utils.unit_converter import UnitConverter
        assert UnitConverter.food_to_grams(200, "g") == 200.0
        assert UnitConverter.food_to_grams(1, "kg") == 1000.0
        assert UnitConverter.food_to_grams(1, "cup") == 240.0

    def test_quantity_parsing(self):
        from app.utils.unit_converter import UnitConverter
        g, desc = UnitConverter.parse_quantity("200g chicken")
        assert g == 200.0

        g, desc = UnitConverter.parse_quantity("1 cup rice")
        assert g == 240.0

        g, desc = UnitConverter.parse_quantity("2 pieces")
        assert g is not None and g > 0

    def test_portion_descriptors(self):
        from app.utils.unit_converter import UnitConverter
        result = UnitConverter.portion_to_grams("medium bowl")
        assert result is not None
        g, conf = result
        assert g == 250.0
        assert 0 < conf <= 1

    def test_kg_to_lbs(self):
        from app.utils.unit_converter import UnitConverter
        assert abs(UnitConverter.kg_to_lbs(70.0) - 154.3) < 0.1

    def test_lbs_to_kg(self):
        from app.utils.unit_converter import UnitConverter
        assert abs(UnitConverter.lbs_to_kg(154.32) - 70.0) < 0.1


# ── Nutrition Models ───────────────────────────────────────────────────────────

class TestNutritionModels:

    def test_nutrition_result_totals(self):
        from app.models.food_models import NutritionInfo, NutritionResult
        items = [
            NutritionInfo(food_name="rice", quantity_g=150, calories=195,
                          protein_g=4.5, carbs_g=42, fat_g=0.5, fiber_g=0.6,
                          nutrition_source="USDA", confidence=0.95),
            NutritionInfo(food_name="dal", quantity_g=200, calories=180,
                          protein_g=10, carbs_g=24, fat_g=6, fiber_g=6,
                          nutrition_source="IndianDB", confidence=0.85),
        ]
        result = NutritionResult(items=items, meal_type="lunch")
        assert result.total_calories == pytest.approx(375.0, abs=0.1)
        assert result.total_protein == pytest.approx(14.5, abs=0.1)
        assert not result.has_low_confidence_items()

    def test_low_confidence_flagging(self):
        from app.models.food_models import NutritionInfo
        item = NutritionInfo(food_name="mystery food", quantity_g=100, calories=150,
                             protein_g=5, carbs_g=20, fat_g=5, fiber_g=1,
                             nutrition_source="LLM_Estimate", confidence=0.45)
        assert item.low_confidence is True

    def test_nutrition_scaling(self):
        from app.models.food_models import NutritionInfo
        item = NutritionInfo(food_name="rice", quantity_g=100, calories=130,
                             protein_g=2.7, carbs_g=28, fat_g=0.3, fiber_g=0.4,
                             nutrition_source="USDA", confidence=0.95)
        scaled = item.scale_to(200.0)
        assert scaled.calories == pytest.approx(260.0, abs=0.1)
        assert scaled.quantity_g == 200.0


# ── Cascade (mocked) ───────────────────────────────────────────────────────────

class TestNutritionCascade:

    @pytest.mark.asyncio
    async def test_cascade_uses_indian_db_when_usda_unavailable(self, monkeypatch):
        """If USDA key is missing, cascade should fall through to IndianDB."""
        monkeypatch.setattr("app.config.USDA_API_KEY", "")

        from app.tools.nutrition_cascade import get_nutrition
        result = await get_nutrition("idli", quantity_g=100.0)
        assert result is not None
        assert result.calories > 0
        assert result.nutrition_source in ("IndianDB", "LLM_Estimate", "OpenFoodFacts")

    @pytest.mark.asyncio
    async def test_cascade_always_returns_result(self, monkeypatch):
        """Even with all external APIs unavailable, cascade should return something."""
        monkeypatch.setattr("app.config.USDA_API_KEY", "")

        # Mock LLM estimation
        from app.models.food_models import NutritionInfo
        async def mock_llm(food_name, quantity_g):
            return NutritionInfo(
                food_name=food_name, quantity_g=quantity_g,
                calories=150, protein_g=5, carbs_g=20, fat_g=5, fiber_g=1,
                nutrition_source="LLM_Estimate", confidence=0.45,
            )

        with patch("app.tools.nutrition_cascade._llm_estimate", side_effect=mock_llm):
            from app.tools.nutrition_cascade import get_nutrition
            result = await get_nutrition("completely_unknown_food_xyz", quantity_g=100.0)
        assert result is not None
        assert result.calories > 0
