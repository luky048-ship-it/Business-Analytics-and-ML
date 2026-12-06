"""2. Куда уходит время: три часов, декомпозиция lead_decision, очередь по экземплярам и календарное окно."""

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
        mb = max(mb, 110)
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
    "2. Куда уходит время",
    "Три варианта часов заявки, точная интервальная декомпозиция времени до решения, внутренняя очередь и нерабочее окно Амстердама",
)

m = ui.load_json("metrics.json")
ts = ui.load_parquet("time_split.parquet")
nw = ui.load_parquet("nonwork.parquet")
rw = ui.load_parquet("rework.parquet")

ui.why_and_def(
    "Сколько проходит от начала заявки до первого предложения и до решения, и на каком этапе заявка в основном ждёт.",
    "В таблице сопоставлены обычные сроки и длительные случаи. Ожидание разбито на категории, в сумме покрывающие всё время до решения. "
    "Очередь сотрудников показана отдельно: разные задачи могут идти одновременно.",
)

# ---- Section 1: Three Clocks ----
st.subheader(
    "1. Сколько проходит времени: от заявки до решения и до первого предложения"
)
clocks_df = pd.DataFrame(
    [
        {
            "Показатель": "Полная длительность заявки (lead_total)",
            "От начала до": "Последнего события в журнале",
            "Кого считаем": f"Все заявки ({ui.fmt_int(m['n_cases'])})",
            "p50, ч": round(m["lead_total_p50_h"], 2),
            "p50, сут": round(m["lead_total_p50_h"] / 24.0, 2),
            "p95, сут": round(m["lead_total_p95_h"] / 24.0, 2),
            "Роль": "Контрольная техническая метрика (включает пакетный хвост закрытия)",
        },
        {
            "Показатель": "Время до первого решения (lead_decision)",
            "От начала до": "Первого итога: одобрение, отмена или отказ",
            "Кого считаем": f"Заявки с итогом ({ui.fmt_int(m['noncensored'])})",
            "p50, ч": round(m["lead_decision_p50_h"], 2),
            "p50, сут": round(m["lead_decision_p50_h"] / 24.0, 2),
            "p95, сут": round(m["lead_decision_p95_h"] / 24.0, 2),
            "Роль": f"Основная метрика решения (среднее {m['lead_decision_mean_h'] / 24:.1f} сут — сходится с ориентиром KPMG ~22 сут)",
        },
        {
            "Показатель": "Время до отправки первого предложения (O_Sent*)",
            "От начала до": "Отправки первого предложения клиенту",
            "Кого считаем": f"Заявки с итогом и отправленным предложением ({ui.fmt_int(m['time_to_offer_n'])})",
            "p50, ч": round(m["time_to_offer_p50_h"], 2),
            "p50, сут": round(m["time_to_offer_p50_h"] / 24.0, 3),
            "p95, сут": round(m["time_to_offer_p95_h"] / 24.0, 2),
            "Роль": "Скорость первичной подготовки и отправки предложения клиенту",
        },
        {
            "Показатель": "Время до подготовки предложения (O_Create Offer)",
            "От начала до": "Подготовки первого предложения внутри банка",
            "Кого считаем": f"Заявки с итогом ({ui.fmt_int(m['noncensored'])})",
            "p50, ч": round(m["time_to_offer_created_p50_h"], 2),
            "p50, сут": round(m["time_to_offer_created_p50_h"] / 24.0, 3),
            "p95, сут": None,
            "Роль": "Справочно для сверки с ориентиром 0.92 сут (разница с отправкой ~11 мин)",
        },
    ]
)

