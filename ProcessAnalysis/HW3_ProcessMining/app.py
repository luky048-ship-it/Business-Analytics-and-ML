"""HW3 diagnostic tool: home. Reads only gold."""
from __future__ import annotations

from pathlib import Path
import json

import streamlit as st

BASE = Path(__file__).resolve().parent
GOLD = BASE / "artifacts" / "gold"


@st.cache_data
def load_json(name: str) -> dict:
    with open(GOLD / name, encoding="utf-8") as fh:
        return json.load(fh)


st.set_page_config(page_title="Кредитная заявка — диагностика", layout="wide")
st.title("Заявка живёт ~19 суток при минутах работы. Где теряется время?")
st.markdown(
    "Диагностический инструмент владельца процесса кредитной заявки "
    "(операционный руководитель). Лог закрытый, исторический: BPI Challenge 2017, "
    "заявки 2016 года. Живой поток не имитируется."
)

m = load_json("metrics.json")
d = load_json("decision.json")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Кейсы", f"{m['n_cases']:,}".replace(",", " "))
c2.metric("lead_decision p50", f"{m['lead_decision_p50_h']/24:.1f} сут")
c3.metric("flow_efficiency p50", f"{m['flow_efficiency_p50']*100:.3f}%")
c4.metric("Конверсия Selected", f"{m['selected_conversion']*100:.1f}%")
st.caption(
    "Почему эти метрики: вопрос заказчика — где теряется время, сколько заявок "
    "теряется и какое изменение даёт наибольший эффект. Все числа — из gold "
    "(metrics.json), тексты подставляются из вычисленных значений."
)
st.markdown(
    f"**Находка:** {d['finding']}  \n"
    f"**Предлагаемое изменение:** {d['proposed_change']}  \n"
    f"**Владелец:** {d['owner']}. Пороги KPI не согласованы с владельцем "
    "процесса (`threshold_status=not_agreed_with_process_owner`) — раскраска условная."
)
st.page_link("pages/1_Протокол_решения.py", label="→ 1. Протокол решения и 5 KPI", icon="📋")
st.warning(
    "Оговорка: данные наблюдательные, эксперимента нет. Сценарная оценка — "
    "ассоциация, не эффект. Раннее закрытие — изменение правила учёта: медиана "
    "lead time не меняется (delta p50 0.0), эффект только в хвосте и WIP."
)
