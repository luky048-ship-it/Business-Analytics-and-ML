"""3. Call cycle and cancels. Reads only gold."""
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


st.title("3. Цикл обзвона и отмены")
st.caption("Почему эта метрика: решение — менять ли политику контакта после оффера. Клетки потерь: Waiting, Inventory.")
m = load_json("metrics.json")
cc = load_parquet("call_cycle.parquet")
tr = load_parquet("transitions.parquet")
sample = load_parquet("case_sample.parquet")

st.subheader("Воронка исходов")
st.table(pd.DataFrame([
    {"исход": "A_Pending", "n": m["outcome_A_Pending"], "доля": round(m["outcome_pending_share"], 4)},
    {"исход": "A_Cancelled", "n": m["outcome_A_Cancelled"], "доля": round(m["outcome_cancelled_share"], 4)},
    {"исход": "A_Denied", "n": m["outcome_A_Denied"], "доля": round(m["outcome_denied_share"], 4)},
    {"исход": "без решения (цензура)", "n": m["censored"], "доля": round(m["censored_share"], 4)},
]))
st.subheader("Follow-up после оффера: таймер +4 дня, а не SLA")
fu = cc[cc["aspect"] == "followup"]
fig = px.bar(fu, x="bucket", y="share", title=f"on-rule {m['followup_on_rule_share']*100:.1f}%, p50 {m['followup_p50_h']:.1f} ч")
st.plotly_chart(fig, use_container_width=True)
st.table(fu.round(4))
st.caption("Оговорка: initial start автоматический (99.6% в пределах 1 с после O_Sent); человеческий — первый resume. 6 220 кейсов без follow-up — отдельная корзина, не нарушение.")
st.subheader("Отмены: строгий переход vs фон")
st.write(
    f"Строгий W_Call after offers → A_Cancelled: {m['cancel_after_call_cases']:,} кейсов, "
    f"{m['cancel_after_call_share']*100:.2f}% отмен, медиана последнего интервала "
    f"{m['cancel_after_call_median_h']:.1f} ч. Широкий фон: {m['cancel_with_any_call_share']*100:.2f}% "
    "(W_Call в 99.5% кейсов — справочно, не цель). Sojourn per-case "
    f"{m['sojourn_case_call_after_p50_h']:.1f} ч vs per-instance {m['sojourn_instance_call_after_p50_h']:.1f} ч — разные подвыборки, напрямую не сравнивать."
)
ci = cc[cc["aspect"] == "cancel_last_interval"]
fig2 = px.bar(ci, x="bucket", y="share", title="Последний интервал перед отменой")
st.plotly_chart(fig2, use_container_width=True)
st.table(ci.round(4))
st.subheader("Матрица переходных времён (топ переходов к отмене)")
sub = tr[tr["activity_to"] == "A_Cancelled"].head(10)
st.table(sub.round(4))
st.caption("Оговорка: медиана 640.9 ч — последний интервал перед отменой, не «время в цикле обзвона».")
st.subheader("Таймлайн одного кейса (сэмпл 400)")
cid = st.selectbox("case_id", sorted(sample["case_id"].unique())[:50])
one = sample[sample["case_id"] == cid].sort_values("ts")
fig3 = px.scatter(one, x="ts", y="activity", color="lifecycle", hover_data=["resource"])
st.plotly_chart(fig3, use_container_width=True)
st.table(one.head(30))
