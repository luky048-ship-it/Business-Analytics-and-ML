"""6. Паспорт и качество данных: контракт bronze, цензура в часах и сутках, ловушки схемы и правила исключений."""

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

ui.setup_page(
    "6. Паспорт датасета и качество данных",
    "Входной контракт events.parquet, правая цензура (часы и сутки), структурные пропуски и защита от ложных трактовок",
)

m = ui.load_json("metrics.json")
qp = ui.load_parquet("quality.parquet")

ui.why_and_def(
    "Любое управленческое решение обесценивается, если числа искажены цензурой, дублями или неверным чтением типов данных. "
    "Раздел фиксирует гигиену данных для всех расчётов дашборда.",
    "Входной слой bronze (artifacts/events.parquet) проверяется 14 жёсткими assert-условиями при каждом запуске пайплайна. "
    "Цензурированный кейс — заявка без события из terminal_states (A_Pending, A_Cancelled, A_Denied).",
)

# ---- Section 1: Dataset Passport & 3 Layers ----
st.subheader("1. Паспорт входного журнала и трёхслойная архитектура лога")
p1, p2, p3, p4 = st.columns(4)
p1.metric(
    "Объём журнала",
    f"{ui.fmt_int(m['n_events'])} событий",
    f"{m['n_columns']} колонок · UTC → Europe/Amsterdam",
    delta_color="off",
)
p2.metric(
    "Уникальных заявок",
    ui.fmt_int(m["n_cases"]),
    f"нецензурировано: {ui.fmt_int(m['noncensored'])} ({100 - m['censored_share'] * 100:.2f}%)",
    delta_color="off",
)
p3.metric(
    "Активностей / Ресурсов",
    f"{m['n_activities']} / {m['n_resources']}",
    f"людей: {m['human_resources_n']} + система User_1",
    delta_color="off",
)
p4.metric(
    "Создано офферов",
    ui.fmt_int(m["n_offers"]),
    f"макс. {m['max_offers_per_case']} офферов на кейс",
    delta_color="off",
)

l_col1, l_col2 = st.columns([1.05, 1.25], gap="large")
with l_col1:
    layers_df = pd.DataFrame(
        [
            {
                "Слой (EventOrigin)": "Workflow (рабочие задачи)",
                "Событий": m["origin_workflow_events"],
                "Доля, %": round(m["origin_workflow_share"] * 100, 2),
            },
            {
                "Слой (EventOrigin)": "Application (маркеры заявки)",
                "Событий": m["origin_application_events"],
                "Доля, %": round(m["origin_application_share"] * 100, 2),
            },
            {
                "Слой (EventOrigin)": "Offer (маркеры оффера)",
                "Событий": m["origin_offer_events"],
                "Доля, %": round(m["origin_offer_share"] * 100, 2),
            },
        ]
    )
    fig_lay = go.Figure(
        go.Bar(
            x=layers_df["Слой (EventOrigin)"],
            y=layers_df["Доля, %"],
            marker_color=[ui.PALETTE["amber"], ui.PALETTE["blue"], ui.PALETTE["teal"]],
            text=[
                f"{r['Доля, %']:.1f}% ({ui.fmt_int(r['Событий'])})"
                for _, r in layers_df.iterrows()
            ],
            textposition="outside",
        )
    )
    fig_lay = ui.style_fig(fig_lay, height=320, legend_top=False)
    fig_lay.update_layout(
        title="Три непересекающихся слоя событий журнала",
        yaxis_title="Доля событий журнала, %",
        yaxis_range=[0, 78],
    )
    st.plotly_chart(fig_lay, width="stretch")

with l_col2:
    st.markdown("#### Правила работы со слоями данных")
    st.markdown(
        f"- **Экземпляры задач (`instances.parquet`)** строятся **только** по слою `Workflow` ({ui.fmt_int(m['origin_workflow_events'])} событий → "
        f"{ui.fmt_int(m['n_instances'])} экземпляров по `schedule`). События `Application` и `Offer` — мгновенные статусные маркеры.\n"
        f"- **Атрибуты оффера** (`OfferedAmount`, `Selected`, `Accepted`, `CreditScore` и др.) заполнены ровно на "
        f"**{ui.fmt_int(m['n_offers'])}** строках `O_Create Offer` (3.58% журнала) — остальные 96.4% пустых ячеек являются нормой схемы, а не дефектом.\n"
        f"- **Хвост после решения:** в **{m['tail_cases_share'] * 100:.2f}%** кейсов после первого терминального события записаны закрывающие маркеры "
        f"(медиана **{m['tail_events_p50']:.0f}** события, всего {ui.fmt_int(m['tail_events_n'])} строк), но **p95 длительности этого хвоста = {m['tail_duration_p95_h']:.1f} ч** "
        f"(дольше 24 ч только у **{m['tail_gt24h_cases']}** заявок) — решение записывается одним транзакционным пакетом."
    )

