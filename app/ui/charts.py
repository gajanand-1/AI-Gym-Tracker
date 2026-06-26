"""
app/ui/charts.py
─────────────────────────────────────────────
Reusable Plotly chart components for the Streamlit UI.
All functions return Plotly figures — call st.plotly_chart(fig) to render.
"""

from __future__ import annotations

import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots

# ── Colour palette ─────────────────────────────────────────────────────────────
COLORS = {
    "protein":  "#3498db",
    "carbs":    "#f39c12",
    "fat":      "#e74c3c",
    "fiber":    "#2ecc71",
    "water":    "#1abc9c",
    "calories": "#9b59b6",
    "weight":   "#e67e22",
    "bg":       "rgba(0,0,0,0)",
}

_LAYOUT_DEFAULTS = dict(
    paper_bgcolor=COLORS["bg"],
    plot_bgcolor=COLORS["bg"],
    font=dict(family="Inter, sans-serif", size=13),
    margin=dict(l=10, r=10, t=30, b=10),
)


# ── Macro Donut ───────────────────────────────────────────────────────────────

def macro_donut(
    protein_g: float,
    carbs_g: float,
    fat_g: float,
    title: str = "Today's Macros",
) -> go.Figure:
    """Donut chart showing protein / carbs / fat breakdown."""
    total = protein_g + carbs_g + fat_g
    if total == 0:
        labels, values = ["No data"], [1]
        colors = ["#ecf0f1"]
    else:
        labels = [
            f"Protein {protein_g:.0f}g",
            f"Carbs {carbs_g:.0f}g",
            f"Fat {fat_g:.0f}g",
        ]
        values = [protein_g * 4, carbs_g * 4, fat_g * 9]  # convert to kcal
        colors = [COLORS["protein"], COLORS["carbs"], COLORS["fat"]]

    fig = go.Figure(go.Pie(
        labels=labels,
        values=values,
        hole=0.55,
        marker_colors=colors,
        textinfo="percent",
        hovertemplate="%{label}<br>%{value:.0f} kcal<extra></extra>",
    ))
    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=dict(text=title, x=0.5, font=dict(size=14)),
        showlegend=True,
        legend=dict(orientation="h", yanchor="bottom", y=-0.3, xanchor="center", x=0.5),
        height=260,
    )
    return fig


# ── Calorie Gauge ────────────────────────────────────────────────────────────

def calorie_gauge(eaten: float, goal: float, title: str = "Calories") -> go.Figure:
    """Semi-circular gauge showing calories eaten vs goal."""
    pct = min(eaten / goal * 100, 120) if goal > 0 else 0
    color = "#2ecc71" if pct <= 100 else "#e74c3c"

    fig = go.Figure(go.Indicator(
        mode="gauge+number+delta",
        value=eaten,
        delta={"reference": goal, "valueformat": ".0f",
               "increasing": {"color": "#e74c3c"}, "decreasing": {"color": "#2ecc71"}},
        number={"suffix": " kcal", "valueformat": ".0f"},
        gauge={
            "axis": {"range": [0, goal * 1.2], "tickformat": ".0f"},
            "bar": {"color": color, "thickness": 0.25},
            "bgcolor": "white",
            "steps": [
                {"range": [0, goal * 0.5], "color": "#eaf4fb"},
                {"range": [goal * 0.5, goal], "color": "#d6eaf8"},
            ],
            "threshold": {
                "line": {"color": "#2c3e50", "width": 3},
                "thickness": 0.8,
                "value": goal,
            },
        },
        title={"text": title, "font": {"size": 14}},
    ))
    fig.update_layout(**_LAYOUT_DEFAULTS, height=220)
    return fig


# ── Progress Bars (horizontal bar chart) ────────────────────────────────────

def macro_progress_bars(
    eaten: dict,
    goals: dict,
    title: str = "Daily Progress",
) -> go.Figure:
    """Horizontal bar chart showing progress for each macro vs goal."""
    macros = ["Calories", "Protein", "Carbs", "Fat", "Fiber", "Water"]
    keys = ["calories", "protein", "carbs", "fat", "fiber", "water_ml"]
    colors = [COLORS["calories"], COLORS["protein"], COLORS["carbs"],
              COLORS["fat"], COLORS["fiber"], COLORS["water"]]

    eaten_vals, goal_vals, pct_vals, labels = [], [], [], []
    for key, label in zip(keys, macros):
        e = float(eaten.get(key + "_eaten" if key != "water_ml" else "water_ml", 0) or
                  eaten.get(key, 0) or 0)
        g = float(goals.get(key, 1) or 1)
        p = min(e / g * 100, 100)
        eaten_vals.append(e)
        goal_vals.append(g)
        pct_vals.append(p)
        unit = " ml" if key == "water_ml" else (" kcal" if key == "calories" else "g")
        labels.append(f"{e:.0f}/{g:.0f}{unit}")

    fig = go.Figure()
    fig.add_trace(go.Bar(
        y=macros,
        x=pct_vals,
        orientation="h",
        marker_color=colors,
        text=labels,
        textposition="outside",
        hovertemplate="%{y}: %{text}<extra></extra>",
    ))
    fig.add_vline(x=100, line_dash="dash", line_color="#7f8c8d", line_width=1)
    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=dict(text=title, x=0, font=dict(size=14)),
        xaxis=dict(range=[0, 120], showgrid=False, showticklabels=False),
        yaxis=dict(tickfont=dict(size=13)),
        height=260,
        bargap=0.3,
    )
    return fig


