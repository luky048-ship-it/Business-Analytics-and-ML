"""1. Protocol: finding -> proof -> change -> scenario -> verification -> owner. Reads only gold."""
from __future__ import annotations

from pathlib import Path
import json

import pandas as pd
import plotly.express as px
import streamlit as st

BASE = Path(__file__).resolve().parents[1]
GOLD = BASE / "artifacts" / "gold"


@st.cache_data
def load_json(name: str) -> dict:
    with open(GOLD / name, encoding="utf-8") as fh:
        return json.load(fh)


def status(v: float, target: float, warning: float, direction: str) -> str:
    if direction == "lower_is_better":
        if v <= target:
            return "🟢 норма"
        if v <= warning:
            return "🟡 внимание"
        return "🔴 отклонение"
    if v >= target:
        return "🟢 норма"
    if v >= warning:
        return "🟡 внимание"
    return "🔴 отклонение"


st.title("1. Протокол решения")
st.caption("Почему эта страница: заказчику нужен ответ, а не графики — находка, доказательство, изменение, эффект, проверка, владелец.")
k = load_json("kpi.json")
d = load_json("decision.json")
m = load_json("metrics.json")

st.subheader("Пять KPI-карточек (пороги не согласованы с владельцем)")
cols = st.columns(5)
ld = k["lead_decision"]
with cols[0]:
    st.metric("lead_decision p50", f"{ld['p50_h']/24:.2f} сут", f"p95 {ld['p95_h']/24:.1f} сут")
    st.caption(ld["definition"])
    st.write(status(ld["p50_h"], ld["target"]["p50_h"], ld["warning"]["p50_h"], "lower_is_better"))
    st.caption(f"Цель p50 {ld['target']['p50_h']/24:.1f} сут; действие: {ld['action']}")
fe = k["flow_efficiency"]
with cols[1]:
    st.metric("flow_efficiency p50", f"{fe['p50']*100:.3f}%")
    st.caption(fe["definition"])
    st.write(status(fe["p50"], fe["target"], fe["warning"], "higher_is_better"))
    st.caption(f"Цель {fe['target']*100:.3f}%; действие: {fe['action']}")
ws = k["wait_split"]
with cols[2]:
    st.metric("ожидание клиента", f"{ws['wait_client_call_share']*100:.1f}% lead",
              f"очередь sum(queue) p50 {ws['queue_sum_median_h']:.2f} ч")
    st.caption(ws["definition"])
    st.write(status(ws["wait_client_call_share"], ws["target"]["wait_client_share"],
                    ws["warning"]["wait_client_share"], "lower_is_better"))
    st.caption("Запрещено: «ожидание сотрудника отсутствует». Корректно: интервальная доля wait_employee ≈0 — артефакт, очередь измеряется по экземплярам.")
sc = k["selected_conversion"]
with cols[3]:
    st.metric("конверсия Selected", f"{sc['value']*100:.2f}%")
    st.caption(sc["definition"])
    st.write(status(sc["value"], sc["target"], sc["warning"], "higher_is_better"))
    st.caption(f"Цель {sc['target']*100:.0f}%; Accepted не смешивать. {sc['action']}")
cc = k["cancel_after_call"]
with cols[4]:
    st.metric("отмены после обзвона", f"{cc['share']*100:.1f}%",
              f"медиана интервала {cc['median_last_interval_h']/24:.1f} сут")
    st.caption(cc["definition"])
    st.write(status(cc["share"], cc["target"]["share"], cc["warning"]["share"], "lower_is_better"))
    st.caption(f"Справочно (фон, не цель): широкий фон {cc['sensitivity_wide_share']*100:.1f}%. {cc['action']}")

st.subheader("Находка → доказательство → изменение")
st.markdown(f"**Находка:** {d['finding']}")
st.json(d["proof"])
st.markdown(f"**Изменение:** {d['proposed_change']}")
st.subheader("Сценарная оценка (допущения выписаны, ассоциация — не эффект)")
sc1 = d["scenario_early_close"]
st.write(
    f"Раннее закрытие через {sc1['threshold_d']:.0f} дней неактивности "
    f"({sc1['status']}): затронуто {sc1['affected']:,} отмен "
    f"({sc1['affected_share']*100:.1f}% отмен); медианная экономия "
    f"{sc1['median_saving_h']/24:.1f} сут на затронутый кейс; "
    f"суммарно {sc1['total_saving_h']/24:,.0f} сут WIP. "
    f"Медиана всего пула не меняется: {sc1['new_lead_p50_h']/24:.2f} сут "
    f"(delta {sc1['lead_delta_p50_h']:.1f} ч). {sc1['conversion_note']}."
)
sc2 = d["scenario_early_contact"]
st.write(
    f"Ранний первый контакт: {sc2['status']}, on-rule "
    f"{sc2['followup_on_rule_share']*100:.1f}%. Рекомендация: {sc2['recommendation']}."
)
st.caption("Допущения: " + "; ".join(d["assumptions"]))
st.subheader("Способ проверки и владелец")
st.write(d["verification"] + f". Владелец: {d['owner']}. Адресат: {d['addressee']}.")
fig = px.bar(pd.DataFrame([
    {"показатель": "lead p50, сут", "значение": m["lead_decision_p50_h"] / 24},
    {"показатель": "очередь p50, ч", "значение": m["queue_sum_median_h"]},
    {"показатель": "конверсия, %", "значение": m["selected_conversion"] * 100},
]), x="показатель", y="значение")
st.plotly_chart(fig, use_container_width=True)
st.caption("Оговорка: причинных выводов нет; таймер follow-up не идентифицирует эффект изменения правила.")
