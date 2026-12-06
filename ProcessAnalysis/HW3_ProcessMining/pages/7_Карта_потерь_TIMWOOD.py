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

def _dash_fix(fig):
    """Унификация: легенда ниже оси, безопасные поля, читаемые подписи."""
    lay = fig.layout
    legend_tr = [t for t in fig.data if t.type != "heatmap" and t.showlegend is not False]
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
        fig.update_yaxes(
            tickvals=labels, ticktext=wrapped, tickfont=dict(size=10)
        )
    for tr_ in fig.data:
        if getattr(tr_, "type", "") == "bar" and getattr(tr_, "textposition", "") == "outside":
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
    st.plotly_chart(_dash_fix(fig_wm), width="stretch")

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
    st.caption(
    "Transport и прочие виды потерь, не измеримые по цифровому следу, зафиксированы "
    "в матрице покрытия ниже со статусом «Нет данных в логе» и объяснением причины."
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
