"""
app/main.py
─────────────────────────────────────────────
Streamlit entry point.
Run: streamlit run app/main.py

Navigation, DB initialisation, session state setup.
"""

from __future__ import annotations

import streamlit as st

# ── Page configuration (must be first Streamlit call) ─────────────────────────
st.set_page_config(
    page_title="AI Gym Tracker",
    page_icon="💪",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app import config
from app.database.connection import init_db
from app.utils.helpers import setup_logging, new_session_id

# ── Initialise once ────────────────────────────────────────────────────────────
setup_logging(config.LOG_LEVEL)

@st.cache_resource
def _init_database():
    """Initialise DB once per Streamlit server restart."""
    init_db()
    return True

_init_database()

# ── Session state defaults ────────────────────────────────────────────────────
if "user_id" not in st.session_state:
    st.session_state["user_id"] = config.DEFAULT_USER_ID
if "session_id" not in st.session_state:
    st.session_state["session_id"] = new_session_id()
if "page" not in st.session_state:
    st.session_state["page"] = "🏠 Dashboard"

# ── Sidebar navigation ─────────────────────────────────────────────────────────
PAGES = {
    "🏠 Dashboard":     "dashboard",
    "💬 Chat":          "chat",
    "📷 Image Logger":  "image_logger",
    "💧 Water":         "water_tracker",
    "⚖️ Weight":        "weight_tracker",
    "🍽️ Meal History":  "meal_history",
    "🎯 Goals & Settings": "goals_settings",
}

with st.sidebar:
    st.markdown(
        "<h1 style='text-align:center;font-size:22px;margin-bottom:4px'>💪 AI Gym Tracker</h1>"
        "<p style='text-align:center;color:#7f8c8d;font-size:12px;margin-top:0'>Powered by Groq LPU</p>",
        unsafe_allow_html=True,
    )
    st.divider()

    # Navigation
    selected_page = st.radio(
        "Navigate",
        list(PAGES.keys()),
        index=list(PAGES.keys()).index(
            st.session_state.get("page", "🏠 Dashboard")
        ),
        label_visibility="collapsed",
        key="nav_radio",
    )
    if selected_page != st.session_state.get("page"):
        st.session_state["page"] = selected_page
        st.rerun()

    st.divider()

    # Config warnings
    issues = config.validate_config()
    if issues:
        for issue in issues:
            st.warning(issue, icon="⚠️")
    else:
        st.success("✅ All keys configured", icon="🔑")

# ── Page routing ───────────────────────────────────────────────────────────────
page_key = PAGES.get(selected_page, "dashboard")

if page_key == "dashboard":
    from app.ui.dashboard import render
elif page_key == "chat":
    from app.ui.chat import render
elif page_key == "image_logger":
    from app.ui.image_logger import render
elif page_key == "water_tracker":
    from app.ui.water_tracker import render
elif page_key == "weight_tracker":
    from app.ui.weight_tracker import render
elif page_key == "meal_history":
    from app.ui.meal_history import render
elif page_key == "goals_settings":
    from app.ui.goals_settings import render
else:
    from app.ui.dashboard import render

render()
