"""
app/services/weight_service.py
─────────────────────────────────────────────
Weight analytics service.
Fetches history, computes WeightAnalytics, builds response messages.
"""

from __future__ import annotations

import logging
from datetime import date

from app.models.weight_models import WeightAnalytics, WeightGoal
from app.tools.db_tools import (
    get_latest_weight,
    get_weight_goal,
    get_weight_history,
    log_weight,
    save_weight_goal,
)
from app.tools.weight_tools import compute_analytics, weight_change_message
from app.utils.date_utils import format_date, today_str

logger = logging.getLogger(__name__)


class WeightService:

    @staticmethod
    def log_weight_entry(
        user_id: int,
        weight_kg: float,
        log_date: str | None = None,
        notes: str | None = None,
    ) -> dict:
        """
        Log a weight entry and return analytics + message.

        Returns dict with:
          weight_kg, date, log_id, analytics, message
        """
        d = log_date or today_str()
        log_id = log_weight(user_id, weight_kg, d, notes)

        # Fetch fresh history for analytics
        history = get_weight_history(user_id, limit=90)
        goal = get_weight_goal(user_id)
        analytics = compute_analytics(history, goal)

        # Change from previous entry
        prev_entries = [h for h in history if str(h["date"]) != d]
        prev_weight = float(prev_entries[0]["weight_kg"]) if prev_entries else weight_kg
        change = weight_change_message(
            weight_kg - prev_weight,
            goal_type=goal.goal_type if goal else "loss",
        )

        return {
            "weight_kg": weight_kg,
            "date": d,
            "log_id": log_id,
            "analytics": analytics,
            "change_message": change,
        }

    @staticmethod
    def get_analytics(user_id: int, height_cm: float | None = None) -> WeightAnalytics | None:
        """Fetch history and compute full analytics."""
        history = get_weight_history(user_id, limit=90)
        if not history:
            return None
        goal = get_weight_goal(user_id)
        return compute_analytics(history, goal, height_cm)

    @staticmethod
    def get_history_for_chart(user_id: int, days: int = 30) -> list[dict]:
        """Return weight history as a list of {date, weight_kg} for charting."""
        history = get_weight_history(user_id, limit=days)
        return [
            {"date": str(h["date"]), "weight_kg": float(h["weight_kg"])}
            for h in reversed(history)  # oldest first for time-series charts
        ]

    @staticmethod
    def set_weight_goal(
        user_id: int,
        target_weight: float,
        goal_type: str = "loss",
        target_date: str | None = None,
    ) -> WeightGoal:
        """Save a new weight goal and return it."""
        current = get_latest_weight(user_id)
        save_weight_goal(user_id, target_weight, goal_type, target_date, current)
        return get_weight_goal(user_id) or WeightGoal(
            user_id=user_id,
            target_weight=target_weight,
            goal_type=goal_type,
        )

    @staticmethod
    def format_analytics_message(analytics: WeightAnalytics) -> str:
        """Format WeightAnalytics into a human-readable summary."""
        lines = []

        lines.append(f"⚖️ **Current weight:** {analytics.current_weight:.1f} kg")

        if analytics.bmi:
            lines.append(
                f"📊 **BMI:** {analytics.bmi} ({analytics.bmi_category})"
            )

        if analytics.target_weight:
            direction = "to lose" if analytics.remaining and analytics.remaining < 0 else "to gain"
            rem = abs(analytics.remaining or 0)
            lines.append(
                f"🎯 **Goal:** {analytics.target_weight:.1f} kg "
                f"({rem:.1f} kg {direction} | {analytics.progress_pct:.0f}% progress)"
            )

        trend_emoji = {"decreasing": "📉", "increasing": "📈", "stable": "➡️"}.get(analytics.trend, "")
        lines.append(
            f"{trend_emoji} **Trend:** {analytics.trend.title()} "
            f"({analytics.avg_weekly_change:+.2f} kg/week)"
        )

        if analytics.estimated_weeks and analytics.estimated_date:
            eta = format_date(analytics.estimated_date, "medium")
            lines.append(
                f"⏱️ **ETA to goal:** ~{analytics.estimated_weeks:.0f} weeks ({eta})"
            )

        lines.append(f"📅 **Days tracked:** {analytics.days_tracked}")

        return "\n".join(lines)
