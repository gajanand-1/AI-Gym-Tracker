"""
app/ui/weight_tracker.py
─────────────────────────────────────────────
Weight logging, history chart, and analytics.
"""

from __future__ import annotations

import streamlit as st
from datetime import date

from app.services.weight_service import WeightService
from app.tools.db_tools import get_weight_goal, get_weight_history
from app.ui.charts import weight_history_chart
from app.utils.date_utils import today_str


def render() -> None:
    """Render the weight tracker page."""
    st.title("⚖️ Weight Tracker")
    st.caption("Log your weight daily and track progress toward your goal.")

    user_id = st.session_state.get("user_id", 1)

    history = get_weight_history(user_id, limit=90)
    goal = get_weight_goal(user_id)
    analytics = WeightService.get_analytics(user_id)

    # ── Log weight today ───────────────────────────────────────────────────────
    st.markdown("### Log Weight")
    col_w, col_d, col_btn = st.columns([2, 2, 1])

    with col_w:
        weight_val = st.number_input(
            "Weight (kg)",
            min_value=20.0, max_value=500.0,
            value=float(history[0]["weight_kg"]) if history else 70.0,
            step=0.1,
            format="%.1f",
            key="weight_input",
        )
    with col_d:
        log_date = st.date_input("Date", value=date.today(), key="weight_date_input")
    with col_btn:
        st.write("")  # spacer
        st.write("")
        if st.button("Log", type="primary", use_container_width=True):
            result = WeightService.log_weight_entry(
                user_id=user_id,
                weight_kg=float(weight_val),
                log_date=str(log_date),
            )
            st.success(f"⚖️ {weight_val:.1f} kg logged for {log_date}!")
            if result.get("change_message"):
                st.caption(result["change_message"])
            st.rerun()

    st.divider()

    # ── Analytics cards ────────────────────────────────────────────────────────
    if analytics:
        st.markdown("### 📊 Analytics")
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            st.metric("Current", f"{analytics.current_weight:.1f} kg")
        with c2:
            st.metric(
                "Change",
                f"{analytics.total_change:+.1f} kg",
                delta_color="inverse" if (goal and goal.goal_type == "loss") else "normal",
            )
        with c3:
            if analytics.target_weight:
                st.metric("Goal", f"{analytics.target_weight:.1f} kg",
                          f"{analytics.progress_pct:.0f}% there")
            else:
                st.metric("Goal", "Not set")
        with c4:
            trend_emoji = {"decreasing": "📉", "increasing": "📈", "stable": "➡️"}.get(analytics.trend, "")
            st.metric("Trend", f"{trend_emoji} {analytics.trend.title()}",
                      f"{analytics.avg_weekly_change:+.2f} kg/week")

        if analytics.bmi:
            st.caption(
                f"📊 BMI: **{analytics.bmi}** ({analytics.bmi_category}) | "
                f"Tracking {analytics.days_tracked} days"
            )
        if analytics.estimated_weeks and analytics.estimated_date:
            st.info(
                f"⏱️ At your current pace, you'll reach your goal in "
                f"~{analytics.estimated_weeks:.0f} weeks ({analytics.estimated_date.strftime('%b %Y')})"
            )
    else:
        st.info("Log at least 2 weight entries to see analytics.")

    # ── History chart ─────────────────────────────────────────────────────────
    st.markdown("### 📈 Weight History")
    chart_data = WeightService.get_history_for_chart(user_id, days=60)
    goal_w = goal.target_weight if goal else None
    st.plotly_chart(
        weight_history_chart(chart_data, goal_w),
        use_container_width=True,
    )

    # ── Set goal ──────────────────────────────────────────────────────────────
    st.divider()
    st.markdown("### 🎯 Set Weight Goal")
    cg1, cg2, cg3 = st.columns(3)
    with cg1:
        target_w = st.number_input(
            "Target weight (kg)",
            min_value=20.0, max_value=500.0,
            value=float(goal.target_weight) if goal and goal.target_weight else 70.0,
            step=0.5, format="%.1f",
        )
    with cg2:
        goal_type = st.selectbox(
            "Goal type",
            ["loss", "gain", "maintenance"],
            index=["loss", "gain", "maintenance"].index(goal.goal_type if goal else "loss"),
        )
    with cg3:
        target_date = st.date_input(
            "Target date (optional)",
            value=None,
            key="goal_target_date",
        )

    if st.button("Save Weight Goal", type="primary"):
        WeightService.set_weight_goal(
            user_id=user_id,
            target_weight=float(target_w),
            goal_type=goal_type,
            target_date=str(target_date) if target_date else None,
        )
        st.success(f"🎯 Goal set: {target_w:.1f} kg ({goal_type})")
        st.rerun()

    # ── History table ─────────────────────────────────────────────────────────
    if history:
        st.divider()
        st.markdown("### 📋 Log History")
        import pandas as pd
        df = pd.DataFrame([
            {
                "Date": h["date"],
                "Weight (kg)": float(h["weight_kg"]),
                "Notes": h.get("notes", "") or "",
            }
            for h in history[:30]
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)
