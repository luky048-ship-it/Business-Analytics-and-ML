"""4. Маршруты и повторы: Парето вариантов, интерактивный DFG с двумя порогами, события vs экземпляры, ate_abort и мультиоффер."""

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
    "4. Маршруты, соответствие процессу и повторы работы",
    "Вариантный анализ и Парето, граф переходов (DFG) с отсечением по частоте и времени, переделки по schedule и мультиоффер",
)

m = ui.load_json("metrics.json")
vv = ui.load_parquet("variants.parquet")
de = ui.load_parquet("dfg_edges.parquet")
rw = ui.load_parquet("rework.parquet")
osum = ui.load_parquet("offers_summary.parquet")

ui.why_and_def(
    "Вопрос заказчика — насколько стандартизирован маршрут заявки, сколько работы переделывается "
    "или выбрасывается впустую и вреден ли перевыпуск оффера. "
    "Клетки карты потерь TIMWOOD: Rework, Overproduction, Defects.",
    "Вариант — полная последовательность activity внутри кейса без lifecycle. "
    "Граница экземпляра задачи Workflow — событие schedule данной активности (вклинивания других активностей экземпляр не рвут). "
    "Переделка — 2+ экземпляра одной активности в кейсе; выброшенная работа — завершение ate_abort или withdraw.",
)

# ---- Section 1: Variants & Pareto ----
st.subheader(
    f"1. Варианты маршрутов и кривая Парето ({ui.fmt_int(m['n_variants'])} вариантов на {ui.fmt_int(m['n_cases'])} заявок)"
)
v_col1, v_col2 = st.columns([1.25, 1.0], gap="large")

with v_col1:
    top_v = vv.head(500)
    fig_par = go.Figure()
    fig_par.add_trace(
        go.Scatter(
            x=top_v["rank"],
            y=top_v["cum_share"] * 100.0,
            mode="lines",
            line={"width": 3, "color": ui.PALETTE["blue"]},
            name="Накопленная доля кейсов, %",
            hovertemplate="Ранг варианта: %{x}<br>Накопленное покрытие: %{y:.2f}%<extra></extra>",
        )
    )
    for k_n, col_m in [
        (5, ui.PALETTE["teal"]),
        (20, ui.PALETTE["amber"]),
        (100, ui.PALETTE["red"]),
        (500, ui.PALETTE["navy"]),
    ]:
        share_k = m[f"variants_top{k_n}_share"] * 100.0
        fig_par.add_trace(
            go.Scatter(
                x=[k_n],
                y=[share_k],
                mode="markers+text",
                text=[f"Топ-{k_n}: {share_k:.1f}%"],
                textposition="bottom right",
                marker={"size": 10, "color": col_m},
                showlegend=False,
            )
        )
    fig_par = ui.style_fig(fig_par, height=350, legend_top=False)
    fig_par.update_layout(
        title="Накопленное покрытие кейсов топ-500 вариантами (лог-шкала ранга)",
        xaxis={"title": "Ранг варианта (логарифмическая шкала)", "type": "log"},
        yaxis={"title": "Покрытие заявок, %", "range": [0, 50]},
    )
    st.plotly_chart(fig_par, width="stretch")

