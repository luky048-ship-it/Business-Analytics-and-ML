"""2. Where time goes. Reads only gold."""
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


@st.cache_data
def load_parquet(name: str) -> pd.DataFrame:
    return pd.read_parquet(GOLD / name)


st.title("2. Куда уходит время")
st.caption("Почему эта метрика: вопрос заказчика — заявка живёт ~19 суток при десятках минут работы. Клетка карты потерь: Waiting.")
m = load_json("metrics.json")
ts = load_parquet("time_split.parquet")
nw = load_parquet("nonwork.parquet")

st.subheader("Три часов (определения из METRICS)")
st.write(
    f"lead_total p50 {m['lead_total_p50_h']/24:.2f} сут; "
    f"lead_decision p50 {m['lead_decision_p50_h']/24:.2f} сут, p95 {m['lead_decision_p95_h']/24:.2f} сут, "
    f"mean {m['lead_decision_mean_h']/24:.1f} сут; "
    f"time_to_offer p50 {m['time_to_offer_p50_h']:.1f} ч. Основная — lead_decision."
)
st.table(pd.DataFrame([
    {"часы": "lead_total", "определение": "первое → последнее событие", "p50_сут": round(m["lead_total_p50_h"]/24, 2)},
    {"часы": "lead_decision", "определение": "первое → первое терминальное", "p50_сут": round(m["lead_decision_p50_h"]/24, 2)},
    {"часы": "time_to_offer", "определение": "первое → первый O_Sent*", "p50_сут": round(m["time_to_offer_p50_h"]/24, 3)},
]))
st.subheader("Декомпозиция lead time по интервалам (сумма = lead_decision)")
fig = px.bar(ts, x="label", y="share", title="Доли классов интервалов")
st.plotly_chart(fig, use_container_width=True)
st.table(ts[["label", "n", "gap_h", "median_h", "share"]].round(4))
st.caption(
    "Оговорка: wait_client_call 71.2% — нижняя граница (pause_other 13.4% частично тоже ожидание); "
    "wait_employee ≈0 — артефакт (очередь — sum(queue_s), медиана "
    f"{m['queue_sum_median_h']:.2f} ч, p90 {m['queue_sum_p90_h']:.1f} ч), никогда не складывать с интервалами."
)
st.subheader("Рабочее / нерабочее окно (Europe/Amsterdam Пн–Пт 08–18, точное пересечение)")
fig2 = px.pie(nw, names="part", values="share", title=f"Нерабочее {m['nonwork_share']*100:.2f}%")
st.plotly_chart(fig2, use_container_width=True)
st.table(nw.round(4))
st.caption("Оговорка: часы календарные; нерабочее — пересечение интервалов с окном, не флаг часа события.")