plot_clk = clocks_df.iloc[:3].copy()
short_labels = [
    "Полная длительность<br>(lead_total)",
    "До первого решения<br>(lead_decision)",
    "До первого предложения<br>(O_Sent*)",
]
fig_clk = go.Figure()
fig_clk.add_trace(
    go.Bar(
        name="Обычный срок (медиана), суток",
        x=short_labels,
        y=plot_clk["p50, сут"],
        marker_color=ui.PALETTE["blue"],
        text=[f"{v:.2f} сут" for v in plot_clk["p50, сут"]],
        textposition="outside",
    )
)
fig_clk.add_trace(
    go.Bar(
        name="Длительный срок (95% заявок укладываются), суток",
        x=short_labels,
        y=plot_clk["p95, сут"],
        marker_color=ui.PALETTE["amber"],
        text=[f"{v:.2f} сут" for v in plot_clk["p95, сут"]],
        textposition="outside",
    )
)
fig_clk = ui.style_fig(fig_clk, height=380)
fig_clk.update_layout(
    barmode="group",
    title=f"Первое предложение клиенту: {m['time_to_offer_p50_h'] / 24:.2f} суток; затем заявка ждёт решения",
    title_font_size=14,
    yaxis_title="Суток",
    yaxis_range=[0, max(plot_clk["p95, сут"]) * 1.18],
    margin=dict(t=56, b=110, l=20, r=20),
)
st.plotly_chart(_dash_fix(fig_clk), width="stretch")
st.info(
    f"**Пояснение к метрикам:** медиана — середина распределения: у половины заявок срок меньше, у половины больше. "
    f"Первое предложение отправлено через **{m['time_to_offer_p50_h']:.1f} часа** "
    f"({m['time_to_offer_p50_h'] / 24:.2f} суток); медианное время до решения — "
    f"**{m['lead_decision_p50_h'] / 24:.2f} суток**. Значит, основная часть ожидания возникает уже после отправки предложения."
)
st.dataframe(
    clocks_df,
    width="stretch",
    hide_index=True,
    column_config={
        "Показатель": st.column_config.TextColumn("Показатель", width="medium"),
        "От начала до": st.column_config.TextColumn("От начала до", width="medium"),
        "Кого считаем": st.column_config.TextColumn("Кого считаем", width="medium"),
        "p50, ч": st.column_config.NumberColumn("p50, ч", format="%.2f"),
        "p50, сут": st.column_config.NumberColumn("p50, сут", format="%.2f"),
        "p95, сут": st.column_config.NumberColumn("p95, сут", format="%.2f"),
        "Роль": st.column_config.TextColumn("Роль", width="large"),
    },
)

st.divider()

# ---- Section 2: Interval Decomposition vs Instance Queue ----
st.subheader(
    "2. Декомпозиция фонда времени до решения и отдельная мера очереди сотрудников"
)
col_d1, col_d2 = st.columns([1.25, 1.0], gap="large")

with col_d1:
    fig_ts = go.Figure()
    fig_ts.add_trace(
        go.Bar(
            name="Доля в общем фонде часов",
            y=ts["label"],
            x=ts["share"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["blue"],
            text=[f"{v * 100:.2f}%" for v in ts["share"]],
            textposition="outside",
        )
    )
    fig_ts.add_trace(
        go.Bar(
            name="Медианная доля внутри кейса",
            y=ts["label"],
            x=ts["case_median_share"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["teal"],
        )
    )
    fig_ts = ui.style_fig(
        fig_ts, height=390, margin={"l": 10, "r": 55, "t": 52, "b": 110}
    )
    fig_ts.update_layout(
        barmode="group",
        title="Интервальная декомпозиция<br>(сумма классов по кейсу = lead_decision)",
        xaxis_title="Доля времени, %",
        xaxis_range=[0, max(ts["case_median_share"].max(), ts["share"].max()) * 118.0],
    )
    fig_ts.update_layout(
        title_font_size=14,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.20,
            x=0.5,
            xanchor="center",
            font_size=11,
        ),
    )
    fig_ts.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_ts), width="stretch")

with col_d2:
    q_sub = rw.sort_values("queue_p50_min", ascending=False)
    fig_q = go.Figure(
        go.Bar(
            y=q_sub["activity"],
            x=q_sub["queue_p50_min"],
            orientation="h",
            marker_color=ui.PALETTE["amber"],
            text=[f"{v:.1f} мин" for v in q_sub["queue_p50_min"]],
            textposition="outside",
            hovertemplate="<b>%{y}</b><br>Очередь экземпляра p50: %{x:.1f} мин<br>Активная работа p50: %{customdata:.1f} мин<extra></extra>",
            customdata=q_sub["active_p50_min"],
        )
    )
    fig_q = ui.style_fig(
        fig_q, height=390, margin={"l": 10, "r": 65, "t": 52, "b": 64}, legend_top=False
    )
    fig_q.update_layout(
        title=(
            f"Очередь сотрудников по экземплярам,<br>sum(queue_s) на кейс: p50 = {m['queue_sum_median_h']:.2f} ч,"
            f"p90 = {m['queue_sum_p90_h']:.1f} ч)"
        ),
        xaxis_title="Медиана t_first_start − t_schedule, минут",
        xaxis_range=[0, max(q_sub["queue_p50_min"].max() * 1.25, 10.0)],
    )
    fig_q.update_layout(title_font_size=13)
    fig_q.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_q), width="stretch")