with v_col2:
    cov_df = pd.DataFrame(
        [
            {
                "Срез вариантов": "Топ-1 (самый частый маршрут)",
                "Кейсов": m["variants_top1_cases"],
                "Покрытие": f"{m['variants_top1_share'] * 100:.2f}%",
            },
            {
                "Срез вариантов": "Топ-5 вариантов",
                "Кейсов": int(vv.head(5)["n"].sum()),
                "Покрытие": f"{m['variants_top5_share'] * 100:.2f}%",
            },
            {
                "Срез вариантов": "Топ-20 вариантов",
                "Кейсов": int(vv.head(20)["n"].sum()),
                "Покрытие": f"{m['variants_top20_share'] * 100:.2f}%",
            },
            {
                "Срез вариантов": "Топ-100 вариантов",
                "Кейсов": int(vv.head(100)["n"].sum()),
                "Покрытие": f"{m['variants_top100_share'] * 100:.2f}%",
            },
            {
                "Срез вариантов": "Топ-500 вариантов",
                "Кейсов": int(vv.head(500)["n"].sum()),
                "Покрытие": f"{m['variants_top500_share'] * 100:.2f}%",
            },
        ]
    )
    st.dataframe(cov_df, width="stretch", hide_index=True)
    st.caption(
        f"**Методическое следствие:** самый частый маршрут покрывает лишь **{m['variants_top1_share'] * 100:.2f}%** кейсов "
        f"({ui.fmt_int(m['variants_top1_cases'])} заявок), поэтому «отклонение от самого частого варианта» НЕ является "
        "метрикой несоответствия (conformance). Вместо него ниже используется покрытие отсечённого графа DFG."
    )

with st.expander("Показать топ-15 маршрутов (полные цепочки активностей)"):
    vv_disp = vv.head(15).copy()
    vv_disp["Доля, %"] = (vv_disp["share"] * 100.0).round(2)
    vv_disp["Накопленно, %"] = (vv_disp["cum_share"] * 100.0).round(2)
    st.dataframe(
        vv_disp[["rank", "n", "Доля, %", "Накопленно, %", "variant"]].rename(
            columns={
                "rank": "Ранг",
                "n": "Кейсов",
                "variant": "Последовательность активностей",
            }
        ),
        width="stretch",
        hide_index=True,
    )

st.divider()

# ---- Section 2: Interactive DFG + Conformance coverage ----
st.subheader(
    "2. Граф переходов (DFG) и Conformance-покрытие при отсечении редких и быстрых рёбер"
)
sl1, sl2 = st.columns(2)
with sl1:
    min_case_share = st.slider(
        "Порог отсечения по частоте: минимальная доля кейсов ребра (case_share)",
        min_value=0.01,
        max_value=0.50,
        value=0.05,
        step=0.01,
    )
with sl2:
    min_median_h = st.slider(
        "Порог отсечения по времени: минимальная медиана перехода (median_h, часов)",
        min_value=0.0,
        max_value=72.0,
        value=0.0,
        step=1.0,
    )

filtered_edges = de[
    (de["case_share"] >= min_case_share) & (de["median_h"] >= min_median_h)
].copy()
covered_share = float(filtered_edges["event_share"].sum())
outside_share = max(0.0, 1.0 - covered_share)

k_dfg1, k_dfg2, k_dfg3, k_dfg4 = st.columns(4)
k_dfg1.metric("Рёбер в модели", f"{len(filtered_edges)} из {m['dfg_edges_n']}")
k_dfg2.metric("Покрытие переходов моделью", f"{covered_share * 100:.2f}%")
k_dfg3.metric("Переходов вне отсечённой модели", f"{outside_share * 100:.2f}%")
k_dfg4.metric("Схлопнуто самопереходов", ui.fmt_int(m["dfg_self_loops_excluded"]))

fig_dfg = ui.build_dfg_figure(
    filtered_edges,
    title=(
        f"Трёхслойный граф переходов DFG: case_share ≥ {min_case_share:.2f}, median_h ≥ {min_median_h:.0f} ч "
        f"(цвет ребра: красный ≥48 ч, янтарный 4–48 ч, серый <4 ч)"
    ),
)
st.plotly_chart(fig_dfg, width="stretch")

