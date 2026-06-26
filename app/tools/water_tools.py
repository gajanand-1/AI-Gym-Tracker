"""
app/tools/water_tools.py
─────────────────────────────────────────────
Water parsing, validation, and stats helpers.
"""

from __future__ import annotations

from app.models.water_models import WaterLog, WaterSummary
from app.utils.unit_converter import UnitConverter
from app.utils.date_utils import today_str
from datetime import date


def parse_water_from_message(message: str) -> float | None:
    """
    Extract water amount in ml from a natural language message.
    Returns None if no water detected.
    """
    return UnitConverter.parse_water_text(message)


def build_water_summary(
    logs: list[WaterLog],
    goal_ml: float = 3000.0,
    target_date: date | None = None,
) -> WaterSummary:
    """Build a WaterSummary from a list of WaterLog entries."""
    total = sum(log.amount_ml for log in logs)
    return WaterSummary(
        date=target_date or date.today(),
        total_ml=total,
        goal_ml=goal_ml,
        logs=logs,
    )


def water_intake_message(summary: WaterSummary) -> str:
    """Generate a friendly water status message."""
    pct = summary.progress_pct
    remaining_l = summary.remaining_ml / 1000

    if pct >= 100:
        return f"🎉 Daily water goal reached! You drank {summary.total_liters:.1f}L today."
    elif pct >= 75:
        return (
            f"💧 Great progress! {summary.total_liters:.1f}L / {summary.goal_liters:.1f}L "
            f"({pct:.0f}%). Just {remaining_l:.1f}L to go!"
        )
    elif pct >= 50:
        return (
            f"💧 Halfway there! {summary.total_liters:.1f}L / {summary.goal_liters:.1f}L. "
            f"Try to drink {remaining_l:.1f}L more."
        )
    else:
        return (
            f"⚠️ Stay hydrated! Only {summary.total_liters:.1f}L so far "
            f"({pct:.0f}% of goal). Aim for {remaining_l:.1f}L more today."
        )


def validate_water_amount(amount_ml: float) -> tuple[bool, str]:
    """
    Validate a water amount. Returns (is_valid, message).
    """
    if amount_ml <= 0:
        return False, "Water amount must be greater than 0."
    if amount_ml > 5000:
        return False, f"Amount {amount_ml:.0f}ml seems too large. Did you mean {amount_ml/1000:.1f}L?"
    if amount_ml < 10:
        return False, f"Amount {amount_ml:.0f}ml seems too small. Minimum is 10ml."
    return True, "OK"
