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

ui.setup_page(
    "5. Люди, передача работы и доля автоматизации",
    "Метрика передачи E1 по сегментам против наивного счёта, загрузка исполнителей, работа в выходные и конвейер User_1",
)

m = ui.load_json("metrics.json")
ho = ui.load_parquet("handover.parquet")
rp = ui.load_parquet("resources.parquet")

ui.why_and_def(
    "Вопрос заказчика — теряется ли время на переключениях между сотрудниками, перегружены ли отдельные люди "
    "и кто работает вне стандартной смены. Клетки карты потерь TIMWOOD: Overprocessing, Motion (плюс Muri).",
    "E1 — доля смен исполнителя между соседними человеческими сегментами активной работы (start/resume, без системного ресурса User_1) "
    "внутри заявки. Системный ресурс User_1 остаётся в графе процесса и метрике автоматизации, но исключён из человеческих метрик.",
)

# ---- Section 1: Handover E1 vs Naive ----
st.subheader("1. Передача работы E1 по сегментам против наивного счёта по событиям")
h_col1, h_col2 = st.columns([1.15, 1.0], gap="large")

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
        title="Наивный счёт по соседним событиям занижает передачу работы в 4 раза",
        yaxis_title="Доля пар, %",
        yaxis_range=[0, 96],
    )
    st.plotly_chart(fig_ho, width="stretch")

with h_col2:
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
                "label": "Метод расчёта",
                "n_pairs": "Пар переходов",
                "handover_rate": "Доля смен ресурса",
                "same_resource_rate": "Сохранение ресурса",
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
st.subheader(
    "2. Автоматизация (`is_system`), ночной режим и работа в выходные (Europe/Amsterdam)"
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
            f"Топ-15 сотрудников по активным часам (медиана по штату: "
            f"{m['human_events_per_resource_p50']:.0f} соб., p95: {m['human_events_per_resource_p95']:.0f})"
        ),
        xaxis_title="Суммарное активное время за год, часов",
        xaxis_range=[0, top_active["active_h"].max() * 1.32],
    )
    fig_load.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_load, width="stretch")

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
        title="Топ-15 сотрудников (≥5 000 событий) по доле работы в Сб–Вс",
        xaxis_title="Доля событий сотрудника в выходные, %",
        xaxis_range=[0, top_we["weekend_share"].max() * 130.0],
    )
    fig_we.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_we, width="stretch")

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

ui.caveat(
    f"1) Высокий E1 (**{m['e1_segments'] * 100:.2f}%**) отражает работу общей командной очереди (пула операторов и андеррайтеров), "
    "а не обязательно «хаотичную переброску»: без эксперимента нельзя утверждать, что закрепление заявки за одним человеком ускорит клиентский ответ. "
    f"2) Разделяйте вечернюю смену колл-центра (после 18:00 работают люди) и глубокую ночь (22:00–06:00 по Амстердаму, где "
    f"**{m['night_system_share'] * 100:.2f}%** всех событий создаёт пакетный конвейер `User_1`, а доля ночных событий у людей равна лишь **{m['night_human_event_rate'] * 100:.3f}%**)."
)
