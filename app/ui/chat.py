"""
app/ui/chat.py
─────────────────────────────────────────────
Chat interface — log food, water, weight, or ask coaching questions
using natural language. Streams through the LangGraph pipeline.
"""

from __future__ import annotations

import streamlit as st

from app.graph.runner import GymTrackerRunner
from app.tools.db_tools import get_conversation_history, save_message
from app.utils.helpers import new_session_id


def _get_runner() -> GymTrackerRunner:
    """Cached runner — built once per Streamlit session."""
    if "runner" not in st.session_state:
        st.session_state["runner"] = GymTrackerRunner.get_instance()
    return st.session_state["runner"]


def _init_session() -> None:
    if "session_id" not in st.session_state:
        st.session_state["session_id"] = new_session_id()
    if "chat_messages" not in st.session_state:
        # Load last N messages from DB for context
        user_id = st.session_state.get("user_id", 1)
        session_id = st.session_state["session_id"]
        history = get_conversation_history(user_id, session_id, limit=20)
        st.session_state["chat_messages"] = [
            {"role": h["role"], "content": h["content"]} for h in history
        ]


def render() -> None:
    """Render the chat interface page."""
    st.title("💬 AI Chat Logger")
    st.caption(
        "Log food, water, weight in plain English — or ask your AI coach anything."
    )

    _init_session()
    user_id = st.session_state.get("user_id", 1)
    session_id = st.session_state["session_id"]

    # ── Example prompts ────────────────────────────────────────────────────────
    with st.expander("💡 Example prompts", expanded=False):
        examples = [
            "Had 2 rotis with dal makhani and lassi for dinner",
            "Drank 3 glasses of water",
            "Weighed 73.5 kg this morning",
            "Breakfast: oats with banana and a cup of chai",
            "200g grilled chicken breast and salad for lunch",
            "How many calories have I eaten today?",
            "Am I hitting my protein goal this week?",
            "Set my daily calorie goal to 1800",
            "My target weight is 70 kg",
        ]
        cols = st.columns(3)
        for i, ex in enumerate(examples):
            with cols[i % 3]:
                if st.button(ex, key=f"ex_{i}", use_container_width=True):
                    st.session_state["prefill_message"] = ex
                    st.rerun()

    st.divider()

    # ── Chat history ───────────────────────────────────────────────────────────
    chat_container = st.container(height=420)
    with chat_container:
        if not st.session_state["chat_messages"]:
            st.markdown(
                "👋 **Hi! I'm your AI fitness coach.**\n\n"
                "Tell me what you ate, drank, or your weight. Or ask me anything about your nutrition goals!"
            )
        for msg in st.session_state["chat_messages"]:
            with st.chat_message(msg["role"]):
                st.markdown(msg["content"])

    # ── Input ──────────────────────────────────────────────────────────────────
    prefill = st.session_state.pop("prefill_message", "")
    user_input = st.chat_input(
        "Type a message… e.g. 'had 2 rotis with dal for lunch'",
    ) or prefill

    if user_input:
        # Save user message to DB and display
        save_message(user_id, session_id, "user", user_input)
        st.session_state["chat_messages"].append({"role": "user", "content": user_input})

        with chat_container:
            with st.chat_message("user"):
                st.markdown(user_input)

            with st.chat_message("assistant"):
                with st.spinner("Thinking…"):
                    runner = _get_runner()
                    result = runner.run(
                        user_message=user_input,
                        user_id=user_id,
                        session_id=session_id,
                    )
                response = result.get("response", "Sorry, something went wrong.")
                st.markdown(response)

        st.session_state["chat_messages"].append({"role": "assistant", "content": response})

        # Show confidence warning if LLM estimated nutrition
        nutrition = result.get("nutrition_result")
        if nutrition and isinstance(nutrition, dict):
            items = nutrition.get("items", [])
            low_conf = [i for i in items if i.get("low_confidence") or i.get("nutrition_source") == "LLM_Estimate"]
            if low_conf:
                st.caption(
                    f"⚠️ {len(low_conf)} item(s) used AI estimation — "
                    "values are approximate. Check the Meal History to edit."
                )

        st.rerun()

    # ── Sidebar info ───────────────────────────────────────────────────────────
    with st.sidebar:
        st.markdown("---")
        st.markdown("**📊 Today's Quick Stats**")
        from app.services.summary_service import SummaryService
        summary = SummaryService.get_today_summary(user_id)
        st.metric("Calories", f"{summary.get('calories_eaten', 0):.0f} kcal",
                  f"{summary.get('calories_pct', 0):.0f}% of goal")
        st.metric("Protein", f"{summary.get('protein_eaten', 0):.0f}g")
        st.metric("Water", f"{summary.get('water_ml', 0) / 1000:.1f}L",
                  f"{summary.get('water_pct', 0):.0f}% of goal")

        if st.button("🔄 New Session", use_container_width=True):
            st.session_state["session_id"] = new_session_id()
            st.session_state["chat_messages"] = []
            st.rerun()
