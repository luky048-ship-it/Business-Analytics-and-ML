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
    "4. Маршруты, соответствие процессу и повторы работы",
    "Вариантный анализ и Парето, граф переходов (DFG) с отсечением по частоте и времени, переделки по schedule и мультиоффер",
)

m = ui.load_json("metrics.json")
vv = ui.load_parquet("variants.parquet")
de = ui.load_parquet("dfg_edges.parquet")
rw = ui.load_parquet("rework.parquet")
osum = ui.load_parquet("offers_summary.parquet")

ui.why_and_def(
    "**Что узнаем:** повторяются ли рабочие шаги, насколько похожи заявки друг на друга и где работа прекращается до завершения.",
    "**Как читать:** маршрут — последовательность шагов одной заявки. Граф показывает переходы между шагами: "
    "толщина стрелки — в скольких заявках встречается переход, цвет — сколько обычно проходит времени. "
    "Ползунки скрывают редкие переходы; показатели покрытия показывают, какая часть всех переходов осталась на экране. "
    "Это исследовательская карта, а не утверждённый нормативный маршрут.",
)

# ---- Section 1: Variants & Pareto ----
st.subheader(f"1. Насколько похожи маршруты заявок?")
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
    st.plotly_chart(_dash_fix(fig_par), width="stretch")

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
st.subheader("2. Какие шаги следуют друг за другом и где возникают длинные паузы")

st.markdown(
    "**Как читать граф:** круг — шаг процесса, стрелка показывает, что в части заявок следующий шаг начался после предыдущего. "
    "Чем толще стрелка, тем чаще встречается такая последовательность; цвет показывает типичную паузу между шагами. "
    "Ползунки позволяют скрыть редкие переходы или переходы с короткой паузой, а выбор шага — сосредоточиться на его связях. "
    "Процент покрытия показывает, какая доля всех переходов остаётся видна после выбранных фильтров. "
    "Начните с фильтра частоты 5–10%; ослабьте его, если нужно увидеть больше маршрутов."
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

focus_act = st.selectbox(
    "Фокус на активности (только её входящие и исходящие переходы):",
    options=["Весь процесс"] + sorted(de["activity_from"].unique().tolist()),
)

filtered_edges = de[
    (de["case_share"] >= min_case_share) & (de["median_h"] >= min_median_h)
].copy()
if focus_act != "Весь процесс":
    filtered_edges = filtered_edges[
        (filtered_edges["activity_from"] == focus_act)
        | (filtered_edges["activity_to"] == focus_act)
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
st.plotly_chart(_dash_fix(fig_dfg), width="stretch")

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
    "**Вывод:** единого типового маршрута нет — даже самый частый путь встречается лишь в небольшой части заявок. "
    "Поэтому отклонение от одного «эталонного» пути здесь не считалось бы ошибкой. Ниже повторы рабочих задач показаны отдельно."
)

st.divider()

# ---- Section 3: Events vs Instances, Rework & Discarded Work ----
st.subheader("3. Какие рабочие задания повторяются и какие остаются незавершёнными")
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
        title="Число записей в журнале и число рабочих заданий — разные показатели",
        xaxis_title="Количество",
    )
    fig_ev.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_ev), width="stretch")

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
        title="Доля повторных и прерванных рабочих заданий",
        xaxis_title="Доля, %",
    )
    fig_rw.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_rw), width="stretch")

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
st.subheader("4. Как число предложений связано с выбором клиента")
st.caption(
    "Здесь «выбор» означает, что клиент выбрал хотя бы одно предложение. Рядом показан отдельный технический признак Accepted; "
    "он не равен итоговому выбору клиента. Сравнение описывает связь, а не причину."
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
        title="Доля заявок, где клиент выбрал предложение",
        yaxis_title="Доля кейсов корзины, %",
        yaxis_range=[0, 95],
    )
    st.plotly_chart(_dash_fix(fig_off), width="stretch")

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
        "**Вывод:** у заявок с несколькими предложениями доля выбора выше. Это наблюдаемая связь, "
        "а не доказательство, что дополнительные предложения сами по себе повышают вероятность выбора. "
        f"Сверка с внешним ориентиром KPMG: при 2+ офферах конверсия совпадает один-в-один "
        f"(**{m['selected_conversion_multi'] * 100:.2f}%** = 73.24%). По «одному офферу» в ориентире указано 69.09%, "
        f"что совпадает с нашей **общей** конверсией по всем кейсам (**{m['selected_conversion'] * 100:.2f}%**), "
        f"тогда как строго на `n_offers == 1` конверсия равна **{m['selected_conversion_n1'] * 100:.2f}%** — расхождение ярлыка знаменателя зафиксировано без подгонки."
    )
