"""
app/tools/db_tools.py
─────────────────────────────────────────────
SQLite CRUD helpers — thin wrappers around raw SQL.
All functions are synchronous and use the thread-local connection.
Used by db_agent and services.
"""

from __future__ import annotations

import logging
from datetime import date, datetime
from typing import Any

from app.database.connection import db_execute, db_executemany, transaction
from app.models.food_models import Meal, MealItem, NutritionResult
from app.models.user_models import DailyGoal, User
from app.models.water_models import WaterLog
from app.models.weight_models import WeightGoal, WeightLog
from app.utils.date_utils import today_str

logger = logging.getLogger(__name__)


# ── Users ─────────────────────────────────────────────────────────────────────

def get_user(user_id: int = 1) -> User | None:
    row = db_execute("SELECT * FROM users WHERE id = ?", (user_id,), fetch="one")
    if row is None:
        return None
    return User(
        id=row["id"],
        name=row["name"],
        email=row["email"],
        height_cm=row["height_cm"],
        age=row["age"],
        gender=row["gender"],
        activity_level=row["activity_level"],
        created_at=row["created_at"],
    )


def update_user(user_id: int, updates: dict[str, Any]) -> None:
    allowed = {"name", "email", "height_cm", "age", "gender", "activity_level"}
    fields = {k: v for k, v in updates.items() if k in allowed and v is not None}
    if not fields:
        return
    set_clause = ", ".join(f"{k} = ?" for k in fields)
    values = list(fields.values()) + [user_id]
    db_execute(f"UPDATE users SET {set_clause} WHERE id = ?", values, fetch="none")


# ── Daily Goals ───────────────────────────────────────────────────────────────

def get_daily_goals(user_id: int = 1) -> DailyGoal:
    row = db_execute(
        "SELECT * FROM daily_goals WHERE user_id = ? ORDER BY id DESC LIMIT 1",
        (user_id,), fetch="one",
    )
    if row is None:
        return DailyGoal(user_id=user_id)
    return DailyGoal(
        id=row["id"],
        user_id=row["user_id"],
        calories=row["calories"],
        protein_g=row["protein_g"],
        carbs_g=row["carbs_g"],
        fat_g=row["fat_g"],
        fiber_g=row["fiber_g"],
        water_ml=row["water_ml"],
        updated_at=row["updated_at"],
    )


def update_daily_goals(user_id: int, updates: dict[str, Any]) -> None:
    allowed = {"calories", "protein_g", "carbs_g", "fat_g", "fiber_g", "water_ml"}
    current = get_daily_goals(user_id)
    merged = current.model_dump()
    for k, v in updates.items():
        if k in allowed and v is not None:
            merged[k] = v
    db_execute(
        """
        INSERT INTO daily_goals (user_id, calories, protein_g, carbs_g, fat_g, fiber_g, water_ml, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """,
        (user_id, merged["calories"], merged["protein_g"], merged["carbs_g"],
         merged["fat_g"], merged["fiber_g"], merged["water_ml"]),
        fetch="none",
    )
    logger.info("Daily goals updated for user %d", user_id)


# ── Meals ─────────────────────────────────────────────────────────────────────

def create_meal(
    user_id: int,
    meal_type: str,
    image_path: str | None = None,
    notes: str | None = None,
) -> int:
    """Create a meal session and return the new meal_id."""
    row = db_execute(
        """
        INSERT INTO meals (user_id, meal_type, image_path, notes)
        VALUES (?, ?, ?, ?)
        RETURNING id
        """,
        (user_id, meal_type, image_path, notes),
        fetch="one",
    )
    meal_id = row["id"] if row else db_execute("SELECT last_insert_rowid()", fetch="one")[0]  # type: ignore
    logger.info("Created meal id=%d type=%s user=%d", meal_id, meal_type, user_id)
    return meal_id


