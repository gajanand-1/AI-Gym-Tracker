"""
tests/test_agents.py
─────────────────────────────────────────────
Tests for agent logic using mocked LLM responses.
No real Groq API calls are made.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from langchain_core.messages import AIMessage, HumanMessage


def _make_state(message: str, intent: str = "", **kwargs) -> dict:
    """Helper to build a minimal GymTrackerState dict."""
    from app.models.state_models import GymTrackerState
    return {
        "user_id": 1,
        "session_id": "test-session",
        "messages": [HumanMessage(content=message)],
        "intent": intent,
        "food_items": [],
        "image_path": None,
        "image_base64": None,
        "confirmed_quantities": False,
        "nutrition_result": None,
        "water_amount_ml": None,
        "weight_kg": None,
        "weight_date": None,
        "goal_data": None,
        "response": "",
        "error": None,
        "next_node": "",
        **kwargs,
    }


# ── Intent Agent ───────────────────────────────────────────────────────────────

class TestIntentAgent:

    @pytest.mark.asyncio
    async def test_food_text_intent(self):
        mock_response = MagicMock()
        mock_response.content = '{"intent": "food_text", "confidence": 0.99, "reason": "User describing food"}'

        with patch("app.agents.intent_agent.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            from app.agents.intent_agent import intent_node
            state = _make_state("had 2 rotis with dal for dinner")
            result = await intent_node(state)

        assert result["intent"] == "food_text"
        assert result["next_node"] == "food_text"
        assert result["error"] is None

    @pytest.mark.asyncio
    async def test_water_intent(self):
        mock_response = MagicMock()
        mock_response.content = '{"intent": "water", "confidence": 0.99, "reason": "Water intake"}'

        with patch("app.agents.intent_agent.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            from app.agents.intent_agent import intent_node
            state = _make_state("drank 3 glasses of water")
            result = await intent_node(state)

        assert result["intent"] == "water"
        assert result["next_node"] == "water"

    @pytest.mark.asyncio
    async def test_image_fast_path(self):
        """If image_path is in state, should fast-path to food_image without LLM call."""
        from app.agents.intent_agent import intent_node
        state = _make_state("analyze this", image_path="/tmp/test.jpg")
        result = await intent_node(state)
        assert result["intent"] == "food_image"
        assert result["next_node"] == "vision"

    @pytest.mark.asyncio
    async def test_invalid_llm_response_defaults_to_query(self):
        mock_response = MagicMock()
        mock_response.content = "I cannot classify this"

        with patch("app.agents.intent_agent.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            from app.agents.intent_agent import intent_node
            state = _make_state("some message")
            result = await intent_node(state)

        assert result["intent"] == "query"


# ── Water Agent ────────────────────────────────────────────────────────────────

class TestWaterAgent:

    @pytest.mark.asyncio
    async def test_fast_parse_glasses(self):
        """UnitConverter fast-path should catch '3 glasses' without LLM."""
        from app.agents.water_agent import water_node
        state = _make_state("drank 3 glasses of water")
        result = await water_node(state)
        assert result["water_amount_ml"] == 750.0
        assert result["next_node"] == "db"

    @pytest.mark.asyncio
    async def test_fast_parse_ml(self):
        from app.agents.water_agent import water_node
        state = _make_state("had 500ml water")
        result = await water_node(state)
        assert result["water_amount_ml"] == 500.0

    @pytest.mark.asyncio
    async def test_llm_fallback(self):
        """LLM path for ambiguous input."""
        mock_response = MagicMock()
        mock_response.content = '{"amount_ml": 250, "unit_original": "glass", "confidence": 0.9}'

        with patch("app.agents.water_agent.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            from app.agents.water_agent import water_node
            state = _make_state("had a drink of water")
            result = await water_node(state)

        assert result["water_amount_ml"] == pytest.approx(250.0)


# ── Weight Agent ───────────────────────────────────────────────────────────────

class TestWeightAgent:

    @pytest.mark.asyncio
    async def test_fast_parse_kg(self):
        from app.agents.weight_agent import weight_node
        state = _make_state("weighed 73.5 kg today")
        result = await weight_node(state)
        assert result["weight_kg"] == 73.5
        assert result["next_node"] == "db"

    @pytest.mark.asyncio
    async def test_fast_parse_lbs(self):
        from app.agents.weight_agent import weight_node
        state = _make_state("162 lbs this morning")
        result = await weight_node(state)
        assert result["weight_kg"] is not None
        assert abs(result["weight_kg"] - 73.48) < 0.1

    @pytest.mark.asyncio
    async def test_invalid_weight(self):
        """Weight outside 20-500kg range should fail gracefully."""
        from app.agents.weight_agent import weight_node
        state = _make_state("I weigh 5 kg")
        result = await weight_node(state)
        # 5 is below 20, but fast parse may catch it — response should be an error or None
        # Either no weight or a graceful error message
        if result.get("weight_kg"):
            assert result["next_node"] == "response"  # sanity error path


# ── Food Text Agent ────────────────────────────────────────────────────────────

class TestFoodTextAgent:

    @pytest.mark.asyncio
    async def test_extract_multiple_items(self):
        mock_response = MagicMock()
        mock_response.content = '''{
          "meal_type": "lunch",
          "items": [
            {"name": "roti", "quantity_g": null, "quantity_desc": "2 rotis"},
            {"name": "dal makhani", "quantity_g": null, "quantity_desc": "1 bowl"}
          ]
        }'''

        with patch("app.agents.food_text_agent.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            from app.agents.food_text_agent import food_text_node
            state = _make_state("had 2 rotis with dal makhani for lunch")
            result = await food_text_node(state)

        assert len(result["food_items"]) == 2
        assert result["food_items"][0]["name"] == "roti"
        assert result["next_node"] == "nutrition"

    @pytest.mark.asyncio
    async def test_empty_extraction_returns_error_response(self):
        mock_response = MagicMock()
        mock_response.content = '{"meal_type": "snack", "items": []}'

        with patch("app.agents.food_text_agent.ChatGroq") as MockLLM:
            MockLLM.return_value.ainvoke = AsyncMock(return_value=mock_response)
            from app.agents.food_text_agent import food_text_node
            state = _make_state("hello there")
            result = await food_text_node(state)

        assert result["food_items"] == []
        assert result["next_node"] == "response"


# ── Supervisor routing ─────────────────────────────────────────────────────────

class TestSupervisor:

    def test_routes_food_text(self):
        from app.agents.supervisor import route_intent
        state = _make_state("", next_node="food_text")
        assert route_intent(state) == "food_text_node"

    def test_routes_water(self):
        from app.agents.supervisor import route_intent
        state = _make_state("", next_node="water")
        assert route_intent(state) == "water_node"

    def test_unknown_defaults_to_coach(self):
        from app.agents.supervisor import route_intent
        state = _make_state("", next_node="unknown_intent")
        assert route_intent(state) == "coach_node"
