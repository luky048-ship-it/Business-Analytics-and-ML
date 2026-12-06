"""7. Карта потерь TIMWOOD (Muda / Mura / Muri): матрица покрытия без смешения несопоставимых шкал."""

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
    "7. Карта операционных потерь TIMWOOD (Muda / Mura / Muri)",
    "TIMWOOD используется как проверочная карта покрытия диагностики, а не как искусственная структура дашборда",
)

m = ui.load_json("metrics.json")
wm = ui.load_parquet("waste_map.parquet")

ui.why_and_def(
    "Карта потерь отвечает руководителю на вопрос полноты аудита: какие категории потерь измерены "
    "из журнала событий напрямую, где найдена главная точка рычага, а какие потери по цифровому следу измерить нельзя.",
    "Напротив каждого из 8 видов потерь Muda (TIMWOODS) зафиксирована конкретная метрика из gold с единицей измерения "
    "и ограничением интерпретации — либо честный статус «Нет данных в журнале» с объяснением причины.",
)

# ---- Section 1: Comparable Share Metrics (0-100%) + Physical Scale Cards ----
st.subheader(
    "1. Относительные индикаторы потерь (в единой шкале долей 0–100%) и физические меры масштаба"
)
share_wm = wm[wm["is_share"]].sort_values("value", ascending=False).copy()

w_col1, w_col2 = st.columns([1.25, 1.0], gap="large")
with w_col1:
    fig_wm = go.Figure(
        go.Bar(
            y=share_wm["waste_ru"],
            x=share_wm["value"] * 100.0,
            orientation="h",
            marker_color=[
                ui.PALETTE["red"],
                ui.PALETTE["blue"],
                ui.PALETTE["amber"],
                ui.PALETTE["teal"],
                ui.PALETTE["sky"],
            ],
            text=[f"{r.value * 100:.2f}% ({r.unit})" for r in share_wm.itertuples()],
            textposition="outside",
        )
    )
    fig_wm = ui.style_fig(
        fig_wm,
        height=340,
        margin={"l": 10, "r": 155, "t": 48, "b": 28},
        legend_top=False,
    )
    fig_wm.update_layout(
        title="Пять долевых метрик потерь (приведены к сопоставимой шкале %)",
        xaxis_title="Значение метрики, %",
        xaxis_range=[0, 102],
    )
    fig_wm.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_wm, width="stretch")

with w_col2:
    st.markdown("#### Меры в натуральных единицах и границы данных")
    st.metric(
        "Inventory (Незавершённый пул WIP)",
        f"{ui.fmt_int(m['early_close_total_saving_d'])} кейсо-суток",
        f"{ui.fmt_int(m['early_close_total_saving_h'])} кейсо-часов простоя >21 сут перед отменой",
        delta_color="off",
    )
    st.metric(
        "Motion (Число пар рук на заявку)",
        f"{m['human_resources_per_case_p50']:.0f} сотрудников (p50)",
        f"p90 = {m['human_resources_per_case_p90']:.0f} чел. на один кейс",
        delta_color="off",
    )
    st.metric(
        "Transport (Физическая пересылка)",
        "Нет данных в логе",
        "Журнал содержит только цифровые статусы O_Sent* / O_Returned",
        delta_color="off",
    )

st.divider()

# ---- Section 2: Complete TIMWOOD Coverage Matrix ----
st.subheader("2. Полная матрица покрытия Muda (TIMWOOD)")
wm_disp = wm[
    ["waste_ru", "formatted_value", "definition_ru", "source", "page_ref", "limitation"]
].rename(
    columns={
        "waste_ru": "Вид потерь (TIMWOOD)",
        "formatted_value": "Фактическое значение",
        "definition_ru": "Определение метрики",
        "source": "Таблица silver/gold",
        "page_ref": "Раздел",
        "limitation": "Ограничение интерпретации",
    }
)
st.dataframe(wm_disp, width="stretch", hide_index=True)

st.divider()

# ---- Section 3: Mura & Muri ----
st.subheader("3. Неравномерность (Mura) и перегрузка переключениями (Muri)")
mm_df = pd.DataFrame(
    [
        {
            "Контур": "Mura (неравномерность потока)",
            "Наблюдение в журнале": (
                f"Календарная пачечность таймера follow-up (+4 дня с переносом воскресенья на понедельник: "
                f"{m['followup_on_rule_share'] * 100:.2f}% в правиле) создаёт искусственный понедельничный пик и сдвиг на вторник; "
                f"{m['nonwork_share'] * 100:.2f}% межсобытийного времени проходит вне окна Пн–Пт 08:00–18:00."
            ),
            "Управленческий вывод": "Выравнивать расписание авто-напоминаний и таймеров по дням недели (Стр. 2–3).",
        },
        {
            "Контур": "Muri (нагрузка и фрагментация труда)",
            "Наблюдение в журнале": (
                f"Высокая доля межресурсных передач E1 = {m['e1_segments'] * 100:.2f}% при медиане {m['human_resources_per_case_p50']:.0f} сотрудников на заявку; "
                f"выраженная специализация части операторов на выходных сменах (до {m['weekend_max_resource_rate'] * 100:.1f}% у {m['weekend_max_resource']})."
            ),
            "Управленческий вывод": "Сокращать лишние касания за счёт цифровых напоминаний вместо повторных ручных дозвонов (Стр. 5).",
        },
    ]
)
st.dataframe(mm_df, width="stretch", hide_index=True)

ui.caveat(
    "Карта TIMWOOD фиксирует наблюдаемые симптомы, а не причинность и не финансовые убытки: в журнале BPI Challenge 2017 "
    "нет ставок оплаты труда, стоимости капитала и причин отказа клиента вне банка. Денежные суммы экономии намеренно не рассчитываются."
)