def add_meal_items(meal_id: int, nutrition_result: NutritionResult) -> None:
    """Insert all items from a NutritionResult into meal_items and update meal totals."""
    with transaction() as conn:
        for item in nutrition_result.items:
            conn.execute(
                """
                INSERT INTO meal_items
                    (meal_id, food_name, quantity_g, quantity_desc, calories, protein_g,
                     carbs_g, fat_g, fiber_g, sodium_mg, nutrition_source, confidence)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    meal_id, item.food_name, item.quantity_g, None,
                    item.calories, item.protein_g, item.carbs_g, item.fat_g,
                    item.fiber_g, item.sodium_mg, item.nutrition_source, item.confidence,
                ),
            )

        conn.execute(
            """
            UPDATE meals SET
                total_calories = ?,
                total_protein  = ?,
                total_carbs    = ?,
                total_fat      = ?,
                total_fiber    = ?
            WHERE id = ?
            """,
            (
                nutrition_result.total_calories,
                nutrition_result.total_protein,
                nutrition_result.total_carbs,
                nutrition_result.total_fat,
                nutrition_result.total_fiber,
                meal_id,
            ),
        )


def get_meals_for_date(user_id: int, target_date: str | None = None) -> list[dict]:
    """Return all meals + items for a given date (ISO string)."""
    d = target_date or today_str()
    rows = db_execute(
        """
        SELECT m.*, mi.id AS item_id, mi.food_name, mi.quantity_g, mi.calories,
               mi.protein_g, mi.carbs_g, mi.fat_g, mi.fiber_g, mi.nutrition_source
        FROM meals m
        LEFT JOIN meal_items mi ON mi.meal_id = m.id
        WHERE m.user_id = ? AND DATE(m.logged_at) = ?
        ORDER BY m.logged_at, mi.id
        """,
        (user_id, d),
    )
    # Group items under their meals
    meals: dict[int, dict] = {}
    for row in (rows or []):
        mid = row["id"]
        if mid not in meals:
            meals[mid] = {
                "id": mid,
                "meal_type": row["meal_type"],
                "logged_at": row["logged_at"],
                "total_calories": row["total_calories"],
                "total_protein": row["total_protein"],
                "total_carbs": row["total_carbs"],
                "total_fat": row["total_fat"],
                "total_fiber": row["total_fiber"],
                "items": [],
            }
        if row["item_id"]:
            meals[mid]["items"].append({
                "food_name": row["food_name"],
                "quantity_g": row["quantity_g"],
                "calories": row["calories"],
                "protein_g": row["protein_g"],
                "carbs_g": row["carbs_g"],
                "fat_g": row["fat_g"],
                "fiber_g": row["fiber_g"],
                "source": row["nutrition_source"],
            })
    return list(meals.values())


def get_recent_meals(user_id: int, limit: int = 3) -> list[dict]:
    rows = db_execute(
        """
        SELECT id, meal_type, logged_at, total_calories, total_protein
        FROM meals WHERE user_id = ?
        ORDER BY logged_at DESC LIMIT ?
        """,
        (user_id, limit),
    )
    return [dict(r) for r in (rows or [])]


# ── Water ─────────────────────────────────────────────────────────────────────

def log_water(user_id: int, amount_ml: float) -> int:
    row = db_execute(
        "INSERT INTO water_logs (user_id, amount_ml) VALUES (?, ?) RETURNING id",
        (user_id, amount_ml), fetch="one",
    )
    log_id = row["id"] if row else db_execute("SELECT last_insert_rowid()", fetch="one")[0]  # type: ignore
    _update_daily_summary_water(user_id, amount_ml)
    logger.info("Water logged: %.0fml user=%d id=%d", amount_ml, user_id, log_id)
    return log_id


def get_water_today(user_id: int) -> float:
    row = db_execute(
        """
        SELECT COALESCE(SUM(amount_ml), 0) AS total
        FROM water_logs
        WHERE user_id = ? AND DATE(logged_at) = DATE('now')
        """,
        (user_id,), fetch="one",
    )
    return float(row["total"]) if row else 0.0


def get_water_for_date(user_id: int, target_date: str) -> float:
    row = db_execute(
        """
        SELECT COALESCE(SUM(amount_ml), 0) AS total
        FROM water_logs WHERE user_id = ? AND DATE(logged_at) = ?
        """,
        (user_id, target_date), fetch="one",
    )
    return float(row["total"]) if row else 0.0


# ── Weight ────────────────────────────────────────────────────────────────────

def log_weight(user_id: int, weight_kg: float, log_date: str | None = None, notes: str | None = None) -> int:
    d = log_date or today_str()
    db_execute(
        """
        INSERT INTO weight_logs (user_id, date, weight_kg, notes)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, date) DO UPDATE SET weight_kg = excluded.weight_kg, notes = excluded.notes
        """,
        (user_id, d, weight_kg, notes), fetch="none",
    )
    row = db_execute("SELECT id FROM weight_logs WHERE user_id=? AND date=?", (user_id, d), fetch="one")
    log_id = row["id"] if row else 0
    logger.info("Weight logged: %.1fkg on %s user=%d", weight_kg, d, user_id)
    return log_id


def get_weight_history(user_id: int, limit: int = 90) -> list[dict]:
    rows = db_execute(
        """
        SELECT date, weight_kg, notes FROM weight_logs
        WHERE user_id = ? ORDER BY date DESC LIMIT ?
        """,
        (user_id, limit),
    )
    return [dict(r) for r in (rows or [])]


def get_latest_weight(user_id: int) -> float | None:
    row = db_execute(
        "SELECT weight_kg FROM weight_logs WHERE user_id=? ORDER BY date DESC LIMIT 1",
        (user_id,), fetch="one",
    )
    return float(row["weight_kg"]) if row else None


def get_weight_goal(user_id: int) -> WeightGoal | None:
    row = db_execute(
        "SELECT * FROM weight_goals WHERE user_id=? ORDER BY id DESC LIMIT 1",
        (user_id,), fetch="one",
    )
    if row is None:
        return None
    from datetime import date as date_type
    return WeightGoal(
        id=row["id"],
        user_id=row["user_id"],
        starting_weight=row["starting_weight"],
        target_weight=row["target_weight"],
        goal_type=row["goal_type"],
        target_date=row["target_date"],
    )


def save_weight_goal(user_id: int, target_weight: float, goal_type: str = "loss",
                     target_date: str | None = None, starting_weight: float | None = None) -> None:
    current = starting_weight or get_latest_weight(user_id)
    db_execute(
        """
        INSERT INTO weight_goals (user_id, starting_weight, target_weight, goal_type, target_date)
        VALUES (?, ?, ?, ?, ?)
        """,
        (user_id, current, target_weight, goal_type, target_date), fetch="none",
    )


# ── Daily Summary ─────────────────────────────────────────────────────────────

def get_daily_summary(user_id: int, target_date: str | None = None) -> dict:
    d = target_date or today_str()
    row = db_execute(
        "SELECT * FROM daily_summary WHERE user_id=? AND date=?",
        (user_id, d), fetch="one",
    )
    if row:
        return dict(row)
    # Recompute from raw tables
    return _recompute_daily_summary(user_id, d)


def _recompute_daily_summary(user_id: int, target_date: str) -> dict:
    meal_row = db_execute(
        """
        SELECT COALESCE(SUM(total_calories),0) AS cal,
               COALESCE(SUM(total_protein),0) AS prot,
               COALESCE(SUM(total_carbs),0) AS carbs,
               COALESCE(SUM(total_fat),0) AS fat,
               COALESCE(SUM(total_fiber),0) AS fiber
        FROM meals WHERE user_id=? AND DATE(logged_at)=?
        """,
        (user_id, target_date), fetch="one",
    )
    water_row = db_execute(
        "SELECT COALESCE(SUM(amount_ml),0) AS water FROM water_logs WHERE user_id=? AND DATE(logged_at)=?",
        (user_id, target_date), fetch="one",
    )
    summary = {
        "date": target_date,
        "user_id": user_id,
        "total_calories": float(meal_row["cal"]) if meal_row else 0.0,
        "total_protein": float(meal_row["prot"]) if meal_row else 0.0,
        "total_carbs": float(meal_row["carbs"]) if meal_row else 0.0,
        "total_fat": float(meal_row["fat"]) if meal_row else 0.0,
        "total_fiber": float(meal_row["fiber"]) if meal_row else 0.0,
        "total_water_ml": float(water_row["water"]) if water_row else 0.0,
    }
    # Upsert into cache
    db_execute(
        """
        INSERT INTO daily_summary (user_id, date, total_calories, total_protein, total_carbs,
            total_fat, total_fiber, total_water_ml)
        VALUES (:user_id,:date,:total_calories,:total_protein,:total_carbs,:total_fat,:total_fiber,:total_water_ml)
        ON CONFLICT(user_id,date) DO UPDATE SET
            total_calories=excluded.total_calories, total_protein=excluded.total_protein,
            total_carbs=excluded.total_carbs, total_fat=excluded.total_fat,
            total_fiber=excluded.total_fiber, total_water_ml=excluded.total_water_ml
        """,
        summary, fetch="none",
    )
    return summary


def _update_daily_summary_water(user_id: int, added_ml: float) -> None:
    """Increment water in today's summary without full recompute."""
    today = today_str()
    db_execute(
        """
        INSERT INTO daily_summary (user_id, date, total_water_ml)
        VALUES (?, ?, ?)
        ON CONFLICT(user_id, date) DO UPDATE SET
            total_water_ml = total_water_ml + excluded.total_water_ml
        """,
        (user_id, today, added_ml), fetch="none",
    )


# ── Conversations ─────────────────────────────────────────────────────────────

def save_message(user_id: int, session_id: str, role: str, content: str) -> None:
    db_execute(
        "INSERT INTO conversations (user_id, session_id, role, content) VALUES (?,?,?,?)",
        (user_id, session_id, role, content), fetch="none",
    )


def get_conversation_history(user_id: int, session_id: str, limit: int = 20) -> list[dict]:
    rows = db_execute(
        """
        SELECT role, content, created_at FROM conversations
        WHERE user_id=? AND session_id=?
        ORDER BY created_at DESC LIMIT ?
        """,
        (user_id, session_id, limit),
    )
    return list(reversed([dict(r) for r in (rows or [])]))
