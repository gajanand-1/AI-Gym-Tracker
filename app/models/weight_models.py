"""
app/models/weight_models.py
─────────────────────────────────────────────
Pydantic v2 models for weight tracking and analytics.
"""

from __future__ import annotations

from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

WeightGoalType = Literal["loss", "gain", "maintenance"]
WeightTrend = Literal["decreasing", "stable", "increasing"]


class WeightLog(BaseModel):
    """A single weight measurement entry."""

    id: int | None = None
    user_id: int = 1
    date: date
    weight_kg: float = Field(..., gt=0, le=700, description="Weight in kilograms")
    notes: str | None = None
    created_at: datetime | None = None

    @field_validator("weight_kg")
    @classmethod
    def round_weight(cls, v: float) -> float:
        return round(v, 2)

    @property
    def weight_lbs(self) -> float:
        return round(self.weight_kg * 2.20462, 1)

    def bmi(self, height_cm: float) -> float | None:
        """Compute BMI given height in cm."""
        if height_cm <= 0:
            return None
        height_m = height_cm / 100
        return round(self.weight_kg / (height_m ** 2), 1)

    @staticmethod
    def bmi_category(bmi: float) -> str:
        if bmi < 18.5:
            return "Underweight"
        elif bmi < 25.0:
            return "Normal"
        elif bmi < 30.0:
            return "Overweight"
        else:
            return "Obese"


class WeightGoal(BaseModel):
    """User's weight goal (target weight + timeline)."""

    id: int | None = None
    user_id: int = 1
    starting_weight: float | None = Field(None, gt=0)
    target_weight: float | None = Field(None, gt=0)
    goal_type: WeightGoalType = "loss"
    target_date: date | None = None
    created_at: datetime | None = None

    @model_validator(mode="after")
    def infer_goal_type(self) -> "WeightGoal":
        if self.starting_weight and self.target_weight:
            if self.target_weight < self.starting_weight - 1:
                object.__setattr__(self, "goal_type", "loss")
            elif self.target_weight > self.starting_weight + 1:
                object.__setattr__(self, "goal_type", "gain")
            else:
                object.__setattr__(self, "goal_type", "maintenance")
        return self


class WeightAnalytics(BaseModel):
    """
    Computed analytics for the weight tracker.
    Built by weight_service.py from WeightLog history.
    """

    current_weight: float
    starting_weight: float
    target_weight: float | None = None
    total_change: float = 0.0          # current - starting (negative = lost)
    remaining: float | None = None     # how much more to goal
    progress_pct: float = 0.0         # 0–100

    avg_weekly_change: float = 0.0    # kg/week (negative = losing)
    trend: WeightTrend = "stable"

    estimated_weeks: float | None = None   # ETA to goal
    estimated_date: date | None = None

    bmi: float | None = None
    bmi_category: str | None = None

    # Streak & stats
    days_tracked: int = 0
    min_weight: float | None = None
    max_weight: float | None = None

    @model_validator(mode="after")
    def compute_derived(self) -> "WeightAnalytics":
        self.total_change = round(self.current_weight - self.starting_weight, 2)

        if self.target_weight is not None:
            goal_change = self.target_weight - self.starting_weight
            if abs(goal_change) > 0:
                achieved = self.starting_weight - self.current_weight
                self.progress_pct = min(
                    round(abs(achieved) / abs(goal_change) * 100, 1), 100.0
                )
            self.remaining = round(self.target_weight - self.current_weight, 2)

            # ETA
            if self.avg_weekly_change != 0 and self.remaining is not None:
                weeks = self.remaining / self.avg_weekly_change
                if weeks > 0:
                    self.estimated_weeks = round(weeks, 1)

        return self
