"""
app/services/summary_service.py
─────────────────────────────────────────────
Daily / weekly / monthly summary computations.
Used by dashboard, coach agent, and response agent.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta

from app.models.user_models import DailyGoal
from app.tools.db_tools import (
    get_daily_goals,
    get_daily_summary,
    get_meals_for_date,
    get_water_for_date,
    get_water_today,
)
from app.utils.date_utils import (
    date_range,
    format_date,
    last_n_days,
    month_range,
    today_str,
    week_range,
)
from app.utils.helpers import safe_divide

logger = logging.getLogger(__name__)


class SummaryService:

    # ── Daily ──────────────────────────────────────────────────────────────────

    @staticmethod
    def get_today_summary(user_id: int = 1) -> dict:
        """
        Full today snapshot: consumed vs goals, progress percentages.
        """
        today = today_str()
        summary = get_daily_summary(user_id, today)
        goals = get_daily_goals(user_id)

        cal_goal = goals.calories or 2000
        prot_goal = goals.protein_g or 150
        carbs_goal = goals.carbs_g or 250
        fat_goal = goals.fat_g or 65
        fiber_goal = goals.fiber_g or 30
        water_goal = goals.water_ml or 3000

        cal_eaten = summary.get("total_calories", 0)
        prot_eaten = summary.get("total_protein", 0)
        carbs_eaten = summary.get("total_carbs", 0)
        fat_eaten = summary.get("total_fat", 0)
        fiber_eaten = summary.get("total_fiber", 0)
        water_ml = summary.get("total_water_ml", 0) or get_water_today(user_id)

        return {
            "date": today,
            # Consumed
            "calories_eaten": cal_eaten,
            "protein_eaten": prot_eaten,
            "carbs_eaten": carbs_eaten,
            "fat_eaten": fat_eaten,
            "fiber_eaten": fiber_eaten,
            "water_ml": water_ml,
            # Goals
            "calories_goal": cal_goal,
            "protein_goal": prot_goal,
            "carbs_goal": carbs_goal,
            "fat_goal": fat_goal,
            "fiber_goal": fiber_goal,
            "water_goal": water_goal,
            # Progress %
            "calories_pct": round(safe_divide(cal_eaten, cal_goal) * 100, 1),
            "protein_pct": round(safe_divide(prot_eaten, prot_goal) * 100, 1),
            "carbs_pct": round(safe_divide(carbs_eaten, carbs_goal) * 100, 1),
            "fat_pct": round(safe_divide(fat_eaten, fat_goal) * 100, 1),
            "fiber_pct": round(safe_divide(fiber_eaten, fiber_goal) * 100, 1),
            "water_pct": round(safe_divide(water_ml, water_goal) * 100, 1),
            # Remaining
            "calories_remaining": max(cal_goal - cal_eaten, 0),
            "protein_remaining": max(prot_goal - prot_eaten, 0),
            "water_remaining_ml": max(water_goal - water_ml, 0),
        }

    # ── Weekly ─────────────────────────────────────────────────────────────────

    @staticmethod
    def get_week_summary(user_id: int = 1, reference: date | None = None) -> dict:
        """
        Aggregate summary for the current (or reference) week.
        Returns per-day breakdown + weekly totals + averages.
        """
        monday, sunday = week_range(reference)
        goals = get_daily_goals(user_id)

        days_data = []
        totals = dict(calories=0.0, protein=0.0, carbs=0.0, fat=0.0,
                      fiber=0.0, water_ml=0.0)

        for d in date_range(monday, min(sunday, date.today())):
            ds = d.isoformat()
            s = get_daily_summary(user_id, ds)
            row = {
                "date": ds,
                "label": format_date(d, "short"),
                "calories": s.get("total_calories", 0),
                "protein": s.get("total_protein", 0),
                "carbs": s.get("total_carbs", 0),
                "fat": s.get("total_fat", 0),
                "fiber": s.get("total_fiber", 0),
                "water_ml": s.get("total_water_ml", 0),
            }
            days_data.append(row)
            for key in totals:
                totals[key] += row.get(key.replace("_ml", ""), row.get(key, 0))

        n = max(len(days_data), 1)
        averages = {k: round(v / n, 1) for k, v in totals.items()}

        return {
            "week_start": monday.isoformat(),
            "week_end": sunday.isoformat(),
            "days": days_data,
            "totals": {k: round(v, 1) for k, v in totals.items()},
            "averages": averages,
            "goals": {
                "calories": goals.calories,
                "protein": goals.protein_g,
                "water_ml": goals.water_ml,
            },
        }

    # ── Monthly ────────────────────────────────────────────────────────────────

    @staticmethod
    def get_month_summary(
        user_id: int = 1,
        year: int | None = None,
        month: int | None = None,
    ) -> dict:
        """Aggregate summary for a full calendar month."""
        first, last = month_range(year, month)
        goals = get_daily_goals(user_id)

        days_data = []
        totals = dict(calories=0.0, protein=0.0, carbs=0.0, fat=0.0,
                      fiber=0.0, water_ml=0.0)
        active_days = 0

        for d in date_range(first, min(last, date.today())):
            ds = d.isoformat()
            s = get_daily_summary(user_id, ds)
            cal = s.get("total_calories", 0)
            row = {
                "date": ds,
                "calories": cal,
                "protein": s.get("total_protein", 0),
                "carbs": s.get("total_carbs", 0),
                "fat": s.get("total_fat", 0),
                "water_ml": s.get("total_water_ml", 0),
            }
            days_data.append(row)
            if cal > 0:
                active_days += 1
                for key in totals:
                    totals[key] += row.get(key.replace("_ml", ""), row.get(key, 0))

        avg_base = max(active_days, 1)

        return {
            "year": (year or date.today().year),
            "month": (month or date.today().month),
            "active_days": active_days,
            "days": days_data,
            "totals": {k: round(v, 1) for k, v in totals.items()},
            "averages": {k: round(v / avg_base, 1) for k, v in totals.items()},
            "goals": {
                "calories": goals.calories,
                "protein": goals.protein_g,
                "water_ml": goals.water_ml,
            },
        }

    # ── Streak / Gamification ─────────────────────────────────────────────────

    @staticmethod
    def get_logging_streak(user_id: int) -> int:
        """
        Return the number of consecutive days the user has logged at least one meal.
        """
        streak = 0
        check_date = date.today()

        for _ in range(365):  # max 1 year lookback
            ds = check_date.isoformat()
            s = get_daily_summary(user_id, ds)
            if s.get("total_calories", 0) > 0:
                streak += 1
                check_date -= timedelta(days=1)
            else:
                break

        return streak

    # ── Context builder for Coach ─────────────────────────────────────────────

    @staticmethod
    def build_coach_context(user_id: int = 1) -> dict:
        """
        Build a rich context dict for the AI coach agent.
        Pulls: today's progress, goals, recent meals, weight.
        """
        from app.tools.db_tools import get_recent_meals, get_user
        from app.tools.weight_tools import compute_analytics
        from app.tools.db_tools import get_weight_goal, get_weight_history

        today_data = SummaryService.get_today_summary(user_id)
        user = get_user(user_id)
        recent_meals = get_recent_meals(user_id, limit=3)
        weight_history = get_weight_history(user_id, limit=30)
        weight_goal = get_weight_goal(user_id)
        weight_analytics = compute_analytics(weight_history, weight_goal)

        recent_meal_lines = []
        for m in recent_meals:
            recent_meal_lines.append(
                f"  • {m.get('meal_type','?').title()} — "
                f"{m.get('total_calories', 0):.0f} kcal"
            )

        current_w = weight_analytics.current_weight if weight_analytics else "?"
        target_w = (weight_analytics.target_weight or "not set") if weight_analytics else "not set"
        w_change = weight_analytics.total_change if weight_analytics else 0
        trend = weight_analytics.trend if weight_analytics else "unknown"
        days_tracked = weight_analytics.days_tracked if weight_analytics else 0

        return {
            "today": today_str(),
            "user_name": user.name if user else "User",
            "age": user.age or "?",
            "gender": user.gender or "?",
            "height_cm": user.height_cm or "?",
            "activity_level": user.activity_level or "?",
            **today_data,
            "current_weight": current_w,
            "target_weight": target_w,
            "weight_change": w_change,
            "days_tracked": days_tracked,
            "trend": trend,
            "recent_meals": "\n".join(recent_meal_lines) or "  No recent meals logged.",
        }
