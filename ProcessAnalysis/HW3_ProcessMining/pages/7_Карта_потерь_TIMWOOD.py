"""7. TIMWOOD map. Reads only gold."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

BASE = Path(__file__).resolve().parents[1]
GOLD = BASE / "artifacts" / "gold"


@st.cache_data
def load_parquet(name: str) -> pd.DataFrame:
    return pd.read_parquet(GOLD / name)


st.title("7. Карта потерь TIMWOOD")
st.caption("Почему эта страница: TIMWOOD — карта покрытия, а не структура дашборда. Напротив каждой потери — метрика или честное «нет данных».")
wm = load_parquet("waste_map.parquet")
st.table(wm)
fig = px.bar(wm.dropna(subset=["value"]), x="waste", y="value", title="Потери с измеримой метрикой (Transport — нет данных)")
st.plotly_chart(fig, use_container_width=True)
st.markdown(
    "- Waiting: доля wait_client_call — нижняя граница; pause_other частично тоже ожидание.\n"
    "- Overprocessing: E1 0.7257 — ассоциация.\n"
    "- Rework: never_started 14.68%.\n"
    "- Motion: медиана рук на кейс 6.\n"
    "- Inventory: WIP часо-кейсы при учётном раннем закрытии.\n"
    "- Transport: нет данных — в журнале нет перемещений.\n"
    "- Defects: доля отмен 33.1% — ассоциация.\n"
    "- Overproduction: delayed-repeat офферы 13.8%."
)
st.caption("Оговорка: причинных выводов нет; стоимости в журнале нет, деньги не выдумываем.")