de_disp = filtered_edges.head(25)[
    [
        "activity_from",
        "activity_to",
        "n_cases",
        "case_share",
        "n",
        "event_share",
        "median_h",
        "p90_h",
    ]
].copy()
de_disp["case_share"] = (de_disp["case_share"] * 100.0).round(2)
de_disp["event_share"] = (de_disp["event_share"] * 100.0).round(2)
de_disp["median_h"] = de_disp["median_h"].round(3)
de_disp["p90_h"] = de_disp["p90_h"].round(2)
st.dataframe(
    de_disp.rename(
        columns={
            "activity_from": "Откуда",
            "activity_to": "Куда",
            "n_cases": "Кейсов",
            "case_share": "Доля кейсов, %",
            "n": "Переходов",
            "event_share": "Доля переходов, %",
            "median_h": "Медиана, ч",
            "p90_h": "p90, ч",
        }
    ),
    width="stretch",
    hide_index=True,
)
st.caption(
    "Тавтологические «правила порядка» вида «X раньше A_Create Application» исключены (A_Create Application стоит первым в 100% кейсов). "
    "Самопереходы схлопнуты и анализируются ниже через экземпляры задач `rework.parquet`."
)

st.divider()

# ---- Section 3: Events vs Instances, Rework & Discarded Work ----
st.subheader(
    "3. События против экземпляров задачи, переделка (2+ schedule) и выброшенная работа (ate_abort)"
)
r_col1, r_col2 = st.columns(2, gap="large")

with r_col1:
    fig_ev = go.Figure()
    fig_ev.add_trace(
        go.Bar(
            name="Сырые события Workflow",
            y=rw["activity"],
            x=rw["n_events"],
            orientation="h",
            marker_color=ui.PALETTE["slate"],
        )
    )
    fig_ev.add_trace(
        go.Bar(
            name="Экземпляры задач (по schedule)",
            y=rw["activity"],
            x=rw["n_instances"],
            orientation="h",
            marker_color=ui.PALETTE["blue"],
        )
    )
    fig_ev = ui.style_fig(fig_ev, height=370)
    fig_ev.update_layout(
        barmode="group",
        title="Счёт по событиям завышает объём задач в 2–6 раз",
        xaxis_title="Количество",
    )
    fig_ev.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_ev, width="stretch")