ts_disp = ts[
    [
        "label",
        "wait_kind",
        "n",
        "gap_h",
        "median_h",
        "share",
        "case_median_share",
        "nonwork_share",
    ]
].copy()
ts_disp.columns = [
    "Класс интервала",
    "Код (wait_kind)",
    "Число интервалов",
    "Сумма часов",
    "Медиана интервала, ч",
    "Доля пула",
    "Медианная доля в кейсе",
    "Доля вне раб. окна",
]
ts_disp["Сумма часов"] = ts_disp["Сумма часов"].round(1)
ts_disp["Медиана интервала, ч"] = ts_disp["Медиана интервала, ч"].round(4)
for col_p in ["Доля пула", "Медианная доля в кейсе", "Доля вне раб. окна"]:
    ts_disp[col_p] = (ts_disp[col_p] * 100.0).round(2).map(lambda x: f"{x:.2f}%")
st.dataframe(ts_disp, width="stretch", hide_index=True)


st.divider()

# ---- Section 3: Working vs Non-Working Window ----
st.subheader("3. Календарное и нерабочее окно (Europe/Amsterdam, Пн–Пт 08:00–18:00)")
nw_col1, nw_col2 = st.columns([1.0, 1.3], gap="large")

with nw_col1:
    fig_nw = go.Figure(
        go.Pie(
            labels=nw["label"],
            values=nw["hours"],
            hole=0.52,
            marker_colors=[ui.PALETTE["teal"], ui.PALETTE["slate"]],
            textinfo="percent+label",
            textposition="inside",
            hovertemplate="<b>%{label}</b><br>Часов: %{value:,.0f}<br>Доля: %{percent}<extra></extra>",
        )
    )
    fig_nw = ui.style_fig(fig_nw, height=340, legend_top=True)
    fig_nw.update_layout(
        margin=dict(t=52, b=44, l=10, r=10),
        title_font_size=13,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.12,
            x=0.5,
            xanchor="center",
            font_size=11,
        ),
    )
    fig_nw.update_layout(
        title=f"Вне окна Пн–Пт 08:00–18:00 проходит {m['nonwork_share'] * 100:.2f}%<br>межсобытийного времени"
    )
    st.plotly_chart(_dash_fix(fig_nw), width="stretch")

with nw_col2:
    ts_cal = ts.copy()
    ts_cal["nonwork_h"] = ts_cal["gap_h"] - ts_cal["work_h"]
    fig_cal = go.Figure()
    fig_cal.add_trace(
        go.Bar(
            name="В рабочем окне Пн–Пт 08–18, %",
            y=ts_cal["label"],
            x=(1.0 - ts_cal["nonwork_share"]) * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["teal"],
        )
    )
    fig_cal.add_trace(
        go.Bar(
            name="Ночи и выходные, %",
            y=ts_cal["label"],
            x=ts_cal["nonwork_share"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["slate"],
        )
    )
    fig_cal = ui.style_fig(fig_cal, height=340)
    fig_cal.update_layout(
        margin=dict(t=44, b=110, l=10, r=10),
        title_font_size=14,
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.24,
            x=0.5,
            xanchor="center",
            font_size=11,
        ),
    )
    fig_cal.update_layout(
        barmode="stack",
        title="Структура рабочего и нерабочего времени внутри каждого класса",
        xaxis_title="Доля внутри класса, %",
    )
    fig_cal.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_cal), width="stretch")

nw_disp = nw.copy()
nw_disp["Доля, %"] = (nw_disp["share"] * 100.0).round(2)
nw_disp["Часов"] = nw_disp["hours"].round(1)
st.dataframe(
    nw_disp[["label", "Часов", "Доля, %"]].rename(
        columns={"label": "Период календаря (Europe/Amsterdam)"}
    ),
    width="stretch",
    hide_index=True,
)
