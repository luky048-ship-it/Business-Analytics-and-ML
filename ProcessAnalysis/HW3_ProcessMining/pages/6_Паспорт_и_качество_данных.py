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
    "6. Паспорт датасета и качество данных",
    "Входной контракт events.parquet, правая цензура (часы и сутки), структурные пропуски и защита от ложных трактовок",
)

m = ui.load_json("metrics.json")
qp = ui.load_parquet("quality.parquet")

ui.why_and_def(
    f"Входной журнал содержит {ui.fmt_int(m['n_events'])} событий по {ui.fmt_int(m['n_cases'])} заявкам. "
    "Здесь объясняются случаи, по которым к концу наблюдения не появилось итоговое решение.",
    "**Цензурированная заявка** — не отменённая заявка, а незавершённая к концу наблюдения: в журнале нет одобрения, "
    "отмены или отказа. Её фактическое время до решения неизвестно, поэтому такие заявки не включаются в расчёт времени до решения; "
    "мы показываем отдельно, сколько времени они наблюдались в журнале.",
)

# ---- Section 1: Dataset Passport & 3 Layers ----
st.subheader("1. Что содержится в журнале заявок")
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
        title="Какие типы записей входят в журнал",
        yaxis_title="Доля событий журнала, %",
        yaxis_range=[0, 78],
    )
    st.plotly_chart(_dash_fix(fig_lay), width="stretch")

with l_col2:
    st.markdown("#### Что важно знать о данных")
    with st.expander("Методическая справка: как журнал превращается в показатели"):
        st.markdown(
            f"- В журнале **{ui.fmt_int(m['origin_workflow_events'])} записей о работе сотрудников** объединены в "
            f"**{ui.fmt_int(m['n_instances'])} рабочих заданий**. Маркеры заявки и предложения показывают смену статуса, "
            "но сами по себе не являются рабочим заданием.\n"
            f"- Суммы и результат предложения записаны в строке его создания: это **{ui.fmt_int(m['n_offers'])} строк**. "
            "Пустые поля у остальных событий ожидаемы: к ним эти сведения не относятся.\n"
            f"- После решения встречаются дополнительные технические записи закрытия: в **{m['tail_cases_share'] * 100:.2f}%** заявок, "
            f"медианно **{m['tail_events_p50']:.0f} записи**. Они обычно появляются сразу; p95 задержки составляет "
            f"**{m['tail_duration_p95_h']:.1f} часа**. Эти записи не меняют исход или время до решения."
        )

st.divider()

# ---- Section 2: Censorship in Hours & Days ----
st.subheader(
    f"2. Заявки без итогового решения к концу наблюдения ({m['censored']} случаев)"
)
st.caption(
    "В анализе такие заявки называют цензурированными: мы знаем, сколько они уже длились к концу журнала, "
    "но не знаем, чем и когда они завершились. Поэтому их длительность — нижняя граница, а не полное время обработки."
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
        title="Контроль размерности:<br>подмножество цензуры (97.8 сут) ≤ максимума лога (286.1 сут)",
        xaxis_title="Длительность, суток",
        xaxis_range=[0, (m["lead_total_max_h"] / 24.0) * 1.28],
    )
    fig_c.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_c), width="stretch")

st.divider()

# ---- Section 3: Full Data Quality Audit Table ----
st.subheader("3. Проверки данных и важные оговорки")
st.caption(
    "Ниже собраны особенности журнала, которые могут повлиять на интерпретацию результатов. "
    "Статус «особенность» не обязательно означает ошибку: рядом указано, как она учтена."
)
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