st.divider()

# ---- Section 2: Censorship in Hours & Days ----
st.subheader(
    f"2. Правая цензура: {m['censored']} незавершённых заявок ({m['censored_share'] * 100:.2f}% пула) — сверка часов и суток"
)
c_col1, c_col2 = st.columns([1.1, 1.1], gap="large")

with c_col1:
    cens_df = pd.DataFrame(
        [
            {
                "Метрика": "Минимум цензурированных",
                "Часы": round(m["censored_min_h"], 1),
                "Сутки (часы / 24)": round(m["censored_min_h"] / 24.0, 1),
            },
            {
                "Метрика": "Медиана цензурированных (p50)",
                "Часы": round(m["censored_p50_h"], 1),
                "Сутки (часы / 24)": round(m["censored_p50_h"] / 24.0, 1),
            },
            {
                "Метрика": "90-й перцентиль цензурированных (p90)",
                "Часы": round(m["censored_p90_h"], 1),
                "Сутки (часы / 24)": round(m["censored_p90_h"] / 24.0, 1),
            },
            {
                "Метрика": "Максимум цензурированных",
                "Часы": round(m["censored_max_h"], 1),
                "Сутки (часы / 24)": round(m["censored_max_h"] / 24.0, 1),
            },
            {
                "Метрика": "Контроль: максимум по всему логу",
                "Часы": round(m["lead_total_max_h"], 1),
                "Сутки (часы / 24)": round(m["lead_total_max_h"] / 24.0, 1),
            },
        ]
    )
    st.dataframe(cens_df, width="stretch", hide_index=True)

with c_col2:
    fig_c = go.Figure(
        go.Bar(
            y=cens_df["Метрика"],
            x=cens_df["Сутки (часы / 24)"],
            orientation="h",
            marker_color=[
                ui.PALETTE["sky"],
                ui.PALETTE["blue"],
                ui.PALETTE["amber"],
                ui.PALETTE["red"],
                ui.PALETTE["navy"],
            ],
            text=[
                f"{r['Сутки (часы / 24)']:.1f} сут ({r['Часы']:.0f} ч)"
                for _, r in cens_df.iterrows()
            ],
            textposition="outside",
        )
    )
    fig_c = ui.style_fig(
        fig_c,
        height=300,
        margin={"l": 10, "r": 120, "t": 46, "b": 28},
        legend_top=False,
    )
    fig_c.update_layout(
        title="Контроль размерности: подмножество цензуры (97.8 сут) ≤ максимума лога (286.1 сут)",
        xaxis_title="Длительность, суток",
        xaxis_range=[0, (m["lead_total_max_h"] / 24.0) * 1.28],
    )
    fig_c.update_yaxes(autorange="reversed")
    st.plotly_chart(fig_c, width="stretch")

st.divider()

# ---- Section 3: Full Data Quality Audit Table ----
st.subheader("3. Реестр проверок качества данных и методологических исключений")
qp_disp = qp[["category", "title", "status", "note", "impact_ru"]].rename(
    columns={
        "category": "Категория",
        "title": "Проверка / особенность журнала",
        "status": "Статус",
        "note": "Фактическое значение",
        "impact_ru": "Как обработано в пайплайне",
    }
)
st.dataframe(qp_disp, width="stretch", hide_index=True)

ui.caveat(
    "Исправление критической ошибки размерности: в раннем черновике EDA вывод `dur_h.describe()` для 98 безрешённых заявок "
    f"был посчитан в часах (**p50 = {m['censored_p50_h']:.1f} ч**, **max = {m['censored_max_h']:.1f} ч**), но ошибочно подписан сутками "
    f"(648 суток превысило бы физическую длину всего лога **{m['lead_total_max_h'] / 24:.1f} сут**). В пайплайне и обновлённом отчёте "
    "единицы строго разделены с явным делением на 24."
)
