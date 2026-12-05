"""6. Passport and data quality. Reads only gold."""
from __future__ import annotations

from pathlib import Path
import json

import pandas as pd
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


st.title("6. Паспорт и качество данных")
st.caption("Почему эта метрика: нельзя верить цифрам, не зная цензуры и пропусков. Без этой страницы остальные — самообман.")
m = load_json("metrics.json")
qp = load_parquet("quality.parquet")

st.subheader("Контракт bronze")
st.write(
    f"19 колонок, {m['n_events']:,} событий, {m['n_cases']:,} кейсов, "
    f"{m['n_activities']} активностей, {m['n_resources']} ресурсов. "
    f"Медиана длительности {m['median_case_duration_h']:.1f} ч. A_Accepted в 100% кейсов — не терминальное."
)
st.table(qp)
st.subheader("Цензура и пропуски")
st.write(
    f"Без решения {m['censored']} кейсов ({m['censored_share']*100:.2f}%): "
    f"p50 {m['censored_p50_h']:.1f} ч = {m['censored_p50_h']/24:.1f} сут, "
    f"max {m['censored_max_h']:.1f} ч. Из статистики длительности исключены. "
    f"CreditScore=0 — пропуск ({m['creditscore_missing_share']*100:.1f}%); "
    f"OfferID null на всех O_Create Offer; OfferedAmount пропусков нет."
)
st.caption("Оговорка: единицы — часы и сутки с явным делением на 24; события после решения — пакетное проставление (медиана хвоста 2 события, p95 0 ч).")
