"""
tests/test_db.py
─────────────────────────────────────────────
Tests for database CRUD operations.
Uses a temporary SQLite database (no production data touched).
"""

import os
import tempfile
import pytest
from pathlib import Path


# ── Fixtures ───────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def temp_db(tmp_path, monkeypatch):
    """Point all DB operations at a temp database for each test."""
    db_file = tmp_path / "test_gym.db"
    monkeypatch.setenv("DB_PATH", str(db_file))

    # Re-import config with patched env
    import importlib
    import app.config as cfg
    monkeypatch.setattr(cfg, "DB_PATH", db_file)

    # Force reconnect to new DB
    from app.database import connection as conn_mod
    conn_mod._local.__dict__.clear()

    # Initialise schema
    from app.database.connection import init_db
    init_db()

    yield db_file

    # Cleanup
    conn_mod._local.__dict__.clear()


# ── User tests ─────────────────────────────────────────────────────────────────

def test_get_default_user():
    from app.tools.db_tools import get_user
    user = get_user(1)
    assert user is not None
    assert user.id == 1
    assert user.name == "User"


def test_update_user():
    from app.tools.db_tools import get_user, update_user
    update_user(1, {"name": "Alice", "age": 28, "height_cm": 165.0})
    user = get_user(1)
    assert user.name == "Alice"
    assert user.age == 28
    assert user.height_cm == 165.0


# ── Daily Goals ────────────────────────────────────────────────────────────────

def test_default_goals():
    from app.tools.db_tools import get_daily_goals
    goals = get_daily_goals(1)
    assert goals.calories == 2000
    assert goals.protein_g == 150
    assert goals.water_ml == 3000


def test_update_goals():
    from app.tools.db_tools import get_daily_goals, update_daily_goals
    update_daily_goals(1, {"calories": 1800, "protein_g": 160})
    goals = get_daily_goals(1)
    assert goals.calories == 1800
    assert goals.protein_g == 160
    assert goals.carbs_g == 250  # unchanged


# ── Water logs ─────────────────────────────────────────────────────────────────

def test_log_water():
    from app.tools.db_tools import log_water, get_water_today
    log_water(1, 250.0)
    log_water(1, 500.0)
    total = get_water_today(1)
    assert total == 750.0


def test_water_for_date():
    from app.tools.db_tools import log_water, get_water_for_date
    log_water(1, 300.0)
    from app.utils.date_utils import today_str
    total = get_water_for_date(1, today_str())
    assert total >= 300.0


# ── Weight logs ────────────────────────────────────────────────────────────────

def test_log_weight():
    from app.tools.db_tools import log_weight, get_latest_weight
    log_weight(1, 73.5, "2026-06-20")
    log_weight(1, 73.2, "2026-06-21")
    latest = get_latest_weight(1)
    assert latest == 73.2


def test_weight_upsert():
    """Logging weight on same day should update, not duplicate."""
    from app.tools.db_tools import log_weight, get_weight_history
    log_weight(1, 73.5, "2026-06-20")
    log_weight(1, 74.0, "2026-06-20")  # same date → update
    history = get_weight_history(1)
    june20 = [h for h in history if str(h["date"]) == "2026-06-20"]
    assert len(june20) == 1
    assert float(june20[0]["weight_kg"]) == 74.0


def test_weight_history():
    from app.tools.db_tools import log_weight, get_weight_history
    for i, (d, w) in enumerate([("2026-06-10", 75.0), ("2026-06-15", 74.5), ("2026-06-20", 74.0)]):
        log_weight(1, w, d)
    history = get_weight_history(1, limit=10)
    assert len(history) == 3
    # Newest first
    assert float(history[0]["weight_kg"]) == 74.0


# ── Meals ──────────────────────────────────────────────────────────────────────

def test_create_meal_and_items():
    from app.tools.db_tools import create_meal, add_meal_items, get_meals_for_date
    from app.models.food_models import NutritionInfo, NutritionResult
    from app.utils.date_utils import today_str

    meal_id = create_meal(1, "lunch")
    assert meal_id > 0

    result = NutritionResult(
        items=[
            NutritionInfo(food_name="rice", quantity_g=150, calories=195,
                          protein_g=4.5, carbs_g=42, fat_g=0.5, fiber_g=0.6,
                          nutrition_source="USDA", confidence=0.95),
            NutritionInfo(food_name="dal", quantity_g=200, calories=180,
                          protein_g=10, carbs_g=24, fat_g=6, fiber_g=6,
                          nutrition_source="IndianDB", confidence=0.85),
        ],
        meal_type="lunch",
    )
    add_meal_items(meal_id, result)

    meals = get_meals_for_date(1, today_str())
    assert len(meals) == 1
    assert len(meals[0]["items"]) == 2
    assert meals[0]["total_calories"] == pytest.approx(375.0, abs=1)


# ── Daily summary ──────────────────────────────────────────────────────────────

def test_daily_summary_recompute():
    from app.tools.db_tools import (
        create_meal, add_meal_items, log_water, get_daily_summary
    )
    from app.models.food_models import NutritionInfo, NutritionResult
    from app.utils.date_utils import today_str

    meal_id = create_meal(1, "breakfast")
    result = NutritionResult(
        items=[NutritionInfo(food_name="oats", quantity_g=100, calories=68,
                             protein_g=2.5, carbs_g=12, fat_g=1.5, fiber_g=1.5,
                             nutrition_source="USDA", confidence=0.95)],
        meal_type="breakfast",
    )
    add_meal_items(meal_id, result)
    log_water(1, 500.0)

    summary = get_daily_summary(1, today_str())
    assert summary["total_calories"] == pytest.approx(68.0, abs=1)
    assert summary["total_water_ml"] >= 500.0


# ── Conversations ──────────────────────────────────────────────────────────────

def test_save_and_retrieve_messages():
    from app.tools.db_tools import save_message, get_conversation_history
    sid = "test-session-001"
    save_message(1, sid, "user", "Hello!")
    save_message(1, sid, "assistant", "Hi there!")
    history = get_conversation_history(1, sid)
    assert len(history) == 2
    assert history[0]["role"] == "user"
    assert history[1]["role"] == "assistant"
