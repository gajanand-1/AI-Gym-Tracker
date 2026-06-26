"""
app/ui/image_logger.py
─────────────────────────────────────────────
Upload a food photo → AI detects items → editable table → confirm → log.
This implements the Human-in-the-Loop confirmation step.
"""

from __future__ import annotations

import streamlit as st
import pandas as pd

from app.graph.runner import GymTrackerRunner
from app.services.vision_service import VisionService
from app.utils.helpers import new_session_id
from app.utils.date_utils import meal_time_label
from app.vision.image_processor import ImageProcessor


def _get_runner() -> GymTrackerRunner:
    if "runner" not in st.session_state:
        st.session_state["runner"] = GymTrackerRunner.get_instance()
    return st.session_state["runner"]


def render() -> None:
    """Render the image food logger page."""
    st.title("📷 Image Food Logger")
    st.caption(
        "Upload a food photo → AI detects items → review & edit quantities → confirm."
    )

    user_id = st.session_state.get("user_id", 1)
    session_id = st.session_state.get("session_id", new_session_id())

    # ── Step 1: Upload ────────────────────────────────────────────────────────
    st.markdown("### Step 1 — Upload Your Meal Photo")

    meal_type = st.selectbox(
        "Meal type",
        ["breakfast", "lunch", "dinner", "snack"],
        index=["breakfast", "lunch", "dinner", "snack"].index(meal_time_label()),
        key="img_meal_type",
    )

    uploaded = st.file_uploader(
        "Choose a food image",
        type=["jpg", "jpeg", "png", "webp"],
        key="food_image_upload",
    )

    if uploaded is None:
        st.info("📸 Upload a photo of your meal to get started.")
        # Clear any previous detection
        for key in ("detected_items_df", "image_path", "scene_desc"):
            st.session_state.pop(key, None)
        return

    # Show uploaded image
    col_img, col_info = st.columns([1, 1])
    with col_img:
        st.image(uploaded, caption="Uploaded meal", use_container_width=True)

    # ── Step 2: Detect ────────────────────────────────────────────────────────
    with col_info:
        st.markdown("### Step 2 — AI Detection")

        if st.button("🔍 Detect Food Items", type="primary", use_container_width=True):
            with st.spinner("Analysing with Groq Llama 4 Scout…"):
                try:
                    # Save to disk first
                    uploaded.seek(0)
                    img_path = ImageProcessor.save_streamlit_upload(uploaded)

                    # Run vision service directly (not through full graph)
                    import asyncio
                    from app.graph.runner import _run_async
                    result = _run_async(
                        VisionService.detect_foods(str(img_path), meal_type=meal_type)
                    )

                    items = result.get("items", [])
                    scene = result.get("scene_description", "")
                    error = result.get("error")

                    if error:
                        st.error(f"Detection failed: {error}")
                    elif not items:
                        st.warning("No food items detected. Try a clearer image.")
                    else:
                        st.success(f"✅ Detected {len(items)} item(s)!")
                        if scene:
                            st.caption(f"🎯 {scene}")

                        # Store detected items in session state
                        df = pd.DataFrame([
                            {
                                "name": i["name"],
                                "quantity_g": i.get("quantity_g") or 100.0,
                                "quantity_desc": i.get("quantity_desc", ""),
                                "confidence": f"{i.get('confidence', 0.7):.0%}",
                            }
                            for i in items
                        ])
                        st.session_state["detected_items_df"] = df
                        st.session_state["image_path"] = str(img_path)
                        st.session_state["scene_desc"] = scene

                except Exception as e:
                    st.error(f"Error: {e}")

    # ── Step 3: Edit & Confirm ────────────────────────────────────────────────
    if "detected_items_df" in st.session_state:
        st.divider()
        st.markdown("### Step 3 — Review & Edit Quantities")
        st.caption("Edit food names or quantities below before confirming.")

        edited_df = st.data_editor(
            st.session_state["detected_items_df"],
            num_rows="dynamic",
            use_container_width=True,
            column_config={
                "name": st.column_config.TextColumn("Food Name", width="medium"),
                "quantity_g": st.column_config.NumberColumn("Quantity (g)", min_value=1, max_value=2000, step=5),
                "quantity_desc": st.column_config.TextColumn("Description", width="small"),
                "confidence": st.column_config.TextColumn("AI Confidence", disabled=True, width="small"),
            },
            key="editable_food_table",
        )

        col_btn1, col_btn2 = st.columns([3, 1])
        with col_btn1:
            confirm_btn = st.button(
                "✅ Confirm & Log This Meal",
                type="primary",
                use_container_width=True,
            )
        with col_btn2:
            if st.button("🗑️ Clear", use_container_width=True):
                for key in ("detected_items_df", "image_path", "scene_desc"):
                    st.session_state.pop(key, None)
                st.rerun()

        if confirm_btn:
            # Build confirmed items from edited dataframe
            confirmed_items = []
            for _, row in edited_df.iterrows():
                name = str(row.get("name", "")).strip()
                qty = float(row.get("quantity_g", 100) or 100)
                if name:
                    confirmed_items.append({
                        "name": name,
                        "quantity_g": qty,
                        "quantity_desc": str(row.get("quantity_desc", "")) or f"{qty:.0f}g",
                        "meal_type": meal_type,
                        "source": "image",
                    })

            if not confirmed_items:
                st.warning("No food items to log. Add at least one item.")
            else:
                with st.spinner(f"Running nutrition cascade for {len(confirmed_items)} items…"):
                    runner = _get_runner()
                    result = runner.run_with_confirmed_items(
                        confirmed_food_items=confirmed_items,
                        image_path=st.session_state.get("image_path"),
                        meal_type=meal_type,
                        user_id=user_id,
                        session_id=session_id,
                    )

                response = result.get("response", "Meal logged!")
                st.success(response)
                st.balloons()

                # Clear detection state
                for key in ("detected_items_df", "image_path", "scene_desc"):
                    st.session_state.pop(key, None)
