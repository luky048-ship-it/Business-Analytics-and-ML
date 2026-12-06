"""1. Протокол решения: находка -> доказательство -> изменение -> сценарий -> проверка -> владелец."""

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
    "1. Протокол решения и 5 KPI процесса",
    "Управленческая сводка для владельца процесса кредитной заявки: от фактов исторического журнала к решению и способу проверки",
)

k = ui.load_json("kpi.json")
d = ui.load_json("decision.json")
m = ui.load_json("metrics.json")

ui.why_and_def(
    "Менять ли порядок повторных контактов после предложения банка и как поступать с заявками, "
    "которые долго не получают ответа? Пять показателей ниже описывают длительность процесса, активную работу, "
    "ожидание клиента, выбор предложения и отмены после звонка. Цветовые ориентиры предварительные и ещё не согласованы с владельцем процесса.",
    "Время до решения считается от первого события заявки до одобрения, отмены или отказа. Остальные показатели помогают "
    "понять, где проходит время и что происходит после отправки предложения.",
)

# ---- 5 KPI Cards ----
st.subheader(
    "Пять KPI-карточек процесса (пороги оценочные — подлежат согласованию с владельцем)"
)
cols = st.columns(5, gap="small")

ld = k["lead_decision"]
with cols[0]:
    ui.render_kpi_card(
        title=ld["title"],
        main_value=f"{ld['p50_h'] / 24:.2f} сут",
        sub_value=f"p50 = {ld['p50_h']:.1f} ч · p95 = {ld['p95_h'] / 24:.2f} сут ({ld['p95_h']:.0f} ч)",
        status_tuple=ui.evaluate_status(
            ld["p50_h"], ld["target"]["p50_h"], ld["warning"]["p50_h"], ld["direction"]
        ),
        threshold_text=(
            f"p50 ≤ {ld['target']['p50_h'] / 24:.0f} сут (внимание > {ld['warning']['p50_h'] / 24:.0f} сут), "
            f"меньше — лучше"
        ),
        definition=ld["definition"],
        action=ld["action"],
    )

fe = k["flow_efficiency"]
with cols[1]:
    ui.render_kpi_card(
        title=fe["title"],
        main_value=f"{fe['p50'] * 100:.3f}%",
        sub_value=f"активная работа p50 = {fe['active_p50_min']:.1f} мин · среднее = {fe['mean'] * 100:.2f}%",
        status_tuple=ui.evaluate_status(
            fe["p50"], fe["target"], fe["warning"], fe["direction"]
        ),
        threshold_text=(
            f"≥ {fe['target'] * 100:.2f}% (внимание < {fe['warning'] * 100:.2f}%), больше — лучше"
        ),
        definition=fe["definition"],
        action=fe["action"],
    )

ws = k["wait_split"]
with cols[2]:
    ui.render_kpi_card(
        title=ws["title"],
        main_value=f"≥ {ws['wait_client_call_share'] * 100:.1f}%",
        sub_value=(
            f"медиана по кейсу {ws['wait_client_call_median_share'] * 100:.1f}% · "
            f"очередь экз. p50 = {ws['queue_sum_median_h']:.2f} ч"
        ),
        status_tuple=ui.evaluate_status(
            ws["wait_client_call_share"],
            ws["target"]["wait_client_share"],
            ws["warning"]["wait_client_share"],
            ws["direction"]["wait_client_share"],
        ),
        threshold_text=(
            f"клиент ≤ {ws['target']['wait_client_share'] * 100:.0f}% "
            f"(внимание > {ws['warning']['wait_client_share'] * 100:.0f}%), меньше — лучше"
        ),
        definition=ws["definition"],
        action=f"{ws['action']} ({ws['ui_prohibition']})",
    )

sc = k["selected_conversion"]
with cols[3]:
    ui.render_kpi_card(
        title=sc["title"],
        main_value=f"{sc['value'] * 100:.2f}%",
        sub_value=f"справочно Accepted (не конверсия): {sc['accepted_case_share'] * 100:.2f}% кейсов",
        status_tuple=ui.evaluate_status(
            sc["value"], sc["target"], sc["warning"], sc["direction"]
        ),
        threshold_text=(
            f"≥ {sc['target'] * 100:.0f}% (внимание < {sc['warning'] * 100:.0f}%), больше — лучше"
        ),
        definition=sc["definition"],
        action=sc["action"],
    )

