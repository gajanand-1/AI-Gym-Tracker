"""
app/models/water_models.py
─────────────────────────────────────────────
Pydantic v2 models for water tracking.
"""

from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field, model_validator


class WaterLog(BaseModel):
    """A single water intake entry."""

    id: int | None = None
    user_id: int = 1
    amount_ml: float = Field(..., gt=0, le=5000, description="Volume in ml")
    logged_at: datetime | None = None

    @model_validator(mode="after")
    def set_defaults(self) -> "WaterLog":
        if self.logged_at is None:
            object.__setattr__(self, "logged_at", datetime.now())
        return self

    @property
    def amount_glasses(self) -> float:
        """Approximate 250 ml per glass."""
        return round(self.amount_ml / 250, 1)

    @property
    def amount_liters(self) -> float:
        return round(self.amount_ml / 1000, 2)


class WaterSummary(BaseModel):
    """
    Aggregated water intake for a specific day.
    Computed by summary_service or queried from daily_summary table.
    """

    date: date
    user_id: int = 1
    total_ml: float = Field(default=0.0, ge=0)
    goal_ml: float = Field(default=3000.0, ge=0)
    logs: list[WaterLog] = Field(default_factory=list)

    @property
    def progress_pct(self) -> float:
        if self.goal_ml == 0:
            return 0.0
        return min(round(self.total_ml / self.goal_ml * 100, 1), 100.0)

    @property
    def remaining_ml(self) -> float:
        return max(self.goal_ml - self.total_ml, 0.0)

    @property
    def total_liters(self) -> float:
        return round(self.total_ml / 1000, 2)

    @property
    def goal_liters(self) -> float:
        return round(self.goal_ml / 1000, 2)

    @property
    def status(self) -> str:
        pct = self.progress_pct
        if pct >= 100:
            return "goal_reached"
        elif pct >= 75:
            return "on_track"
        elif pct >= 50:
            return "halfway"
        else:
            return "low"
