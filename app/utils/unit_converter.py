"""
app/utils/unit_converter.py
─────────────────────────────────────────────
Convert between food volume/weight units and common portion descriptions.

Used by:
  - food_text_agent   — "1 cup rice" → grams
  - water_agent       — "2 glasses"  → ml
  - vision_agent      — "medium bowl" → grams estimate
"""

from __future__ import annotations

import re
from typing import NamedTuple


class Conversion(NamedTuple):
    value: float
    unit: str
    confidence: float  # 0–1; lower for ambiguous descriptors


# ── Water / volume conversions (→ ml) ────────────────────────────────────────

WATER_UNITS_TO_ML: dict[str, float] = {
    # exact
    "ml": 1.0,
    "milliliter": 1.0,
    "millilitre": 1.0,
    "l": 1000.0,
    "liter": 1000.0,
    "litre": 1000.0,
    "cl": 10.0,
    "centiliter": 10.0,
    "dl": 100.0,
    "deciliter": 100.0,
    # approximate / cultural
    "glass": 250.0,
    "glasses": 250.0,
    "cup": 240.0,
    "cups": 240.0,
    "mug": 300.0,
    "mugs": 300.0,
    "bottle": 500.0,
    "bottles": 500.0,
    "small bottle": 350.0,
    "large bottle": 1000.0,
    "jug": 1000.0,
    "sip": 30.0,
    "gulp": 50.0,
    "oz": 29.574,
    "fl oz": 29.574,
    "pint": 473.0,
    "quart": 946.0,
}


# ── Food weight conversions (→ grams) ─────────────────────────────────────────
# These are approximate — actual density varies by food.

FOOD_UNITS_TO_G: dict[str, float] = {
    "g": 1.0,
    "gram": 1.0,
    "grams": 1.0,
    "kg": 1000.0,
    "kilogram": 1000.0,
    "kilograms": 1000.0,
    "oz": 28.35,
    "ounce": 28.35,
    "ounces": 28.35,
    "lb": 453.59,
    "lbs": 453.59,
    "pound": 453.59,
    "pounds": 453.59,
    # volume → weight (assumes water density — override per food type)
    "ml": 1.0,
    "l": 1000.0,
    "cup": 240.0,
    "cups": 240.0,
    "tbsp": 15.0,
    "tablespoon": 15.0,
    "tablespoons": 15.0,
    "tsp": 5.0,
    "teaspoon": 5.0,
    "teaspoons": 5.0,
}


# ── Portion descriptors → grams (food-agnostic estimates) ────────────────────

PORTION_DESCRIPTORS: dict[str, tuple[float, float]] = {
    # (grams, confidence)
    "small":          (100.0, 0.5),
    "medium":         (150.0, 0.5),
    "large":          (220.0, 0.5),
    "extra large":    (300.0, 0.4),
    "small bowl":     (150.0, 0.5),
    "medium bowl":    (250.0, 0.5),
    "large bowl":     (400.0, 0.4),
    "small plate":    (200.0, 0.5),
    "medium plate":   (350.0, 0.4),
    "large plate":    (500.0, 0.4),
    "handful":        (30.0,  0.4),
    "fistful":        (40.0,  0.4),
    "piece":          (80.0,  0.5),
    "pieces":         (80.0,  0.5),
    "slice":          (60.0,  0.5),
    "slices":         (60.0,  0.5),
    "serving":        (150.0, 0.6),
    "portion":        (150.0, 0.5),
}