cc = k["cancel_after_call"]
with cols[4]:
    ui.render_kpi_card(
        title=cc["title"],
        main_value=f"{cc['share'] * 100:.2f}%",
        sub_value=(
            f"{ui.fmt_int(cc['cases'])} отмен · тишина до отмены p50 = "
            f"{cc['median_last_interval_h'] / 24:.1f} сут ({cc['median_last_interval_h']:.1f} ч)"
        ),
        status_tuple=ui.evaluate_status(
            cc["share"],
            cc["target"]["share"],
            cc["warning"]["share"],
            cc["direction"]["share"],
        ),
        threshold_text=(
            f"доля ≤ {cc['target']['share'] * 100:.0f}%, интервал ≤ {cc['target']['median_last_interval_h'] / 24:.0f} сут "
            f"(фон «любой звонок»: {cc['sensitivity_wide_share'] * 100:.2f}%)"
        ),
        definition=cc["definition"],
        action=cc["action"],
    )

st.write("")
st.divider()

# ---- Decision Chain ----
st.subheader("Цепочка управленческого решения")
col_a, col_b = st.columns([1.15, 1.0], gap="large")

with col_a:
    st.markdown(f"#### 1. Находка\n{d['finding']}")
    st.markdown(f"#### 2. Предлагаемое изменение политики\n{d['proposed_change']}")
    st.markdown(
        f"#### 3. Способ проверки и ответственность\n"
        f"- **Адресат:** {d['addressee']}\n"
        f"- **Владелец решения:** {d['owner']}\n"
        f"- **Верификация:** {d['verification']}"
    )

with col_b:
    st.markdown("#### Доказательная база (все значения из `metrics.json`)")
    proof = d["proof"]
    proof_df = pd.DataFrame(
        [
            {
                "Показатель": "Время до решения (lead_decision p50 / p95)",
                "Значение": f"{proof['lead_decision_p50_h'] / 24:.2f} сут ({proof['lead_decision_p50_h']:.1f} ч) / {proof['lead_decision_p95_h'] / 24:.2f} сут",
                "Смысл для решения": "Полный цикл заявки определяется ожиданием, а не обработкой",
            },
            {
                "Показатель": "Активное время человека и flow efficiency (p50)",
                "Значение": f"{proof['active_union_p50_min']:.1f} мин · {proof['flow_efficiency_p50'] * 100:.3f}%",
                "Смысл для решения": "Ускорение ручных операций людей не сожмёт 19-суточный цикл",
            },
            {
                "Показатель": "Нижняя граница ожидания клиента + паузы задач",
                "Значение": f"{proof['wait_wait_client_call_share'] * 100:.2f}% + {proof['wait_pause_other_share'] * 100:.2f}%",
                "Смысл для решения": "Основной резерв времени находится после выставления оффера",
            },
            {
                "Показатель": "Внутренняя очередь по экземплярам sum(queue_s) p50",
                "Значение": f"{proof['queue_sum_median_h']:.2f} ч",
                "Смысл для решения": "Очередь сотрудников реальна, но на порядок меньше клиентской паузы",
            },
            {
                "Показатель": "Автостарт 1-го звонка (≤1 с после O_Sent*)",
                "Значение": f"{proof['call_after_initial_start_auto_share'] * 100:.2f}%",
                "Смысл для решения": "Первичный старт уже автоматический; узкое место — повторный контакт",
            },
            {
                "Показатель": "Попадание follow-up в правило «+4 кал. дня (Вс→Пн)»",
                "Значение": f"{proof['followup_on_rule_share'] * 100:.2f}% (p50 = {proof['followup_p50_h']:.1f} ч)",
                "Смысл для решения": "Работает системный таймер, а не человеческий SLA",
            },
            {
                "Показатель": "Прямой переход W_Call after offers → A_Cancelled",
                "Значение": f"{ui.fmt_int(proof['cancel_after_call_cases'])} отмен ({proof['cancel_after_call_share'] * 100:.2f}%) · p50 тишины {proof['cancel_after_call_median_h']:.1f} ч",
                "Смысл для решения": "Заявки висят ~26.7 суток в полной тишине перед формальной отменой",
            },
        ]
    )
    st.dataframe(proof_df, width="stretch", hide_index=True)

st.divider()

# ---- Scenario evaluation ----
st.subheader("Сценарная оценка изменений и явные допущения")
sc1 = d["scenario_early_close"]
sc2 = d["scenario_early_contact"]

