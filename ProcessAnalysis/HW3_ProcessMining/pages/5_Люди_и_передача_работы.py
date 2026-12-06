"""5. Люди и передача работы: E1 против наивного счёта, нагрузка, выходные, ночной профиль и автоматизация User_1."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import ui  # noqa: E402


def _dash_fix(fig):
    """Унификация: легенда ниже подписи оси X, безопасные поля, шрифт заголовка."""
    lay = fig.layout
    legend_tr = [
        t for t in fig.data if t.type != "heatmap" and t.showlegend is not False
    ]
    has_legend = len(legend_tr) > 1 or any(bool(t.showlegend) for t in fig.data)
    height = lay.height or 400
    mt = lay.margin.t if lay.margin.t is not None else 80
    mb = lay.margin.b if lay.margin.b is not None else 80
    if has_legend:
        plot_h = max(height - mt - mb, 120)
        fig.update_layout(
            legend=dict(
                orientation="h",
                yanchor="top",
                y=-48.0 / plot_h,
                x=0.5,
                xanchor="center",
                font_size=11,
            )
        )
        mb = max(mb, 100)
    if lay.margin.r and lay.margin.r > 40:
        fig.update_layout(margin=dict(r=40))
    horiz = any(getattr(t, "orientation", None) == "h" for t in fig.data) or any(
        getattr(t, "type", "") == "funnel" for t in fig.data
    )
    if horiz and fig.data and fig.data[0].y is not None:
        labels = [str(v) for v in fig.data[0].y]
        wrapped = []
        for lab in labels:
            words, lines, cur = lab.split(), [], ""
            for w in words:
                if cur and len(cur) + 1 + len(w) > 18:
                    lines.append(cur)
                    cur = w
                else:
                    cur = f"{cur} {w}".strip()
            if cur:
                lines.append(cur)
            wrapped.append("<br>".join(lines[:3]))
        fig.update_yaxes(tickvals=labels, ticktext=wrapped, tickfont=dict(size=10))
    for tr_ in fig.data:
        if (
            getattr(tr_, "type", "") == "bar"
            and getattr(tr_, "textposition", "") == "outside"
        ):
            src = tr_.x if horiz else tr_.y
            vals = []
            if src is not None:
                for v in list(src):
                    try:
                        vals.append(float(v))
                    except (TypeError, ValueError):
                        vals.append(v)
            nums = [v for v in vals if isinstance(v, (int, float))]
            if nums:
                mx = max(nums)
                pos = []
                for v in vals:
                    if isinstance(v, (int, float)) and mx and v >= 0.25 * mx:
                        pos.append("inside")
                    else:
                        pos.append("outside")
                tr_.textposition = pos
                tr_.insidetextanchor = "end"
                tr_.insidetextfont = dict(color="white")
    fig.update_layout(margin=dict(b=mb), title_font_size=13)
    return fig


ui.setup_page(
    "5. Люди, передача работы и доля автоматизации",
    "Метрика передачи E1 по сегментам против наивного счёта, загрузка исполнителей, работа в выходные и конвейер User_1",
)

m = ui.load_json("metrics.json")
ho = ui.load_parquet("handover.parquet")
rp = ui.load_parquet("resources.parquet")

ui.why_and_def(
    "**Что узнаем:** как часто заявку передают между сотрудниками и насколько работа распределена между людьми и системой.",
    "**Как читать:** основной показатель считает смену сотрудника между рабочими отрезками. "
    "Системный ресурс `User_1` — автоматические записи, не сотрудник; он учитывается в доле автоматизации, "
    "но исключён из показателей человеческой работы. Для сравнения показан упрощённый подсчёт по соседним записям журнала.",
)

# ---- Section 1: Handover E1 vs Naive ----
st.subheader("1. Как часто заявку передают от одного сотрудника другому")
h_col1, h_col2 = st.columns([1.6, 0.8], gap="large")

with h_col1:
    fig_ho = go.Figure()
    fig_ho.add_trace(
        go.Bar(
            name="Смена исполнителя (передача), %",
            x=ho["label"],
            y=ho["handover_rate"] * 100.0,
            marker_color=ui.PALETTE["red"],
            text=[f"{v * 100:.2f}%" for v in ho["handover_rate"]],
            textposition="outside",
        )
    )
    fig_ho.add_trace(
        go.Bar(
            name="Тот же исполнитель, %",
            x=ho["label"],
            y=ho["same_resource_rate"] * 100.0,
            marker_color=ui.PALETTE["slate"],
            text=[f"{v * 100:.2f}%" for v in ho["same_resource_rate"]],
            textposition="outside",
        )
    )
    fig_ho = ui.style_fig(fig_ho, height=340)
    fig_ho.update_layout(
        barmode="group",
        title="Сравнение способов подсчёта смены исполнителя",
        yaxis_title="Доля переходов, %",
        yaxis_range=[0, 100],
        height=440,
        margin=dict(l=25, r=25, t=70, b=125),
        title_font_size=15,
        xaxis=dict(
            tickmode="array",
            tickvals=ho["label"].tolist(),
            ticktext=[
                "По рабочим<br>отрезкам",
                "По соседним<br>событиям (упрощённо)",
            ],
            tickfont=dict(size=12),
        ),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.28,
            x=0.5,
            xanchor="center",
            font_size=12,
        ),
    )
    st.plotly_chart(fig_ho, width="stretch")

st.caption(
    f"**Вывод:** по рабочим отрезкам смена сотрудника происходит в {m['e1_segments'] * 100:.1f}% переходов. "
    f"Упрощённый подсчёт по соседним событиям показывает {m['e1_naive'] * 100:.1f}%: он считает несколько записей одного рабочего подхода отдельно "
    "и поэтому занижает число передач. В таблице справа приведено число сравнённых пар."
)

with h_col2:
    st.markdown("**Сводка сравнения**")
    ho_disp = ho[["label", "n_pairs", "handover_rate", "same_resource_rate"]].copy()
    ho_disp["handover_rate"] = (ho_disp["handover_rate"] * 100.0).map(
        lambda x: f"{x:.2f}%"
    )
    ho_disp["same_resource_rate"] = (ho_disp["same_resource_rate"] * 100.0).map(
        lambda x: f"{x:.2f}%"
    )
    st.dataframe(
        ho_disp.rename(
            columns={
                "label": "Способ подсчёта",
                "n_pairs": "Сравнено пар",
                "handover_rate": "Смена сотрудника",
                "same_resource_rate": "Тот же сотрудник",
            }
        ),
        width="stretch",
        hide_index=True,
    )
    st.markdown(
        f"- **Уникальных сотрудников на заявку:** медиана **{m['human_resources_per_case_p50']:.0f} чел.** "
        f"(p90 = **{m['human_resources_per_case_p90']:.0f} чел.**); более одного сотрудника участвует в "
        f"**{m['cases_gt1_human_share'] * 100:.2f}%** заявок.\n"
        "- **Причина расхождения 18.2% vs 72.6%:** внутри одного подхода сотрудника (`schedule → start → suspend`) "
        "несколько событий подряд принадлежат одному человеку, искусственно завышая «сохранение исполнителя» при счёте по сырым строкам."
    )

st.divider()

# ---- Section 2: Automation User_1 & Night / Weekend Regime ----
st.subheader("2. Автоматические записи, ночная работа и выходные")
st.caption(
    "Время переведено в часовой пояс Амстердама. Ночью считаются часы с 22:00 до 06:00; выходные — суббота и воскресенье. "
    "User_1 — системный ресурс, а не сотрудник."
)
a1, a2, a3, a4 = st.columns(4)
a1.metric(
    "Доля автоматизации (User_1)",
    f"{m['automation_event_share'] * 100:.2f}% событий",
    f"{ui.fmt_int(m['user_1_events'])} строк · 0 сегментов start/resume",
    delta_color="off",
)
a2.metric(
    "Ночные события (22:00–06:00)",
    f"{m['night_system_share'] * 100:.2f}% — User_1",
    f"у людей ночь: {m['night_human_event_rate'] * 100:.3f}% их событий",
    delta_color="off",
)
a3.metric(
    "Выходные у людей (Сб–Вс)",
    f"{m['weekend_human_event_rate'] * 100:.2f}% событий",
    f"средняя доля по сотрудникам: {m['weekend_resource_mean_rate'] * 100:.2f}%",
    delta_color="off",
)
a4.metric(
    "Максимум выходных (≥5000 соб.)",
    f"{m['weekend_max_resource']} ({m['weekend_max_resource_rate'] * 100:.1f}%)",
    f"всего сотрудников-людей: {m['human_resources_n']}",
    delta_color="off",
)

st.divider()

# ---- Section 3: Workload & Weekend Specialists ----
st.subheader("3. Распределение нагрузки и профиль работы в выходные")
hum_rp = rp[~rp["is_system"]].copy()
w_col1, w_col2 = st.columns(2, gap="large")

with w_col1:
    top_active = hum_rp.sort_values("active_h", ascending=False).head(15)
    fig_load = go.Figure(
        go.Bar(
            y=top_active["resource"],
            x=top_active["active_h"],
            orientation="h",
            marker_color=ui.PALETTE["blue"],
            text=[
                f"{v:.0f} ч ({int(e):,} соб.)"
                for v, e in zip(top_active["active_h"], top_active["n_events"])
            ],
            textposition="outside",
        )
    )
    fig_load = ui.style_fig(
        fig_load,
        height=400,
        margin={"l": 10, "r": 120, "t": 50, "b": 28},
        legend_top=False,
    )
    fig_load.update_layout(
        title=(
            f"Топ-15 сотрудников по активным часам<br>(медиана по штату: "
            f"{m['human_events_per_resource_p50']:.0f} соб., p95: {m['human_events_per_resource_p95']:.0f})"
        ),
        xaxis_title="Суммарное активное время за год, часов",
        xaxis_range=[0, top_active["active_h"].max() * 1.32],
    )
    fig_load.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_load), width="stretch")

with w_col2:
    top_we = (
        hum_rp[hum_rp["n_events"] >= 5000]
        .sort_values("weekend_share", ascending=False)
        .head(15)
    )
    fig_we = go.Figure(
        go.Bar(
            y=top_we["resource"],
            x=top_we["weekend_share"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["teal"],
            text=[
                f"{v * 100:.1f}% ({int(n):,})"
                for v, n in zip(top_we["weekend_share"], top_we["weekend_events"])
            ],
            textposition="outside",
        )
    )
    fig_we = ui.style_fig(
        fig_we,
        height=400,
        margin={"l": 10, "r": 110, "t": 50, "b": 28},
        legend_top=False,
    )
    fig_we.update_layout(
        title="Топ-15 сотрудников (≥5 000 событий)<br>по доле работы в Сб–Вс",
        xaxis_title="Доля событий сотрудника в выходные, %",
        xaxis_range=[0, top_we["weekend_share"].max() * 130.0],
    )
    fig_we.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_we), width="stretch")

rp_disp = rp.head(20).copy()
rp_disp["Тип"] = rp_disp["is_system"].map(
    {True: "Система (is_system)", False: "Сотрудник"}
)
rp_disp["active_h"] = rp_disp["active_h"].round(1)
rp_disp["weekend_share"] = (rp_disp["weekend_share"] * 100.0).map(lambda x: f"{x:.2f}%")
rp_disp["night_share"] = (rp_disp["night_share"] * 100.0).map(lambda x: f"{x:.2f}%")
st.dataframe(
    rp_disp[
        [
            "resource",
            "Тип",
            "n_events",
            "n_segments",
            "active_h",
            "n_cases",
            "weekend_share",
            "night_share",
        ]
    ].rename(
        columns={
            "resource": "Ресурс",
            "n_events": "Событий",
            "n_segments": "Сегментов работы",
            "active_h": "Активных часов",
            "n_cases": "Кейсов",
            "weekend_share": "Доля Сб–Вс",
            "night_share": "Доля ночи (22–06)",
        }
    ),
    width="stretch",
    hide_index=True,
)
