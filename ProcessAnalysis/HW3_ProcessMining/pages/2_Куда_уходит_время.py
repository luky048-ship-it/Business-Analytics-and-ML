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

ui.setup_page(
    "2. Куда уходит время",
    "Три варианта часов заявки, точная интервальная декомпозиция времени до решения, внутренняя очередь и нерабочее окно Амстердама",
)

m = ui.load_json("metrics.json")
ts = ui.load_parquet("time_split.parquet")
nw = ui.load_parquet("nonwork.parquet")
rw = ui.load_parquet("rework.parquet")

ui.why_and_def(
    "Вопрос заказчика — почему заявка живёт ~19 суток при десятках минут реальной работы, "
    "и кто именно держит процесс: сотрудники банка, клиент или календарное окно. "
    "Клетка карты потерь TIMWOOD: Waiting.",
    "Основная бизнес-метрика — lead_decision (от первого события кейса до первого терминального статуса). "
    "Интервальная декомпозиция разбивает каждый межсобытийный интервал до t_decision на 7 взаимоисключающих классов "
    "(сумма долей строго = 1.0). Внутренняя очередь по экземплярам (t_first_start − t_schedule) приводится отдельно "
    "и никогда не складывается с интервальными долями из-за параллельности задач.",
)

# ---- Section 1: Three Clocks ----
st.subheader("1. Три часов процесса (Three Clocks)")
clocks_df = pd.DataFrame(
    [
        {
            "Часы": "lead_total (полное время жизни)",
            "Границы интервала": "Первое событие кейса → последнее событие кейса",
            "Выборка": f"Все кейсы ({ui.fmt_int(m['n_cases'])})",
            "p50, ч": round(m["lead_total_p50_h"], 2),
            "p50, сут": round(m["lead_total_p50_h"] / 24.0, 2),
            "p95, сут": round(m["lead_total_p95_h"] / 24.0, 2),
            "Роль": "Контрольная техническая метрика (включает пакетный хвост закрытия)",
        },
        {
            "Часы": "lead_decision (основная бизнес-метрика)",
            "Границы интервала": "Первое событие кейса → первое терминальное (A_Pending / A_Cancelled / A_Denied)",
            "Выборка": f"Нецензурированные ({ui.fmt_int(m['noncensored'])})",
            "p50, ч": round(m["lead_decision_p50_h"], 2),
            "p50, сут": round(m["lead_decision_p50_h"] / 24.0, 2),
            "p95, сут": round(m["lead_decision_p95_h"] / 24.0, 2),
            "Роль": f"Основная метрика решения (среднее {m['lead_decision_mean_h'] / 24:.1f} сут — сходится с ориентиром KPMG ~22 сут)",
        },
        {
            "Часы": "time_to_offer (первая отправка O_Sent*)",
            "Границы интервала": "Первое событие кейса → первый O_Sent* (клиент узнал об оффере)",
            "Выборка": f"Нецензурированные с O_Sent* ({ui.fmt_int(m['time_to_offer_n'])})",
            "p50, ч": round(m["time_to_offer_p50_h"], 2),
            "p50, сут": round(m["time_to_offer_p50_h"] / 24.0, 3),
            "p95, сут": round(m["time_to_offer_p95_h"] / 24.0, 2),
            "Роль": "Скорость первичной подготовки и отправки предложения клиенту",
        },
        {
            "Часы": "time_to_offer_created (вторичное поле)",
            "Границы интервала": "Первое событие кейса → первый O_Create Offer (формирование внутри банка)",
            "Выборка": f"Нецензурированные ({ui.fmt_int(m['noncensored'])})",
            "p50, ч": round(m["time_to_offer_created_p50_h"], 2),
            "p50, сут": round(m["time_to_offer_created_p50_h"] / 24.0, 3),
            "p95, сут": None,
            "Роль": "Справочно для сверки с ориентиром 0.92 сут (разница с отправкой ~11 мин)",
        },
    ]
)

