"""
app/ui/meal_history.py
─────────────────────────────────────────────
Browse logged meals by date with full nutritional breakdown.
"""

from __future__ import annotations

import streamlit as st
from datetime import date, timedelta

from app.tools.db_tools import get_daily_goals, get_meals_for_date
from app.utils.date_utils import format_date, today_str
from app.utils.helpers import format_calories


def render() -> None:
    """Render the meal history page."""
    st.title("🍽️ Meal History")
    st.caption("Browse and review all your logged meals.")

    user_id = st.session_state.get("user_id", 1)

    # ── Date picker ────────────────────────────────────────────────────────────
    col_date, col_nav1, col_nav2 = st.columns([3, 1, 1])

    if "history_date" not in st.session_state:
        st.session_state["history_date"] = date.today()

    with col_nav1:
        if st.button("◀ Prev", use_container_width=True):
            st.session_state["history_date"] -= timedelta(days=1)
            st.rerun()
    with col_nav2:
        if st.button("Next ▶", use_container_width=True, disabled=st.session_state["history_date"] >= date.today()):
            st.session_state["history_date"] += timedelta(days=1)
            st.rerun()
    with col_date:
        selected_date = st.date_input(
            "Date",
            value=st.session_state["history_date"],
            max_value=date.today(),
            key="meal_history_date",
        )
        if selected_date != st.session_state["history_date"]:
            st.session_state["history_date"] = selected_date
            st.rerun()

    date_str = str(st.session_state["history_date"])
    date_label = format_date(st.session_state["history_date"], "relative")
    st.markdown(f"### Meals for {date_label} ({date_str})")

    # ── Fetch meals ────────────────────────────────────────────────────────────
    meals = get_meals_for_date(user_id, date_str)
    goals = get_daily_goals(user_id)

    if not meals:
        st.info(f"No meals logged for {date_label}. Use Chat or Image Logger to add meals.")
        return

    # ── Daily totals ───────────────────────────────────────────────────────────
    total_cal = sum(m.get("total_calories", 0) for m in meals)
    total_prot = sum(m.get("total_protein", 0) for m in meals)
    total_carbs = sum(m.get("total_carbs", 0) for m in meals)
    total_fat = sum(m.get("total_fat", 0) for m in meals)
    total_fiber = sum(m.get("total_fiber", 0) for m in meals)

    st.markdown("#### 📊 Daily Totals")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Calories", f"{total_cal:.0f} kcal",
              f"{total_cal/goals.calories*100:.0f}% of {goals.calories:.0f}",
              delta_color="off")
    c2.metric("Protein", f"{total_prot:.0f}g",
              f"Goal: {goals.protein_g:.0f}g", delta_color="off")
    c3.metric("Carbs", f"{total_carbs:.0f}g",
              f"Goal: {goals.carbs_g:.0f}g", delta_color="off")
    c4.metric("Fat", f"{total_fat:.0f}g",
              f"Goal: {goals.fat_g:.0f}g", delta_color="off")
    c5.metric("Fiber", f"{total_fiber:.0f}g",
              f"Goal: {goals.fiber_g:.0f}g", delta_color="off")

    st.divider()

    # ── Meal cards ─────────────────────────────────────────────────────────────
    meal_icons = {
        "breakfast": "🌅", "lunch": "☀️",
        "dinner": "🌙", "snack": "🍎",
    }

    for meal in meals:
        meal_type = meal.get("meal_type", "snack")
        icon = meal_icons.get(meal_type, "🍽️")
        time_str = str(meal.get("logged_at", ""))[:16].split("T")[-1] if meal.get("logged_at") else ""
        cal = meal.get("total_calories", 0)

        with st.expander(
            f"{icon} **{meal_type.title()}** "
            f"— {cal:.0f} kcal"
            + (f" at {time_str}" if time_str else ""),
            expanded=True,
        ):
            # Meal summary row
            sm1, sm2, sm3, sm4 = st.columns(4)
            sm1.markdown(f"🔥 **{meal.get('total_calories', 0):.0f}** kcal")
            sm2.markdown(f"💪 **{meal.get('total_protein', 0):.0f}g** protein")
            sm3.markdown(f"🌾 **{meal.get('total_carbs', 0):.0f}g** carbs")
            sm4.markdown(f"🥑 **{meal.get('total_fat', 0):.0f}g** fat")

            # Items list
            items = meal.get("items", [])
            if items:
                st.markdown("**Items:**")
                for item in items:
                    qty = f"{item['quantity_g']:.0f}g" if item.get("quantity_g") else "?"
                    src_note = (
                        " ⚠️ *estimated*"
                        if item.get("source") == "LLM_Estimate"
                        else ""
                    )
                    st.markdown(
                        f"  • **{item['food_name'].title()}** ({qty}) — "
                        f"{item.get('calories', 0):.0f} kcal | "
                        f"P:{item.get('protein_g', 0):.0f}g "
                        f"C:{item.get('carbs_g', 0):.0f}g "
                        f"F:{item.get('fat_g', 0):.0f}g"
                        f"{src_note}"
                    )
