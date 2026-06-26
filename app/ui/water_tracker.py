"""
app/ui/water_tracker.py
─────────────────────────────────────────────
Water intake tracker with quick-add buttons and daily progress.
"""

from __future__ import annotations

import streamlit as st

from app.tools.db_tools import get_daily_goals, get_water_for_date, log_water
from app.ui.charts import water_ring
from app.utils.date_utils import today_str
from app.utils.helpers import format_ml


def render() -> None:
    """Render the water tracker page."""
    st.title("💧 Water Tracker")
    st.caption("Stay hydrated — track your daily water intake.")

    user_id = st.session_state.get("user_id", 1)
    today = today_str()
    goals = get_daily_goals(user_id)
    water_goal = goals.water_ml or 3000
    water_today = get_water_for_date(user_id, today)

    # ── Progress display ───────────────────────────────────────────────────────
    col_ring, col_stats = st.columns([1, 2])

    with col_ring:
        st.plotly_chart(water_ring(water_today, water_goal), use_container_width=True)

    with col_stats:
        pct = min(water_today / water_goal * 100, 100) if water_goal else 0
        remaining = max(water_goal - water_today, 0)

        st.metric("Today's Intake", format_ml(water_today), f"{pct:.0f}% of goal")
        st.progress(min(pct / 100, 1.0))
        st.caption(f"Goal: {format_ml(water_goal)}  |  Remaining: **{format_ml(remaining)}**")

        if pct >= 100:
            st.success("🎉 Daily goal reached! Great hydration!")
        elif pct >= 75:
            st.info(f"👍 Almost there! Just {format_ml(remaining)} more to go.")
        elif pct >= 50:
            st.warning(f"⚠️ Halfway! Drink {format_ml(remaining)} more.")
        else:
            st.error(f"🚨 Low hydration! Need {format_ml(remaining)} more today.")

    st.divider()

    # ── Quick-add buttons ─────────────────────────────────────────────────────
    st.markdown("### ⚡ Quick Add")
    q1, q2, q3, q4, q5 = st.columns(5)

    quick_amounts = [
        (q1, "🥛 Glass", 250),
        (q2, "☕ Mug", 300),
        (q3, "🍶 500ml", 500),
        (q4, "🫙 750ml", 750),
        (q5, "🍼 1 Litre", 1000),
    ]

    for col, label, ml in quick_amounts:
        with col:
            if st.button(f"{label}\n({ml}ml)", use_container_width=True, key=f"qa_{ml}"):
                log_water(user_id, float(ml))
                st.success(f"💧 +{ml}ml logged!")
                st.rerun()

    # ── Custom amount ─────────────────────────────────────────────────────────
    st.markdown("### 🔧 Custom Amount")
    cust_col1, cust_col2 = st.columns([2, 1])

    with cust_col1:
        custom_amount = st.number_input(
            "Amount (ml)",
            min_value=10,
            max_value=5000,
            value=250,
            step=50,
            key="custom_water_ml",
        )

    with cust_col2:
        st.write("")  # spacer
        st.write("")
        if st.button("Log Custom", type="primary", use_container_width=True):
            log_water(user_id, float(custom_amount))
            st.success(f"💧 +{custom_amount}ml logged!")
            st.rerun()

    # ── Today's logs ─────────────────────────────────────────────────────────
    st.divider()
    st.markdown("### 📋 Today's Log")

    from app.database.connection import db_execute
    rows = db_execute(
        """
        SELECT amount_ml, logged_at FROM water_logs
        WHERE user_id=? AND DATE(logged_at)=? ORDER BY logged_at DESC
        """,
        (user_id, today),
    )

    if not rows:
        st.info("No water logged yet today. Start by clicking a quick-add button above!")
    else:
        import pandas as pd
        df = pd.DataFrame([
            {"Time": str(r["logged_at"])[11:16], "Amount": format_ml(r["amount_ml"])}
            for r in rows
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)

    # ── Sidebar goal editor ───────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("---")
        st.markdown("**💧 Water Goal**")
        new_goal = st.number_input(
            "Daily goal (ml)",
            min_value=500, max_value=10000,
            value=int(water_goal), step=250,
            key="water_goal_edit",
        )
        if st.button("Update Goal", key="update_water_goal"):
            from app.tools.db_tools import update_daily_goals
            update_daily_goals(user_id, {"water_ml": float(new_goal)})
            st.success(f"Goal updated to {format_ml(new_goal)}")
            st.rerun()