class UnitConverter:
    """Static utility class for all unit conversions."""

    # ── Water ─────────────────────────────────────────────────────────────────

    @staticmethod
    def water_to_ml(amount: float, unit: str) -> float | None:
        """
        Convert water amount to ml.
        Returns None if the unit is unrecognised.

        Examples:
            water_to_ml(2, "glasses")  → 500.0
            water_to_ml(1.5, "liters") → 1500.0
            water_to_ml(500, "ml")     → 500.0
        """
        key = unit.lower().strip()
        factor = WATER_UNITS_TO_ML.get(key)
        if factor is None:
            return None
        return round(amount * factor, 1)

    @staticmethod
    def parse_water_text(text: str) -> float | None:
        """
        Try to extract a water amount in ml from free text.

        Examples:
            "drank 3 glasses of water" → 750.0
            "500ml water"              → 500.0
            "2 liters"                 → 2000.0
            "had some water"           → 250.0  (1 glass default)
        """
        text_lower = text.lower()

        # Try numeric + unit patterns (most specific first)
        patterns = [
            r"(\d+(?:\.\d+)?)\s*(liters?|litres?|l\b)",
            r"(\d+(?:\.\d+)?)\s*(milliliters?|millilitres?|ml\b)",
            r"(\d+(?:\.\d+)?)\s*(glasses?|cups?|mugs?|bottles?|pints?|oz|fl\s*oz)",
        ]
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                amount = float(match.group(1))
                unit = match.group(2).rstrip("s").strip()
                result = UnitConverter.water_to_ml(amount, unit)
                if result:
                    return result

        # Bare number — assume ml if > 50, else glasses
        bare = re.search(r"(\d+(?:\.\d+)?)", text_lower)
        if bare:
            val = float(bare.group(1))
            if val > 50:
                return val           # treat as ml
            else:
                return val * 250     # treat as glasses

        # Vague ("had some water", "drank water") → 1 glass default
        if any(w in text_lower for w in ["water", "drink", "drank", "hydrat"]):
            return 250.0

        return None

    # ── Food ──────────────────────────────────────────────────────────────────

    @staticmethod
    def food_to_grams(amount: float, unit: str) -> float | None:
        """
        Convert food amount to grams.
        Returns None if unit is unrecognised.
        """
        key = unit.lower().strip()
        factor = FOOD_UNITS_TO_G.get(key)
        if factor is None:
            return None
        return round(amount * factor, 1)

    @staticmethod
    def portion_to_grams(descriptor: str) -> tuple[float, float] | None:
        """
        Convert a portion descriptor to (grams, confidence).
        Returns None if unrecognised.

        Examples:
            portion_to_grams("medium bowl")  → (250.0, 0.5)
            portion_to_grams("large plate")  → (500.0, 0.4)
        """
        key = descriptor.lower().strip()
        return PORTION_DESCRIPTORS.get(key)

    @staticmethod
    def parse_quantity(text: str) -> tuple[float | None, str | None]:
        """
        Extract (quantity_g, quantity_desc) from a natural language food description.

        Returns (grams, description) where grams may be None if only a
        non-gram descriptor is found.

        Examples:
            "200g"              → (200.0, "200g")
            "1 cup"             → (240.0, "1 cup")
            "2 pieces"          → (160.0, "2 pieces")
            "a medium bowl"     → (250.0, "medium bowl")
            "some"              → (None,  None)
        """
        text_lower = text.lower().strip()

        # Direct gram/kg/oz patterns
        match = re.search(r"(\d+(?:\.\d+)?)\s*(kg|g|oz|lb|lbs)\b", text_lower)
        if match:
            amount = float(match.group(1))
            unit = match.group(2)
            grams = UnitConverter.food_to_grams(amount, unit)
            return grams, f"{match.group(1)}{unit}"

        # Number + volume unit
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(cups?|tbsp|tsp|tablespoons?|teaspoons?|ml|l\b)", text_lower
        )
        if match:
            amount = float(match.group(1))
            unit = match.group(2).rstrip("s")
            grams = UnitConverter.food_to_grams(amount, unit)
            desc = f"{match.group(1)} {match.group(2)}"
            return grams, desc

        # Number + portion word
        match = re.search(
            r"(\d+(?:\.\d+)?)\s*(pieces?|slices?|servings?|portions?)\b", text_lower
        )
        if match:
            amount = float(match.group(1))
            unit_word = match.group(2).rstrip("s")
            base_g = PORTION_DESCRIPTORS.get(unit_word, (80.0, 0.5))[0]
            return round(amount * base_g, 1), f"{match.group(1)} {match.group(2)}"

        # Descriptor (small/medium/large bowl/plate/etc.)
        for desc_key, (grams, _conf) in sorted(
            PORTION_DESCRIPTORS.items(), key=lambda x: -len(x[0])
        ):
            if desc_key in text_lower:
                return grams, desc_key

        return None, None

    # ── Weight ────────────────────────────────────────────────────────────────

    @staticmethod
    def kg_to_lbs(kg: float) -> float:
        return round(kg * 2.20462, 1)

    @staticmethod
    def lbs_to_kg(lbs: float) -> float:
        return round(lbs / 2.20462, 2)

    @staticmethod
    def cm_to_inches(cm: float) -> float:
        return round(cm / 2.54, 1)

    @staticmethod
    def inches_to_cm(inches: float) -> float:
        return round(inches * 2.54, 1)
