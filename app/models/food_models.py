"""
app/models/food_models.py
─────────────────────────────────────────────
Pydantic v2 models for food, nutrition, and meals.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator


# ── Nutrition source literal ──────────────────
NutritionSource = Literal["USDA", "OpenFoodFacts", "IndianDB", "LLM_Estimate"]
FoodSource = Literal["text", "image", "manual"]
MealType = Literal["breakfast", "lunch", "dinner", "snack"]


class FoodItem(BaseModel):
    """
    A single food item as understood from user input.
    Populated by food_text_agent or vision_agent BEFORE nutrition lookup.
    """

    name: str = Field(..., description="Common food name, e.g. 'chicken biryani'")
    quantity_g: float | None = Field(None, ge=0, description="Weight in grams")
    quantity_desc: str | None = Field(
        None, description="Human description, e.g. '1 cup', '2 pieces'"
    )
    meal_type: MealType = Field(default="snack")
    source: FoodSource = Field(default="text")

    @field_validator("name")
    @classmethod
    def name_must_not_be_empty(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Food name cannot be empty")
        return v.lower()

    def to_dict(self) -> dict:
        return self.model_dump()


class NutritionInfo(BaseModel):
    """
    Per-item nutrition result AFTER cascade lookup.
    Attached to each FoodItem by nutrition_agent.
    """

    food_name: str
    quantity_g: float = Field(ge=0)
    calories: float = Field(ge=0, default=0.0)
    protein_g: float = Field(ge=0, default=0.0)
    carbs_g: float = Field(ge=0, default=0.0)
    fat_g: float = Field(ge=0, default=0.0)
    fiber_g: float = Field(ge=0, default=0.0)
    sodium_mg: float = Field(ge=0, default=0.0)
    nutrition_source: NutritionSource = Field(default="LLM_Estimate")
    confidence: float = Field(ge=0.0, le=1.0, default=1.0)
    low_confidence: bool = Field(default=False)

    @model_validator(mode="after")
    def flag_low_confidence(self) -> "NutritionInfo":
        if self.nutrition_source == "LLM_Estimate" or self.confidence < 0.6:
            object.__setattr__(self, "low_confidence", True)
        return self

    def scale_to(self, target_g: float) -> "NutritionInfo":
        """Return a new NutritionInfo scaled to target_g grams."""
        if self.quantity_g == 0:
            return self
        factor = target_g / self.quantity_g
        return self.model_copy(
            update={
                "quantity_g": target_g,
                "calories": round(self.calories * factor, 2),
                "protein_g": round(self.protein_g * factor, 2),
                "carbs_g": round(self.carbs_g * factor, 2),
                "fat_g": round(self.fat_g * factor, 2),
                "fiber_g": round(self.fiber_g * factor, 2),
                "sodium_mg": round(self.sodium_mg * factor, 2),
            }
        )


class NutritionResult(BaseModel):
    """
    Aggregated nutrition for an entire meal (all food items combined).
    """

    items: list[NutritionInfo] = Field(default_factory=list)
    meal_type: MealType = Field(default="snack")
    meal_id: int | None = Field(None)

    # Auto-computed totals
    total_calories: float = Field(default=0.0)
    total_protein: float = Field(default=0.0)
    total_carbs: float = Field(default=0.0)
    total_fat: float = Field(default=0.0)
    total_fiber: float = Field(default=0.0)
    total_sodium_mg: float = Field(default=0.0)

    @model_validator(mode="after")
    def compute_totals(self) -> "NutritionResult":
        self.total_calories = round(sum(i.calories for i in self.items), 2)
        self.total_protein = round(sum(i.protein_g for i in self.items), 2)
        self.total_carbs = round(sum(i.carbs_g for i in self.items), 2)
        self.total_fat = round(sum(i.fat_g for i in self.items), 2)
        self.total_fiber = round(sum(i.fiber_g for i in self.items), 2)
        self.total_sodium_mg = round(sum(i.sodium_mg for i in self.items), 2)
        return self

    def has_low_confidence_items(self) -> bool:
        return any(i.low_confidence for i in self.items)

    def to_dict(self) -> dict:
        return self.model_dump()


class MealItem(BaseModel):
    """
    A food item as stored in the `meal_items` DB table.
    """

    id: int | None = None
    meal_id: int
    food_name: str
    quantity_g: float | None = None
    quantity_desc: str | None = None
    calories: float = 0.0
    protein_g: float = 0.0
    carbs_g: float = 0.0
    fat_g: float = 0.0
    fiber_g: float = 0.0
    nutrition_source: NutritionSource = "USDA"
    confidence: float = 1.0
    source: FoodSource = "text"


class Meal(BaseModel):
    """
    A meal session as stored in the `meals` DB table.
    """

    id: int | None = None
    user_id: int = 1
    meal_type: MealType = "snack"
    logged_at: datetime | None = None
    image_path: str | None = None
    notes: str | None = None
    total_calories: float = 0.0
    total_protein: float = 0.0
    total_carbs: float = 0.0
    total_fat: float = 0.0
    total_fiber: float = 0.0
    items: list[MealItem] = Field(default_factory=list)
