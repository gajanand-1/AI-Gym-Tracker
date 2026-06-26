"""
app/models/user_models.py
─────────────────────────────────────────────
Pydantic v2 models for users and daily nutrition goals.
Schema is multi-user ready; MVP defaults to user_id=1.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ActivityLevel = Literal[
    "sedentary",          # little or no exercise
    "lightly_active",     # light exercise 1-3 days/week
    "moderately_active",  # moderate exercise 3-5 days/week
    "very_active",        # hard exercise 6-7 days/week
    "extra_active",       # very hard exercise + physical job
]

Gender = Literal["male", "female", "other", "prefer_not_to_say"]


class User(BaseModel):
    """Represents a user in the system."""

    id: int | None = None
    name: str = Field(default="User", min_length=1, max_length=100)
    email: str | None = None
    height_cm: float | None = Field(None, gt=0, le=300)
    age: int | None = Field(None, gt=0, le=130)
    gender: Gender | None = None
    activity_level: ActivityLevel | None = None
    created_at: datetime | None = None

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        return v.strip()

    def calculate_bmr(self) -> float | None:
        """
        Mifflin-St Jeor BMR estimate (kcal/day).
        Returns None if required fields are missing.
        """
        if not all([self.height_cm, self.age, self.gender]):
            return None
        # Requires weight — caller must pass current weight separately
        return None

    def calculate_tdee(self, weight_kg: float) -> float | None:
        """
        Total Daily Energy Expenditure using Mifflin-St Jeor + activity multiplier.
        """
        if not all([self.height_cm, self.age, self.gender, self.activity_level]):
            return None

        # BMR (Mifflin-St Jeor)
        if self.gender == "male":
            bmr = 10 * weight_kg + 6.25 * self.height_cm - 5 * self.age + 5
        else:
            bmr = 10 * weight_kg + 6.25 * self.height_cm - 5 * self.age - 161

        multipliers = {
            "sedentary": 1.2,
            "lightly_active": 1.375,
            "moderately_active": 1.55,
            "very_active": 1.725,
            "extra_active": 1.9,
        }
        return round(bmr * multipliers.get(self.activity_level or "sedentary", 1.2), 1)


class DailyGoal(BaseModel):
    """
    User's daily nutrition targets.
    Stored in `daily_goals` table, updated via Goals & Settings page.
    """

    id: int | None = None
    user_id: int = 1
    calories: float = Field(default=2000.0, ge=500, le=10000)
    protein_g: float = Field(default=150.0, ge=0, le=1000)
    carbs_g: float = Field(default=250.0, ge=0, le=2000)
    fat_g: float = Field(default=65.0, ge=0, le=500)
    fiber_g: float = Field(default=30.0, ge=0, le=200)
    water_ml: float = Field(default=3000.0, ge=0, le=20000)
    updated_at: datetime | None = None

    @property
    def macro_calories(self) -> float:
        """Calories from macros (for verification)."""
        return round(self.protein_g * 4 + self.carbs_g * 4 + self.fat_g * 9, 1)
