"""Shared presentation helpers and Plotly builders for Streamlit & HTML export.

Runtime imports strictly restricted to: json, math, pathlib, numpy, pandas,
plotly, streamlit (optional when imported from offline HTML exporter).
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import plotly.graph_objects as go

BASE = Path(__file__).resolve().parent
GOLD = BASE / "artifacts" / "gold"
REPORT = BASE / "report"
CONFIG_PATH = BASE / "config.json"

PALETTE = {
    "navy": "#0f2942",
    "blue": "#1d4ed8",
    "sky": "#0284c7",
    "teal": "#0d9488",
    "green": "#15803d",
    "amber": "#d97706",
    "red": "#dc2626",
    "slate": "#64748b",
    "light": "#e2e8f0",
    "bg": "#ffffff",
}


def fmt_int(v: float | int) -> str:
    return f"{int(round(v)):,}".replace(",", " ")


def fmt_num(v: float, digits: int = 1) -> str:
    return f"{float(v):,.{digits}f}".replace(",", " ")


def fmt_pct(v: float, digits: int = 1) -> str:
    return f"{float(v) * 100:.{digits}f}%"


def evaluate_status(
    value: float, target: float, warning: float, direction: str
) -> tuple[str, str, str]:
    """Return (label, badge_bg, badge_fg) for an assumed KPI threshold."""
    if direction == "lower_is_better":
        if value <= target:
            return "В ориентире", "#dcfce7", "#166534"
        if value <= warning:
            return "Зона внимания", "#fef3c7", "#92400e"
        return "Требует действия", "#fee2e2", "#991b1b"
    if value >= target:
        return "В ориентире", "#dcfce7", "#166534"
    if value >= warning:
        return "Зона внимания", "#fef3c7", "#92400e"
    return "Требует действия", "#fee2e2", "#991b1b"


def style_fig(
    fig: go.Figure,
    height: int = 390,
    margin: dict[str, int] | None = None,
    legend_top: bool = True,
) -> go.Figure:
    # Top margin must fit both the (possibly wrapped) title and the horizontal
    # legend above the plot area; otherwise the title overlaps the legend.
    m = margin or {"l": 20, "r": 24, "t": 96 if legend_top else 48, "b": 36}
    fig.update_layout(
        template="plotly_white",
        height=height,
        autosize=True,
        margin=m,
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        font={
            "family": "Inter, system-ui, -apple-system, sans-serif",
            "color": "#0f172a",
            "size": 13,
        },
        title_font={"size": 16, "color": "#0f172a"},
        hoverlabel={"bgcolor": "#0f172a", "font_color": "#f8fafc", "font_size": 12},
    )
    if legend_top:
        fig.update_layout(
            legend={
                "orientation": "h",
                "yanchor": "bottom",
                "y": 1.02,
                "xanchor": "left",
                "x": 0.0,
            }
        )
    fig.update_xaxes(showgrid=True, gridcolor="#f1f5f9", zeroline=False)
    fig.update_yaxes(showgrid=True, gridcolor="#f1f5f9", zeroline=False)
    return fig


# ---------------------------------------------------------------------------
# Layered DFG network figure (reused in Page 4 and static HTML export)
# ---------------------------------------------------------------------------
STAGE_ORDER = [
    # Application lane (y = 2)
    "A_Create Application",
    "A_Submitted",
    "A_Concept",
    "A_Accepted",
    "A_Complete",
    "A_Validating",
    "A_Incomplete",
    "A_Pending",
    "A_Denied",
    "A_Cancelled",
    # Workflow lane (y = 1)
    "W_Handle leads",
    "W_Complete application",
    "W_Call after offers",
    "W_Validate application",
    "W_Call incomplete files",
    "W_Assess potential fraud",
    "W_Shortened completion ",
    "W_Personal Loan collection",
    # Offer lane (y = 0)
    "O_Create Offer",
    "O_Created",
    "O_Sent (mail and online)",
    "O_Sent (online only)",
    "O_Returned",
    "O_Accepted",
    "O_Refused",
    "O_Cancelled",
]


def _lane_of(act: str) -> tuple[float, str, str]:
    if act.startswith("A_"):
        return 2.0, "Application (статусы заявки)", PALETTE["blue"]
    if act.startswith("O_"):
        return 0.0, "Offer (статусы оффера)", PALETTE["teal"]
    return 1.0, "Workflow (рабочие задачи)", PALETTE["amber"]


def build_dfg_figure(
    edges: pd.DataFrame, title: str = "Карта переходов процесса (DFG без самопереходов)"
) -> go.Figure:
    """Render a clean 3-lane directed graph in Plotly without Graphviz."""
    fig = go.Figure()
    if edges.empty:
        fig.add_annotation(
            text="Нет рёбер, удовлетворяющих выбранным порогам фильтрации",
            showarrow=False,
            font={"size": 15, "color": PALETTE["slate"]},
        )
        return style_fig(fig, height=440)

    nodes = sorted(
        set(edges["activity_from"]).union(set(edges["activity_to"])),
        key=lambda a: STAGE_ORDER.index(a) if a in STAGE_ORDER else 999,
    )
    by_lane: dict[float, list[str]] = {2.0: [], 1.0: [], 0.0: []}
    for n in nodes:
        y_lane, _, _ = _lane_of(n)
        by_lane[y_lane].append(n)

    pos: dict[str, tuple[float, float]] = {}
    for y_lane, lane_nodes in by_lane.items():
        k = len(lane_nodes)
        for i, n in enumerate(lane_nodes):
            x = (i + 0.5) / max(k, 1) * 10.0
            # slight vertical stagger inside lane to avoid colinear edge overlap
            y_jitter = (0.14 if i % 2 == 0 else -0.14) if k > 3 else 0.0
            pos[n] = (x, y_lane + y_jitter)

    # Edge traces + hover midpoints
    mid_x, mid_y, mid_hover, mid_color = [], [], [], []
    annotations = []
    max_share = max(float(edges["case_share"].max()), 0.01)

    for row in edges.itertuples(index=False):
        x0, y0 = pos[row.activity_from]
        x1, y1 = pos[row.activity_to]
        med_h = float(row.median_h)
        c_share = float(row.case_share)
        width = 1.2 + 4.8 * (c_share / max_share)
        edge_col = (
            PALETTE["red"]
            if med_h >= 48.0
            else (PALETTE["amber"] if med_h >= 4.0 else "#94a3b8")
        )
        fig.add_trace(
            go.Scatter(
                x=[x0, x1],
                y=[y0, y1],
                mode="lines",
                line={"width": width, "color": edge_col},
                hoverinfo="skip",
                showlegend=False,
                opacity=0.68,
            )
        )
        # Arrow annotation near target node
        dx, dy = x1 - x0, y1 - y0
        norm = math.hypot(dx, dy) or 1.0
        ax_pt = x1 - 0.22 * (dx / norm)
        ay_pt = y1 - 0.10 * (dy / norm)
        annotations.append(
            {
                "x": ax_pt,
                "y": ay_pt,
                "ax": x0 + 0.65 * dx,
                "ay": y0 + 0.65 * dy,
                "xref": "x",
                "yref": "y",
                "axref": "x",
                "ayref": "y",
                "showarrow": True,
                "arrowhead": 2,
                "arrowsize": 1.0,
                "arrowwidth": max(1.1, width * 0.45),
                "arrowcolor": edge_col,
                "opacity": 0.85,
            }
        )
        mx = 0.52 * x1 + 0.48 * x0
        my = 0.52 * y1 + 0.48 * y0
        mid_x.append(mx)
        mid_y.append(my)
        mid_color.append(med_h)
        mid_hover.append(
            f"<b>{row.activity_from} → {row.activity_to}</b><br>"
            f"Доля кейсов: {c_share * 100:.1f}% ({int(row.n_cases):,} кейсов)<br>"
            f"Переходов: {int(row.n):,}<br>"
            f"Медиана времени: {med_h:.2f} ч ({med_h / 24:.2f} сут)"
        )

    fig.add_trace(
        go.Scatter(
            x=mid_x,
            y=mid_y,
            mode="markers",
            marker={
                "size": 7,
                "color": mid_color,
                "colorscale": "YlOrRd",
                "opacity": 0.85,
            },
            hovertemplate="%{customdata}<extra></extra>",
            customdata=mid_hover,
            name="Переходы (наведите для деталей)",
            showlegend=False,
        )
    )

    # Nodes by lane
    node_vol = (
        pd.concat(
            [
                edges.groupby("activity_from")["n_cases"].max(),
                edges.groupby("activity_to")["n_cases"].max(),
            ],
            axis=1,
        )
        .max(axis=1)
        .to_dict()
    )

    for y_lane, lane_label, lane_color in [
        (2.0, "Application (маркеры заявки)", PALETTE["blue"]),
        (1.0, "Workflow (очереди и работа)", PALETTE["amber"]),
        (0.0, "Offer (жизненный цикл оффера)", PALETTE["teal"]),
    ]:
        lnodes = by_lane[y_lane]
        if not lnodes:
            continue
        xs = [pos[n][0] for n in lnodes]
        ys = [pos[n][1] for n in lnodes]
        labels = [
            n.replace(" (mail and online)", " (m+o)").replace(" application", "")
            for n in lnodes
        ]
        hovers = [
            f"<b>{n}</b><br>Слой: {lane_label}<br>Макс. охват ребра: {int(node_vol.get(n, 0)):,} кейсов"
            for n in lnodes
        ]
        fig.add_trace(
            go.Scatter(
                x=xs,
                y=ys,
                mode="markers",
                marker={
                    "size": 20,
                    "color": lane_color,
                    "line": {"width": 2, "color": "#ffffff"},
                },
                customdata=hovers,
                hovertemplate="%{customdata}<extra></extra>",
                name=lane_label,
            )
        )
        # Opaque label plates keep node names readable over crossing edges.
        for x, y, label in zip(xs, ys, labels):
            annotations.append(
                {
                    "x": x,
                    "y": y + 0.12,
                    "text": label,
                    "showarrow": False,
                    "xanchor": "center",
                    "yanchor": "bottom",
                    "font": {"size": 11, "color": "#0f172a"},
                    "bgcolor": "rgba(255, 255, 255, 0.92)",
                    "borderpad": 2,
                }
            )

    fig = style_fig(fig, height=500, margin={"l": 20, "r": 20, "t": 92, "b": 24})
    fig.update_layout(
        title=title,
        annotations=annotations,
        xaxis={"visible": False, "range": [-0.6, 10.6]},
        yaxis={
            "tickvals": [0.0, 1.0, 2.0],
            "ticktext": ["Offer", "Workflow", "Application"],
            "range": [-0.55, 2.65],
            "showgrid": True,
            "gridcolor": "#e2e8f0",
        },
    )
    return fig


# ---------------------------------------------------------------------------
# Streamlit-only UI wrappers
# ---------------------------------------------------------------------------
def _st():
    import streamlit as st

    return st


def load_json(name: str) -> dict[str, Any]:
    st = _st()

    @st.cache_data
    def _read(filename: str) -> dict[str, Any]:
        with open(GOLD / filename, encoding="utf-8") as fh:
            return json.load(fh)

    return _read(name)


def load_config() -> dict[str, Any]:
    st = _st()

    @st.cache_data
    def _read() -> dict[str, Any]:
        with open(CONFIG_PATH, encoding="utf-8") as fh:
            return json.load(fh)

    return _read()


def load_parquet(name: str) -> pd.DataFrame:
    st = _st()

    @st.cache_data
    def _read(filename: str) -> pd.DataFrame:
        return pd.read_parquet(GOLD / filename)

    return _read(name)


def load_protocol_md() -> str:
    st = _st()

    @st.cache_data
    def _read() -> str:
        p = REPORT / "decision_protocol.md"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    return _read()


def setup_page(title: str, subtitle: str | None = None) -> None:
    st = _st()
    st.set_page_config(
        page_title=f"{title} · Диагностика кредитной заявки",
        page_icon="📊",
        layout="wide",
    )
    st.markdown(
        """
        <style>
        .block-container { padding-top: 1.6rem; padding-bottom: 2.5rem; max-width: 1440px; }
        .why-box {
            background: #eff6ff; border-left: 4px solid #1d4ed8;
            padding: 0.75rem 1rem; border-radius: 0 8px 8px 0;
            margin-bottom: 0.75rem; font-size: 0.94rem; color: #1e3a8a;
        }
        .def-box {
            background: #ffffff; border: 1px solid #e2e8f0;
            padding: 0.7rem 1rem; border-radius: 8px;
            margin-bottom: 1rem; font-size: 0.9rem; color: #334155;
        }
        .caveat-box {
            background: #fffbeb; border-left: 4px solid #d97706;
            padding: 0.75rem 1rem; border-radius: 0 8px 8px 0;
            margin-top: 0.75rem; margin-bottom: 1.1rem; font-size: 0.89rem; color: #78350f;
        }
        .kpi-card {
            background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px;
            padding: 1rem 1.05rem; height: 100%;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }
        .kpi-title { font-size: 0.84rem; font-weight: 600; color: #475569; margin-bottom: 0.35rem; }
        .kpi-val { font-size: 1.55rem; font-weight: 700; color: #0f172a; line-height: 1.2; }
        .kpi-sub { font-size: 0.82rem; color: #64748b; margin-top: 0.2rem; margin-bottom: 0.55rem; }
        .kpi-badge {
            display: inline-block; padding: 0.16rem 0.55rem; border-radius: 999px;
            font-size: 0.76rem; font-weight: 600; margin-bottom: 0.45rem;
        }
        .kpi-meta { font-size: 0.79rem; color: #334155; line-height: 1.38; margin-top: 0.35rem; }
        .assumed-pill {
            display: inline-block; background: #f1f5f9; color: #475569;
            border: 1px solid #cbd5e1; border-radius: 6px;
            padding: 0.15rem 0.5rem; font-size: 0.75rem; font-weight: 500;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    render_sidebar()
    st.title(title)
    if subtitle:
        st.caption(subtitle)


def render_sidebar() -> None:
    st = _st()
    m = load_json("metrics.json")
    proto_md = load_protocol_md()
    with st.sidebar:
        st.markdown("### Диагностика процесса")
        st.caption(
            f"**BPI Challenge 2017** (закрытый исторический лог заявок 2016 г.)  \n"
            f"Кейсов: **{fmt_int(m['n_cases'])}** · Событий: **{fmt_int(m['n_events'])}**  \n"
            f"Офферов: **{fmt_int(m['n_offers'])}** · Ресурсов: **{fmt_int(m['n_resources'])}**"
        )
        st.divider()
        st.markdown(
            "**Адресат:** владелец процесса кредитной заявки / операционный директор.  \n"
            "**Решение:** политика контакта после оффера и правило закрытия неактивных заявок."
        )
        if proto_md:
            st.download_button(
                label="Скачать протокол решения (.md)",
                data=proto_md.encode("utf-8"),
                file_name="decision_protocol.md",
                mime="text/markdown",
                width="stretch",
            )
        st.caption(
            "Режим: только слой `gold` (статический срез без имитации live-потока)."
        )


def why_and_def(why_text: str, def_text: str) -> None:
    st = _st()
    st.markdown(
        f"<div class='why-box'><b>Почему эта метрика:</b> {why_text}</div>"
        f"<div class='def-box'><b>Определение:</b> {def_text}</div>",
        unsafe_allow_html=True,
    )


def caveat(text: str) -> None:
    st = _st()
    st.markdown(
        f"<div class='caveat-box'><b>Оговорка и ограничения:</b> {text}</div>",
        unsafe_allow_html=True,
    )


def render_kpi_card(
    title: str,
    main_value: str,
    sub_value: str,
    status_tuple: tuple[str, str, str],
    threshold_text: str,
    definition: str,
    action: str,
) -> None:
    st = _st()
    st_label, bg, fg = status_tuple
    st.markdown(
        f"""
        <div class="kpi-card">
            <div class="kpi-title">{title}</div>
            <div class="kpi-val">{main_value}</div>
            <div class="kpi-sub">{sub_value}</div>
            <span class="kpi-badge" style="background:{bg};color:{fg};">{st_label}</span>
            <span class="assumed-pill">порог оценочный</span>
            <div class="kpi-meta"><b>Порог:</b> {threshold_text}</div>
            <div class="kpi-meta"><b>Определение:</b> {definition}</div>
            <div class="kpi-meta"><b>Действие при отклонении:</b> {action}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )
