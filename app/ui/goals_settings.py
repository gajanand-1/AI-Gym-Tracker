"""
app/ui/goals_settings.py
─────────────────────────────────────────────
Goals & settings — edit nutrition targets, user profile, weight goal.
"""

from __future__ import annotations

import streamlit as st

from app.tools.db_tools import (
    get_daily_goals,
    get_user,
    get_weight_goal,
    update_daily_goals,
    update_user,
)
from app.services.weight_service import WeightService
from app import config


def render() -> None:
    """Render the goals & settings page."""
    st.title("🎯 Goals & Settings")
    st.caption("Personalise your nutrition goals and profile.")

    user_id = st.session_state.get("user_id", 1)
    goals = get_daily_goals(user_id)
    user = get_user(user_id)
    weight_goal = get_weight_goal(user_id)

    tab_nutrition, tab_profile, tab_weight, tab_app = st.tabs([
        "🥗 Nutrition Goals", "👤 Profile", "⚖️ Weight Goal", "⚙️ App Settings"
    ])

    # ── Nutrition Goals ────────────────────────────────────────────────────────
    with tab_nutrition:
        st.markdown("### Daily Nutrition Targets")
        st.caption("These targets are used to calculate your progress on the dashboard.")

        with st.form("nutrition_goals_form"):
            col1, col2 = st.columns(2)
            with col1:
                new_calories = st.number_input("🔥 Calories (kcal)", 500, 10000,
                                               int(goals.calories), 50)
                new_protein = st.number_input("💪 Protein (g)", 10, 500,
                                              int(goals.protein_g), 5)
                new_carbs = st.number_input("🌾 Carbs (g)", 10, 1000,
                                            int(goals.carbs_g), 10)
            with col2:
                new_fat = st.number_input("🥑 Fat (g)", 10, 400,
                                          int(goals.fat_g), 5)
                new_fiber = st.number_input("🥦 Fiber (g)", 5, 150,
                                            int(goals.fiber_g), 1)
                new_water = st.number_input("💧 Water (ml)", 500, 10000,
                                            int(goals.water_ml), 250)

            macro_cal = new_protein * 4 + new_carbs * 4 + new_fat * 9
            st.caption(
                f"📊 Macro calories: **{macro_cal:.0f} kcal** "
                f"({'≈ matches' if abs(macro_cal - new_calories) < 100 else '⚠️ differs from'} "
                f"calorie goal of {new_calories} kcal)"
            )

            submitted = st.form_submit_button("💾 Save Nutrition Goals", type="primary")
            if submitted:
                update_daily_goals(user_id, {
                    "calories": float(new_calories),
                    "protein_g": float(new_protein),
                    "carbs_g": float(new_carbs),
                    "fat_g": float(new_fat),
                    "fiber_g": float(new_fiber),
                    "water_ml": float(new_water),
                })
                st.success("✅ Nutrition goals saved!")
                st.rerun()

        # Quick presets
        st.markdown("#### ⚡ Quick Presets")
        pc1, pc2, pc3 = st.columns(3)
        presets = {
            "Weight Loss (1500 kcal)": dict(calories=1500, protein_g=120, carbs_g=160, fat_g=50, fiber_g=30, water_ml=3000),
            "Maintenance (2000 kcal)": dict(calories=2000, protein_g=150, carbs_g=220, fat_g=65, fiber_g=30, water_ml=3000),
            "Muscle Gain (2500 kcal)": dict(calories=2500, protein_g=180, carbs_g=280, fat_g=80, fiber_g=35, water_ml=3500),
        }
        for col, (name, vals) in zip([pc1, pc2, pc3], presets.items()):
            with col:
                if st.button(name, use_container_width=True, key=f"preset_{name[:5]}"):
                    update_daily_goals(user_id, vals)
                    st.success(f"✅ Preset applied: {name}")
                    st.rerun()

    # ── Profile ────────────────────────────────────────────────────────────────
    with tab_profile:
        st.markdown("### Your Profile")
        st.caption("Used for TDEE calculation and personalised coaching.")

        with st.form("profile_form"):
            c1, c2 = st.columns(2)
            with c1:
                new_name = st.text_input("Name", user.name if user else "User")
                new_age = st.number_input("Age", 10, 100,
                                          user.age or 25)
                new_height = st.number_input("Height (cm)", 100, 250,
                                             int(user.height_cm or 170))
            with c2:
                new_gender = st.selectbox(
                    "Gender",
                    ["male", "female", "other", "prefer_not_to_say"],
                    index=["male", "female", "other", "prefer_not_to_say"].index(
                        user.gender or "male"
                    ) if user and user.gender else 0,
                )
                new_activity = st.selectbox(
                    "Activity Level",
                    ["sedentary", "lightly_active", "moderately_active", "very_active", "extra_active"],
                    index=["sedentary", "lightly_active", "moderately_active", "very_active", "extra_active"].index(
                        user.activity_level or "moderately_active"
                    ) if user and user.activity_level else 2,
                )
                new_email = st.text_input("Email (optional)", user.email or "" if user else "")

            saved = st.form_submit_button("💾 Save Profile", type="primary")
            if saved:
                update_user(user_id, {
                    "name": new_name,
                    "age": int(new_age),
                    "height_cm": float(new_height),
                    "gender": new_gender,
                    "activity_level": new_activity,
                    "email": new_email or None,
                })
                st.success("✅ Profile saved!")
                st.rerun()

    # ── Weight Goal ────────────────────────────────────────────────────────────
    with tab_weight:
        st.markdown("### Weight Goal")

        with st.form("weight_goal_form"):
            wc1, wc2 = st.columns(2)
            with wc1:
                tw = st.number_input(
                    "Target weight (kg)", 20.0, 300.0,
                    float(weight_goal.target_weight) if weight_goal and weight_goal.target_weight else 70.0,
                    0.5, "%.1f",
                )
                gt = st.selectbox(
                    "Goal type",
                    ["loss", "gain", "maintenance"],
                    index=["loss", "gain", "maintenance"].index(
                        weight_goal.goal_type if weight_goal else "loss"
                    ),
                )
            with wc2:
                td = st.date_input("Target date (optional)", value=None)

            if st.form_submit_button("💾 Save Weight Goal", type="primary"):
                WeightService.set_weight_goal(
                    user_id=user_id,
                    target_weight=float(tw),
                    goal_type=gt,
                    target_date=str(td) if td else None,
                )
                st.success(f"✅ Weight goal set: {tw:.1f} kg ({gt})")
                st.rerun()

    # ── App Settings ───────────────────────────────────────────────────────────
    with tab_app:
        st.markdown("### App Settings")

        issues = config.validate_config()
        if issues:
            for issue in issues:
                st.warning(f"⚠️ {issue}")
        else:
            st.success("✅ All API keys configured correctly.")

        st.markdown("**API Status**")
        api_col1, api_col2 = st.columns(2)
        with api_col1:
            st.metric("Groq API Key", "✅ Set" if config.GROQ_API_KEY else "❌ Missing")
            st.metric("USDA API Key", "✅ Set" if config.USDA_API_KEY else "⚠️ Not set (optional)")
        with api_col2:
            st.metric("Vision Model", config.VISION_MODEL.split("/")[-1])
            st.metric("Text Model", config.TEXT_MODEL)

        st.markdown("**Database**")
        st.code(str(config.DB_PATH))

        st.markdown("**Indian Food DB**")
        try:
            from app.tools.indian_food_db import IndianFoodDB
            names = IndianFoodDB.all_names()
            st.metric("Items loaded", len(names))
        except Exception as e:
            st.error(f"Could not load: {e}")
