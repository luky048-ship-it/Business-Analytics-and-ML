"""5. People and handover. Reads only gold."""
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


st.title("5. Люди и передача работы")
st.caption("Почему эта метрика: переключения съедают и без того минуты активной работы. Клетка потерь: Overprocessing/Motion.")
m = load_json("metrics.json")
ho = load_parquet("handover.parquet")
rp = load_parquet("resources.parquet")

st.subheader("E1 против наивного счёта")
st.write(f"E1 по сегментам {m['e1_segments']:.4f} ({m['e1_pairs']:,} пар) vs наивно по событиям {m['e1_naive']:.4f} — счёт по событиям занижает в разы.")
fig = px.bar(ho, x="level", y="handover_rate", title="Доля смен исполнителя")
st.plotly_chart(fig, use_container_width=True)
st.table(ho.round(4))
st.caption("Оговорка: E1 — смена исполнителя между соседними человеческими сегментами start/resume, без User_1; ассоциация, не причина потерь.")
st.subheader("Нагрузка (только люди; User_1 — автоматизация)")
st.write(f"Автоматизация {m['automation_event_share']*100:.2f}% событий; топ {m['top_resource']} ({m['top_resource_n']:,} событий).")
top = rp[~rp["is_system"]].head(15)
fig2 = px.bar(top, x="resource", y="n_events", title="Топ-15 исполнителей по событиям")
st.plotly_chart(fig2, use_container_width=True)
st.table(top.round(2))
st.caption(f"Оговорка: ночью/выходные работают в основном системы; у людей ночь {m['night_human_share']*100:.2f}%-доля (осторожно: знаменатель — ночные события).")