with r_col2:
    fig_rw = go.Figure()
    fig_rw.add_trace(
        go.Bar(
            name="Переделка: 2+ экземпляра в кейсе, % кейсов",
            y=rw["activity"],
            x=rw["rework_rate"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["teal"],
        )
    )
    fig_rw.add_trace(
        go.Bar(
            name="Выброшено: ate_abort, % экземпляров",
            y=rw["activity"],
            x=rw["ate_abort_rate"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["red"],
        )
    )
    fig_rw = ui.style_fig(fig_rw, height=370)
    fig_rw.update_layout(
        barmode="group",
        title="Выброшенная работа (ate_abort) доминирует над настоящей переделкой",
        xaxis_title="Доля, %",
    )
    fig_rw.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_rw, width="stretch")

rw_disp = rw[
    [
        "activity",
        "n_events",
        "n_instances",
        "events_per_instance",
        "n_cases",
        "n_cases_rework",
        "rework_rate",
        "ate_abort_rate",
        "withdraw_rate",
        "never_started_rate",
    ]
].copy()
rw_disp["events_per_instance"] = rw_disp["events_per_instance"].round(2)
for col_r in ["rework_rate", "ate_abort_rate", "withdraw_rate", "never_started_rate"]:
    rw_disp[col_r] = (rw_disp[col_r] * 100.0).round(2)
st.dataframe(
    rw_disp.rename(
        columns={
            "activity": "Задача Workflow",
            "n_events": "Событий",
            "n_instances": "Экземпляров",
            "events_per_instance": "Соб./экз.",
            "n_cases": "Кейсов",
            "n_cases_rework": "Кейсов 2+ экз.",
            "rework_rate": "Переделка, %",
            "ate_abort_rate": "ate_abort, %",
            "withdraw_rate": "withdraw, %",
            "never_started_rate": "Не начато, %",
        }
    ),
    width="stretch",
    hide_index=True,
)

st.divider()

# ---- Section 4: Multi-offer & Conversion ----
st.subheader(
    f"4. Мультиоффер и конверсия по Selected (доля мультиоффера {m['multi_offer_share'] * 100:.2f}%, максимум {m['max_offers_per_case']} офферов)"
)
o_col1, o_col2 = st.columns([1.15, 1.0], gap="large")

with o_col1:
    fig_off = go.Figure()
    fig_off.add_trace(
        go.Bar(
            name="Конверсия заявки по Selected (подписан клиентом), %",
            x=osum["label"],
            y=osum["selected_conversion"] * 100.0,
            marker_color=ui.PALETTE["green"],
            text=[f"{v * 100:.2f}%" for v in osum["selected_conversion"]],
            textposition="outside",
        )
    )
    fig_off.add_trace(
        go.Bar(
            name="Справочно: доля кейсов с Accepted == True (не конверсия), %",
            x=osum["label"],
            y=osum["accepted_case_share"] * 100.0,
            marker_color=ui.PALETTE["slate"],
            text=[f"{v * 100:.2f}%" for v in osum["accepted_case_share"]],
            textposition="outside",
        )
    )
    fig_off = ui.style_fig(fig_off, height=340)
    fig_off.update_layout(
        barmode="group",
        title="Конверсия Selected растёт при перевыпуске условий (ассоциация, не причинный эффект)",
        yaxis_title="Доля кейсов корзины, %",
        yaxis_range=[0, 95],
    )
    st.plotly_chart(fig_off, width="stretch")

with o_col2:
    osum_disp = osum[
        [
            "label",
            "n_cases",
            "share",
            "selected_conversion",
            "accepted_case_share",
            "median_amount",
        ]
    ].copy()
    osum_disp["share"] = (osum_disp["share"] * 100.0).map(lambda x: f"{x:.2f}%")
    osum_disp["selected_conversion"] = (osum_disp["selected_conversion"] * 100.0).map(
        lambda x: f"{x:.2f}%"
    )
    osum_disp["accepted_case_share"] = (osum_disp["accepted_case_share"] * 100.0).map(
        lambda x: f"{x:.2f}%"
    )
    osum_disp["median_amount"] = osum_disp["median_amount"].round(0)
    st.dataframe(
        osum_disp.rename(
            columns={
                "label": "Число офферов в заявке",
                "n_cases": "Кейсов",
                "share": "Доля пула",
                "selected_conversion": "Конверсия Selected",
                "accepted_case_share": "Accepted (справочно)",
                "median_amount": "Медиана суммы, €",
            }
        ),
        width="stretch",
        hide_index=True,
    )
    st.caption(
        f"**Сверка с внешним ориентиром KPMG:** при 2+ офферах конверсия совпадает один-в-один "
        f"(**{m['selected_conversion_multi'] * 100:.2f}%** = 73.24%). По «одному офферу» в ориентире указано 69.09%, "
        f"что совпадает с нашей **общей** конверсией по всем кейсам (**{m['selected_conversion'] * 100:.2f}%**), "
        f"тогда как строго на `n_offers == 1` конверсия равна **{m['selected_conversion_n1'] * 100:.2f}%** — расхождение ярлыка знаменателя зафиксировано без подгонки."
    )

ui.caveat(
    f"Нельзя смешивать `Selected` (оффер выбран к выдаче: **{m['selected_conversion'] * 100:.2f}%** кейсов, "
    f"**{m['selected_per_offer'] * 100:.2f}%** офферов, не более {m['max_selected_per_case']} на кейс) и `Accepted` "
    f"(предварительная квалификация оффера: **{m['accepted_case_share'] * 100:.2f}%** кейсов, **{m['accepted_per_offer'] * 100:.2f}%** офферов, до 10 на кейс). "
    "Рост конверсии на 2–3+ офферах отражает отбор вовлечённых клиентов в переговорный цикл, а не рекомендацию искусственно дробить офферы."
)
