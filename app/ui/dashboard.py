"""
app/ui/dashboard.py
─────────────────────────────────────────────
Main dashboard page — daily overview, progress, recent meals.
"""

from __future__ import annotations

import streamlit as st

from app.services.summary_service import SummaryService
from app.tools.db_tools import get_daily_goals, get_recent_meals, get_weight_history, get_weight_goal
from app.ui.charts import (
    macro_donut,
    weekly_calories_chart,
    water_ring,
    macro_progress_bars,
)
from app.utils.date_utils import format_date, today_str
from app.utils.helpers import format_calories, format_ml, format_pct, pct_color
from datetime import date


def render() -> None:
    """Render the dashboard page."""
    st.title("🏠 Dashboard")
    st.caption(f"📅 {format_date(date.today(), 'long')}")

    user_id = st.session_state.get("user_id", 1)

    # ── Fetch data ─────────────────────────────────────────────────────────────
    summary = SummaryService.get_today_summary(user_id)
    goals = get_daily_goals(user_id)
    streak = SummaryService.get_logging_streak(user_id)

    # ── Top metric cards ───────────────────────────────────────────────────────
    col1, col2, col3, col4 = st.columns(4)
    with col1:
        cal_pct = summary.get("calories_pct", 0)
        st.metric(
            "🔥 Calories",
            f"{summary.get('calories_eaten', 0):.0f} kcal",
            f"{summary.get('calories_remaining', 0):.0f} remaining",
            delta_color="inverse",
        )
    with col2:
        st.metric(
            "💪 Protein",
            f"{summary.get('protein_eaten', 0):.0f}g",
            f"Goal: {goals.protein_g:.0f}g",
            delta_color="off",
        )
    with col3:
        water_pct = summary.get("water_pct", 0)
        st.metric(
            "💧 Water",
            format_ml(summary.get("water_ml", 0)),
            f"{summary.get('water_pct', 0):.0f}% of goal",
            delta_color="off",
        )
    with col4:
        weight_hist = get_weight_history(user_id, limit=2)
        current_w = float(weight_hist[0]["weight_kg"]) if weight_hist else None
        prev_w = float(weight_hist[1]["weight_kg"]) if len(weight_hist) > 1 else current_w
        w_delta = f"{current_w - prev_w:+.1f} kg" if current_w and prev_w and current_w != prev_w else "No data"
        st.metric(
            "⚖️ Weight",
            f"{current_w:.1f} kg" if current_w else "—",
            w_delta if current_w else "Log your weight",
        )

    st.divider()

    # ── Progress bars + Macro donut ────────────────────────────────────────────
    left, right = st.columns([3, 2])

    with left:
        eaten = {
            "calories": summary.get("calories_eaten", 0),
            "protein": summary.get("protein_eaten", 0),
            "carbs": summary.get("carbs_eaten", 0),
            "fat": summary.get("fat_eaten", 0),
            "fiber": summary.get("fiber_eaten", 0),
            "water_ml": summary.get("water_ml", 0),
        }
        goal_vals = {
            "calories": goals.calories,
            "protein": goals.protein_g,
            "carbs": goals.carbs_g,
            "fat": goals.fat_g,
            "fiber": goals.fiber_g,
            "water_ml": goals.water_ml,
        }
        st.plotly_chart(
            macro_progress_bars(eaten, goal_vals, "Today's Progress"),
            use_container_width=True,
        )

    with right:
        st.plotly_chart(
            macro_donut(
                summary.get("protein_eaten", 0),
                summary.get("carbs_eaten", 0),
                summary.get("fat_eaten", 0),
            ),
            use_container_width=True,
        )

    # ── Water ring + streak ────────────────────────────────────────────────────
    col_w, col_s = st.columns([1, 1])
    with col_w:
        st.markdown("**💧 Water Today**")
        st.plotly_chart(
            water_ring(summary.get("water_ml", 0), goals.water_ml or 3000),
            use_container_width=True,
        )
    with col_s:
        st.markdown("**🔥 Logging Streak**")
        if streak > 0:
            st.markdown(
                f"<div style='text-align:center;font-size:48px;font-weight:bold;"
                f"color:#f39c12;padding:20px'>{streak} 🔥<br>"
                f"<span style='font-size:16px;color:#7f8c8d'>days in a row</span></div>",
                unsafe_allow_html=True,
            )
        else:
            st.info("Log your first meal to start your streak! 🚀")

    st.divider()

    # ── Weekly chart ───────────────────────────────────────────────────────────
    week_data = SummaryService.get_week_summary(user_id)
    st.plotly_chart(
        weekly_calories_chart(week_data["days"], goals.calories or 2000),
        use_container_width=True,
    )

    # ── Recent meals ───────────────────────────────────────────────────────────
    st.markdown("### 🍽️ Recent Meals")
    recent = get_recent_meals(user_id, limit=5)

    if not recent:
        st.info("No meals logged yet. Use the Chat or Image Logger to log your first meal!")
    else:
        for meal in recent:
            with st.expander(
                f"**{meal['meal_type'].title()}** — "
                f"{meal.get('total_calories', 0):.0f} kcal",
                expanded=False,
            ):
                c1, c2, c3 = st.columns(3)
                c1.markdown(f"🕐 {meal.get('logged_at', '')[:16]}")
                c2.markdown(f"💪 Protein: **{meal.get('total_protein', 0):.0f}g**")
                c3.markdown(f"⚡ Calories: **{meal.get('total_calories', 0):.0f} kcal**")

    # ── Quick action buttons ──────────────────────────────────────────────────
    st.divider()
    st.markdown("### ⚡ Quick Actions")
    qa1, qa2, qa3, qa4 = st.columns(4)
    with qa1:
        if st.button("💬 Log via Chat", use_container_width=True):
            st.session_state["page"] = "💬 Chat"
            st.rerun()
    with qa2:
        if st.button("📷 Log Image", use_container_width=True):
            st.session_state["page"] = "📷 Image Logger"
            st.rerun()
    with qa3:
        if st.button("💧 Log Water", use_container_width=True):
            st.session_state["page"] = "💧 Water"
            st.rerun()
    with qa4:
        if st.button("⚖️ Log Weight", use_container_width=True):
            st.session_state["page"] = "⚖️ Weight"
            st.rerun()