c_clk1, c_clk2 = st.columns([1.05, 1.35], gap="large")
with c_clk1:
    plot_clk = clocks_df.iloc[:3]
    fig_clk = go.Figure()
    fig_clk.add_trace(
        go.Bar(
            name="Медиана (p50), суток",
            x=plot_clk["Часы"].str.split(" \\(").str[0],
            y=plot_clk["p50, сут"],
            marker_color=ui.PALETTE["blue"],
            text=[f"{v:.2f} сут" for v in plot_clk["p50, сут"]],
            textposition="outside",
        )
    )
    fig_clk.add_trace(
        go.Bar(
            name="95-й перцентиль (p95), суток",
            x=plot_clk["Часы"].str.split(" \\(").str[0],
            y=plot_clk["p95, сут"],
            marker_color=ui.PALETTE["amber"],
            text=[f"{v:.2f} сут" for v in plot_clk["p95, сут"]],
            textposition="outside",
        )
    )
    fig_clk = ui.style_fig(fig_clk, height=340)
    fig_clk.update_layout(
        barmode="group",
        title="Банк готовит первый оффер медианно за 0.93 суток, остальное — ожидание исхода",
        yaxis_title="Суток",
        yaxis_range=[0, max(plot_clk["p95, сут"]) * 1.18],
    )
    st.plotly_chart(fig_clk, width="stretch")

with c_clk2:
    st.dataframe(clocks_df, width="stretch", hide_index=True)
    st.caption(
        f"Банк формирует и отправляет первый оффер клиенту медианно за **{m['time_to_offer_p50_h']:.2f} ч** "
        f"(**{m['time_to_offer_p50_h'] / 24:.3f} сут**). Оставшиеся ~18 суток из {m['lead_decision_p50_h'] / 24:.2f} сут "
        "происходят уже после выставления первого оффера."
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
        fig_ts, height=390, margin={"l": 10, "r": 55, "t": 54, "b": 32}
    )
    fig_ts.update_layout(
        barmode="group",
        title="Интервальная декомпозиция (сумма классов по кейсу = lead_decision)",
        xaxis_title="Доля времени, %",
        xaxis_range=[0, max(ts["case_median_share"].max(), ts["share"].max()) * 118.0],
    )
    fig_ts.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_ts, width="stretch")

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
        fig_q, height=390, margin={"l": 10, "r": 65, "t": 54, "b": 32}, legend_top=False
    )
    fig_q.update_layout(
        title=(
            f"Очередь сотрудников по экземплярам (sum(queue_s) на кейс: p50 = {m['queue_sum_median_h']:.2f} ч, "
            f"p90 = {m['queue_sum_p90_h']:.1f} ч)"
        ),
        xaxis_title="Медиана t_first_start − t_schedule, минут",
        xaxis_range=[0, max(q_sub["queue_p50_min"].max() * 1.25, 10.0)],
    )
    fig_q.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_q, width="stretch")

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

ui.caveat(
    f"1) Запрещено трактовать интервальную долю `wait_employee` ({m['wait_wait_employee_share'] * 100:.4f}%) "
    "как «отсутствие очереди сотрудников»: событие `schedule` почти мгновенно перекрывается статусным маркером "
    "`A_*`/`O_*`, поэтому ожидание старта задачи размазывается по `marker_gap` и `system_cycle`. Реальная "
    f"внутренняя очередь измеряется по экземплярам: медиана `sum(queue_s)` = **{m['queue_sum_median_h']:.2f} ч** на кейс "
    f"(p90 = **{m['queue_sum_p90_h']:.1f} ч**; у `W_Handle leads` медиана экземпляра 62.8 мин, у `W_Complete application` — 13.8 мин). "
    f"2) Доля `wait_client_call` (**{m['wait_wait_client_call_share'] * 100:.2f}%**) — строгая нижняя граница ожидания клиента, "
    f"так как в `pause_other` (**{m['wait_pause_other_share'] * 100:.2f}%**) входят приостановленные незвонковые задачи, "
    "часть которых также ждёт клиентских документов."
)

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
        title=f"Вне окна Пн–Пт 08:00–18:00 проходит {m['nonwork_share'] * 100:.2f}% межсобытийного времени"
    )
    st.plotly_chart(fig_nw, width="stretch")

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
        barmode="stack",
        title="Структура рабочего и нерабочего времени внутри каждого класса",
        xaxis_title="Доля внутри класса, %",
    )
    fig_cal.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_cal, width="stretch")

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

ui.caveat(
    f"Нерабочее время ({m['nonwork_share'] * 100:.2f}%) рассчитано как точное геометрическое пересечение каждого "
    "интервала `[ts_from, ts_to)` с локальным календарём `Europe/Amsterdam` (с учётом переходов зимнего/летнего времени DST), "
    "а не по грубому флагу часа левого события. В обычной неделе окно Пн–Пт 08:00–18:00 составляет 50 из 168 часов "
    f"(29.76% календаря), поэтому доля {m['work_share'] * 100:.2f}% / {m['nonwork_share'] * 100:.2f}% означает, что многосуточные "
    "паузы ожидания равномерно накрывают рабочие и нерабочие сутки, тогда как `active_work` на 74.6% лежит внутри дневной смены."
)
