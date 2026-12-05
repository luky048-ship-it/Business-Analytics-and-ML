"""4. Routes and repeats. Reads only gold."""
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


st.title("4. Маршруты и повторы")
st.caption("Почему эта метрика: предсказуемость процесса и цена переделки. Клетки потерь: Rework, Overproduction.")
m = load_json("metrics.json")
vv = load_parquet("variants.parquet")
de = load_parquet("dfg_edges.parquet")
rw = load_parquet("rework.parquet")
osum = load_parquet("offers_summary.parquet")

st.subheader(f"Варианты: {m['n_variants']:,} (activity без lifecycle)")
st.write(f"Топ-1 {m['variants_top1_share']*100:.2f}%, топ-20 {m['variants_top20_share']*100:.1f}%, топ-100 {m['variants_top100_share']*100:.1f}%. Самый частый маршрут ~3% — не метрика несоответствия.")
fig = px.line(vv.head(500), x="rank", y="cum_share", title="Парето: кумулятивная доля")
st.plotly_chart(fig, use_container_width=True)
st.table(vv.head(20)[["rank", "n", "share", "cum_share"]].round(4))
st.subheader("Граф переходов (DFG, self-loops схлопнуты)")
thr = st.slider("Минимальная доля кейсов ребра", 0.01, 0.50, 0.05, 0.01)
sub = de[de["case_share"] >= thr].head(40)
fig2 = px.bar(sub, x="activity_to", y="case_share", color="activity_from", title=f"Рёбра ≥ {thr:.2f} ({len(sub)} показано)")
st.plotly_chart(fig2, use_container_width=True)
st.table(sub.round(4))
st.caption(f"Оговорка: исключено самопереходов {(m['dfg_self_loops_excluded']):,}; повторы — узлами rework, не рёбрами.")
st.subheader("Переделка и ate_abort (2+ экземпляра по schedule)")
st.table(rw.round(4))
st.caption("Оговорка: граница экземпляра — schedule данной активности; вклинивания других активностей экземпляр не рвут.")
st.subheader("Мультиоффер")
st.write(f"Доля мультиофферов {m['multi_offer_share']*100:.2f}%, max {m['max_offers_per_case']}. Конверсия растёт с числом офферов, но это ассоциация.")
st.table(osum.round(4))