s_left, s_right = st.columns([1.15, 1.0], gap="large")
with s_left:
    q_df = pd.DataFrame(
        [
            {
                "Квантиль": "p50 (медиана)",
                "Факт, сут": m["lead_decision_p50_h"] / 24.0,
                "При закрытии ≥21 сут тишины, сут": sc1["new_lead_p50_h"] / 24.0,
                "Сдвиг, ч": -sc1["lead_delta_p50_h"],
            },
            {
                "Квантиль": "p75",
                "Факт, сут": m["lead_decision_p75_h"] / 24.0,
                "При закрытии ≥21 сут тишины, сут": sc1["new_lead_p75_h"] / 24.0,
                "Сдвиг, ч": -sc1["lead_delta_p75_h"],
            },
            {
                "Квантиль": "p90",
                "Факт, сут": m["lead_decision_p90_h"] / 24.0,
                "При закрытии ≥21 сут тишины, сут": sc1["new_lead_p90_h"] / 24.0,
                "Сдвиг, ч": -sc1["lead_delta_p90_h"],
            },
            {
                "Квантиль": "p95",
                "Факт, сут": m["lead_decision_p95_h"] / 24.0,
                "При закрытии ≥21 сут тишины, сут": sc1["new_lead_p95_h"] / 24.0,
                "Сдвиг, ч": -sc1["lead_delta_p95_h"],
            },
        ]
    )
    fig = go.Figure()
    fig.add_trace(
        go.Bar(
            name="Фактический журнал",
            x=q_df["Квантиль"],
            y=q_df["Факт, сут"],
            marker_color=ui.PALETTE["slate"],
            text=[f"{v:.2f} дн." for v in q_df["Факт, сут"]],
            textposition="outside",
        )
    )
    fig.add_trace(
        go.Bar(
            name=f"Правило закрытия через {sc1['threshold_d']:.0f} сут тишины (учётное)",
            x=q_df["Квантиль"],
            y=q_df["При закрытии ≥21 сут тишины, сут"],
            marker_color=ui.PALETTE["blue"],
            text=[f"{v:.2f} дн." for v in q_df["При закрытии ≥21 сут тишины, сут"]],
            textposition="outside",
        )
    )
    fig = ui.style_fig(fig, height=370)
    fig.update_layout(
        barmode="group",
        title="Квантили lead_decision:<br>почему медиана не двигается, а правый хвост сжимается",
        yaxis_title="Суток до решения",
        yaxis_range=[0, max(q_df["Факт, сут"]) * 1.18],
    )
    st.plotly_chart(_dash_fix(fig), width="stretch")

with s_right:
    st.markdown(
        f"#### Сценарий А. Автозакрытие через {sc1['threshold_d']:.0f} суток тишины"
    )
    st.caption(f"Статус: **{sc1['status_ru']}** (`{sc1['status']}`)")
    st.markdown(
        f"- **Затронуто заявок:** **{ui.fmt_int(sc1['affected'])}** "
        f"(**{sc1['affected_share'] * 100:.2f}%** всех отмен или **{sc1['affected_share_noncen'] * 100:.2f}%** нецензурированных кейсов).\n"
        f"- **Сдвиг медианы всего пула (p50):** **{sc1['lead_delta_p50_h']:.1f} ч** — все затронутые отмены "
        f"лежат правее общей медианы ({m['lead_decision_p50_h'] / 24:.2f} сут), поэтому медиана не меняется.\n"
        f"- **Сжатие хвоста и WIP:** p75 снижается на **{sc1['lead_delta_p75_h']:.1f} ч** ({sc1['lead_delta_p75_h'] / 24:.1f} сут), "
        f"p90 — на **{sc1['lead_delta_p90_h']:.1f} ч**; медианное сокращение простоя на затронутую отмену — "
        f"**{sc1['median_saving_h']:.1f} ч** ({sc1['median_saving_h'] / 24:.1f} сут); суммарная разгрузка открытого пула — "
        f"**{ui.fmt_int(sc1['total_saving_d'])} кейсо-суток** ({ui.fmt_int(sc1['total_saving_h'])} кейсо-часов WIP).\n"
        f"- **Влияние на выдачу:** {sc1['conversion_note']}."
    )

    st.markdown("#### Сценарий Б. Ранний повторный контакт и напоминания после оффера")
    st.caption(f"Статус: **{sc2['status_ru']}** (`{sc2['status']}`)")
    st.markdown(
        f"- **Факт:** {sc2['reason']}.\n- **Решение:** {sc2['recommendation']}."
    )

st.markdown("#### Явные допущения сценарной оценки")
for idx, item in enumerate(d["assumptions"], 1):
    st.markdown(f"{idx}. {item}")

proto_md = ui.load_protocol_md()
if proto_md:
    with st.expander("Предпросмотр выгружаемого документа report/decision_protocol.md"):
        st.markdown(proto_md)

ui.caveat(
    "Сценарная оценка — наблюдательная ассоциация и учётная верхняя граница по ретроспективному журналу, "
    "а не причинный эффект вмешательства. Сокращение правого хвоста при правиле 21 суток возникает "
    "по построению (ранняя фиксация отмены неактивных заявок), а для оценки влияния более раннего "
    "контакта на конверсию Selected необходим рандомизированный A/B-эксперимент."
)