# ── Weight History Line Chart ─────────────────────────────────────────────────

def weight_history_chart(
    history: list[dict],
    goal_weight: float | None = None,
    title: str = "Weight History",
) -> go.Figure:
    """Line chart of weight over time with optional goal line."""
    if not history:
        fig = go.Figure()
        fig.update_layout(**_LAYOUT_DEFAULTS, title=title, height=300)
        return fig

    dates = [h["date"] for h in history]
    weights = [float(h["weight_kg"]) for h in history]

    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=dates, y=weights,
        mode="lines+markers",
        name="Weight",
        line=dict(color=COLORS["weight"], width=2.5),
        marker=dict(size=6, color=COLORS["weight"]),
        hovertemplate="%{x}<br>%{y:.1f} kg<extra></extra>",
    ))

    if goal_weight:
        fig.add_hline(
            y=goal_weight,
            line_dash="dash",
            line_color="#2ecc71",
            annotation_text=f"Goal: {goal_weight:.1f} kg",
            annotation_position="top right",
        )

    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=dict(text=title, x=0, font=dict(size=14)),
        xaxis=dict(title="Date", showgrid=False),
        yaxis=dict(title="kg", gridcolor="#ecf0f1"),
        height=320,
    )
    return fig


# ── Weekly Calories Bar Chart ─────────────────────────────────────────────────

def weekly_calories_chart(
    week_data: list[dict],
    goal_calories: float = 2000,
    title: str = "This Week",
) -> go.Figure:
    """Bar chart of daily calorie intake for the current week."""
    if not week_data:
        fig = go.Figure()
        fig.update_layout(**_LAYOUT_DEFAULTS, title=title, height=240)
        return fig

    labels = [d.get("label", d.get("date", "?")) for d in week_data]
    calories = [float(d.get("calories", 0)) for d in week_data]
    bar_colors = [
        "#2ecc71" if c <= goal_calories else "#e74c3c" for c in calories
    ]

    fig = go.Figure(go.Bar(
        x=labels, y=calories,
        marker_color=bar_colors,
        text=[f"{c:.0f}" for c in calories],
        textposition="outside",
        hovertemplate="%{x}: %{y:.0f} kcal<extra></extra>",
    ))
    fig.add_hline(
        y=goal_calories,
        line_dash="dot",
        line_color="#7f8c8d",
        annotation_text=f"Goal: {goal_calories:.0f}",
        annotation_position="top right",
        annotation_font_size=11,
    )
    fig.update_layout(
        **_LAYOUT_DEFAULTS,
        title=dict(text=title, x=0, font=dict(size=14)),
        xaxis=dict(showgrid=False),
        yaxis=dict(showgrid=True, gridcolor="#ecf0f1"),
        height=240,
        bargap=0.25,
    )
    return fig


# ── Water Progress Ring ───────────────────────────────────────────────────────

def water_ring(total_ml: float, goal_ml: float = 3000) -> go.Figure:
    """Donut chart showing water intake progress."""
    pct = min(total_ml / goal_ml * 100, 100) if goal_ml > 0 else 0
    remaining = max(goal_ml - total_ml, 0)
    color = "#1abc9c" if pct < 100 else "#2ecc71"

    fig = go.Figure(go.Pie(
        values=[total_ml, remaining],
        labels=["Drunk", "Remaining"],
        hole=0.65,
        marker_colors=[color, "#ecf0f1"],
        textinfo="none",
        hovertemplate="%{label}: %{value:.0f} ml<extra></extra>",
        showlegend=False,
    ))
    fig.add_annotation(
        text=f"{total_ml / 1000:.1f}L<br><span style='font-size:11px'>{pct:.0f}%</span>",
        x=0.5, y=0.5,
        font=dict(size=18, color=color),
        showarrow=False,
    )
    fig.update_layout(**_LAYOUT_DEFAULTS, height=200, margin=dict(l=0, r=0, t=0, b=0))
    return fig
