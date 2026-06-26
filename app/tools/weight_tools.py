"""
app/tools/weight_tools.py
─────────────────────────────────────────────
Weight analytics: BMI, trends, ETA to goal, weekly stats.
Used by weight_agent and weight_service.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta

from app.models.weight_models import WeightAnalytics, WeightGoal, WeightLog
from app.utils.unit_converter import UnitConverter

logger = logging.getLogger(__name__)


def compute_bmi(weight_kg: float, height_cm: float) -> float | None:
    """Compute BMI. Returns None if height is invalid."""
    if height_cm <= 0:
        return None
    h = height_cm / 100.0
    return round(weight_kg / (h * h), 1)


def compute_weekly_change(logs: list[dict]) -> float:
    """
    Compute average weekly weight change (kg/week) from weight log history.
    logs: list of {"date": "YYYY-MM-DD", "weight_kg": float} sorted newest first.
    """
    if len(logs) < 2:
        return 0.0

    # Use oldest and newest entries for the trend
    newest = logs[0]
    oldest = logs[-1]

    try:
        d1 = date.fromisoformat(str(newest["date"]))
        d2 = date.fromisoformat(str(oldest["date"]))
        days = max((d1 - d2).days, 1)
    except (ValueError, KeyError):
        return 0.0

    total_change = float(newest["weight_kg"]) - float(oldest["weight_kg"])
    weekly = total_change / (days / 7.0)
    return round(weekly, 3)


def classify_trend(weekly_change: float) -> str:
    """Classify weight trend from weekly_change (kg/week)."""
    if weekly_change < -0.15:
        return "decreasing"
    elif weekly_change > 0.15:
        return "increasing"
    else:
        return "stable"


def compute_analytics(
    logs: list[dict],
    goal: WeightGoal | None,
    height_cm: float | None = None,
) -> WeightAnalytics | None:
    """
    Build a WeightAnalytics object from weight log history.
    logs: newest first, each {"date": str, "weight_kg": float}
    """
    if not logs:
        return None

    current_w = float(logs[0]["weight_kg"])
    starting_w = float(logs[-1]["weight_kg"]) if len(logs) > 1 else current_w
    weekly_change = compute_weekly_change(logs)
    trend = classify_trend(weekly_change)

    bmi = compute_bmi(current_w, height_cm) if height_cm else None
    bmi_cat = WeightLog.bmi_category(bmi) if bmi else None

    all_weights = [float(l["weight_kg"]) for l in logs]

    analytics = WeightAnalytics(
        current_weight=current_w,
        starting_weight=starting_w,
        target_weight=goal.target_weight if goal else None,
        avg_weekly_change=weekly_change,
        trend=trend,
        bmi=bmi,
        bmi_category=bmi_cat,
        days_tracked=len(logs),
        min_weight=min(all_weights),
        max_weight=max(all_weights),
    )

    # Estimated date to goal
    if analytics.estimated_weeks and goal and goal.target_weight:
        eta_days = int(analytics.estimated_weeks * 7)
        analytics.estimated_date = date.today() + timedelta(days=eta_days)

    return analytics


def parse_weight_from_text(text: str) -> tuple[float | None, str | None]:
    """
    Extract (weight_kg, date_str) from plain text.
    Returns (None, None) if not found.

    Examples:
        "73.5 kg"           → (73.5, None)
        "162 lbs"           → (73.48, None)
        "weighed 68 today"  → (68.0, "today")
    """
    text_lower = text.lower()

    # Weight in kg
    match = re.search(r"(\d+(?:\.\d+)?)\s*kg\b", text_lower)
    if match:
        return float(match.group(1)), None

    # Weight in lbs
    match = re.search(r"(\d+(?:\.\d+)?)\s*(?:lbs?|pounds?)\b", text_lower)
    if match:
        lbs = float(match.group(1))
        return UnitConverter.lbs_to_kg(lbs), None

    # Bare number (assume kg if > 30 and < 400)
    match = re.search(r"(\d+(?:\.\d+)?)", text_lower)
    if match:
        val = float(match.group(1))
        if 30 <= val <= 400:
            return val, None

    return None, None


def weight_change_message(change: float, goal_type: str = "loss") -> str:
    """Generate a human-readable weight change description."""
    abs_change = abs(change)
    if change == 0:
        return "No change from last entry."
    elif change < 0:
        emoji = "📉" if goal_type == "loss" else "⚠️"
        return f"{emoji} Down {abs_change:.1f} kg from last entry."
    else:
        emoji = "📈" if goal_type == "gain" else "⚠️"
        return f"{emoji} Up {abs_change:.1f} kg from last entry."
