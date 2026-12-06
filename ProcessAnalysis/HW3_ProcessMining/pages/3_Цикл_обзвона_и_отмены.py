"""3. Цикл обзвона и отмены: воронка, таймер follow-up, sojourn vs активная работа, матрица переходов и таймлайн кейса."""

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
    "3. Цикл обзвона и отмены",
    "Диагностика этапа после выставления оффера: воронка, таймер +4 дня, молчание перед отменой, матрица переходов и разбор отдельных заявок",
)

m = ui.load_json("metrics.json")
cc = ui.load_parquet("call_cycle.parquet")
tr = ui.load_parquet("transitions.parquet")
rw = ui.load_parquet("rework.parquet")
sample = ui.load_parquet("case_sample.parquet")

ui.why_and_def(
    "**Что узнаем:** что происходит после предложения банка — когда связываются с клиентом повторно и как часто заявка затем отменяется.",
    "**Как читать:** первое событие звонка обычно запускается автоматически вместе с отправкой предложения. "
    "Повторным контактом считаем следующий звонок. «Отмена после звонка» означает, что последняя запись перед отменой — звонок; "
    "это связь в журнале, а не доказательство, что звонок вызвал отмену.",
)

# ---- Section 1: Process Funnel & Outcomes ----
st.subheader("1. Воронка прохождения заявки и терминальные исходы")
f_col1, f_col2 = st.columns([1.15, 1.0], gap="large")

with f_col1:
    funnel_stages = pd.DataFrame(
        [
            {
                "Этап": "1. Заявка создана (A_Create Application)",
                "Кейсов": m["n_cases"],
            },
            {
                "Этап": "2. Принята в обработку (A_Accepted — не решение)",
                "Кейсов": m["a_accepted_cases"],
            },
            {"Этап": "3. Оффер отправлен клиенту (O_Sent*)", "Кейсов": m["sent_cases"]},
            {
                "Этап": "4. Открыт цикл обзвона (W_Call after offers)",
                "Кейсов": m["sojourn_case_call_after_n"],
            },
            {
                "Этап": "5а. Подписан клиентом (Selected == True)",
                "Кейсов": int(round(m["selected_conversion"] * m["n_cases"])),
            },
            {
                "Этап": "5б. Выдача / исполнение (A_Pending)",
                "Кейсов": m["outcome_A_Pending"],
            },
        ]
    )
    fig_fun = go.Figure(
        go.Funnel(
            y=funnel_stages["Этап"],
            x=funnel_stages["Кейсов"],
            textinfo="value+percent initial",
            marker={
                "color": [
                    ui.PALETTE["navy"],
                    ui.PALETTE["blue"],
                    ui.PALETTE["sky"],
                    ui.PALETTE["teal"],
                    "#16a34a",
                    ui.PALETTE["green"],
                ]
            },
        )
    )
    fig_fun = ui.style_fig(
        fig_fun,
        height=350,
        margin={"l": 10, "r": 20, "t": 44, "b": 20},
        legend_top=False,
    )
    fig_fun.update_layout(
        title="Воронка от создания заявки до подписания Selected<br>и A_Pending"
    )
    st.plotly_chart(_dash_fix(fig_fun), width="stretch")

with f_col2:
    out_df = cc[cc["aspect"] == "outcomes"][["label", "n", "share", "median_h"]].copy()
    out_df["Доля кейсов"] = (out_df["share"] * 100.0).map(lambda x: f"{x:.2f}%")
    out_df["Медиана длительности, сут"] = (out_df["median_h"] / 24.0).round(2)
    out_df["Медиана длительности, ч"] = out_df["median_h"].round(1)
    st.markdown("#### Распределение исходов всех заявок")
    st.dataframe(
        out_df[
            [
                "label",
                "n",
                "Доля кейсов",
                "Медиана длительности, сут",
                "Медиана длительности, ч",
            ]
        ].rename(columns={"label": "Исход заявки", "n": "Кейсов"}),
        width="stretch",
        hide_index=True,
    )
    st.caption(
        f"Отменённые заявки (`A_Cancelled`: **{ui.fmt_int(m['outcome_A_Cancelled'])}**, "
        f"**{m['outcome_cancelled_share'] * 100:.2f}%** потока) живут медианно **{out_df.loc[out_df['n'] == m['outcome_A_Cancelled'], 'Медиана длительности, сут'].iloc[0]:.1f} сут** — "
        "вдвое дольше одобренных и отклонённых банком."
    )

st.divider()

# ---- Section 2: Follow-up Timer (+4 days) & No-followup Basket ----
st.subheader("2. Когда происходит повторный звонок после предложения банка")
st.caption(
    "По журналу видно, что повторный звонок чаще всего приходится примерно на четвёртый день. "
    "Это описание наблюдаемого расписания, а не согласованный норматив времени ответа."
)
fu = cc[cc["aspect"] == "followup"].copy()
nofu = cc[cc["aspect"] == "no_followup_outcomes"].copy()

t_col1, t_col2 = st.columns([1.25, 1.0], gap="large")
with t_col1:
    fig_fu = go.Figure(
        go.Bar(
            y=fu["label"],
            x=fu["share"] * 100.0,
            orientation="h",
            marker_color=[
                ui.PALETTE["blue"],
                ui.PALETTE["teal"],
                ui.PALETTE["amber"],
                ui.PALETTE["amber"],
                ui.PALETTE["red"],
                ui.PALETTE["slate"],
            ],
            text=[
                f"{r.share * 100:.1f}% ({ui.fmt_int(r.n)})"
                + (f" · p50 {r.median_h:.1f} ч" if r.median_h > 0 else "")
                for r in fu.itertuples()
            ],
            textposition="outside",
        )
    )
    fig_fu = ui.style_fig(
        fig_fu,
        height=390,
        margin={"l": 10, "r": 125, "t": 50, "b": 28},
        legend_top=False,
    )
    fig_fu.update_layout(
        title=(
            f"Из заявок с отправленным предложением повторный звонок есть в {ui.fmt_int(m['followup_n'])} случаях;<br>"
            f"на четвёртый день он приходится в {m['followup_on_rule_share'] * 100:.1f}% этих случаев"
        ),
        xaxis_title="Доля от кейсов с отправленным оффером, %",
        xaxis_range=[0, fu["share"].max() * 138.0],
    )
    fig_fu.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_fu), width="stretch")

with t_col2:
    st.markdown(
        f"#### Разбор корзины «без повторного звонка» ({ui.fmt_int(m['no_followup_cases'])} кейсов)"
    )
    nofu_disp = nofu[["label", "n", "share", "median_h"]].copy()
    nofu_disp["Доля корзины"] = (nofu_disp["share"] * 100.0).map(lambda x: f"{x:.2f}%")
    nofu_disp["p50 жизни, сут"] = (nofu_disp["median_h"] / 24.0).round(1)
    st.dataframe(
        nofu_disp[["label", "n", "Доля корзины", "p50 жизни, сут"]].rename(
            columns={"label": "Чем завершились без follow-up", "n": "Кейсов"}
        ),
        width="stretch",
        hide_index=True,
    )
    st.caption(
        f"**Почему их нельзя считать нарушением SLA:** почти 60% этих {ui.fmt_int(m['no_followup_cases'])} заявок "
        "успешно завершились выдачей `A_Pending` — клиент вернул подписанный оффер раньше срабатывания таймера звонка. "
        f"А первичный `start` задачи обзвона в **{m['call_after_initial_start_auto_share'] * 100:.2f}%** случаев "
        "запускается автоматически за ≤1 секунду вместе с `O_Sent*`."
    )

st.divider()

# ---- Section 3: Sojourn vs Active Time & Last Interval before Cancel ----
st.subheader("3. Сколько времени занимает работа над звонками и сколько заявка ждёт")
s_col1, s_col2 = st.columns([1.1, 1.1], gap="large")

with s_col1:
    w_ca_row = rw[rw["activity"] == "W_Call after offers"].iloc[0]
    compare_bars = pd.DataFrame(
        [
            {
                "Мера (W_Call after offers)": f"[Экз., n={ui.fmt_int(w_ca_row['n_instances'])}] Активная работа (p50 = {m['call_after_active_p50_min']:.1f} мин)",
                "Часы": m["call_after_active_p50_min"] / 60.0,
                "Цвет": ui.PALETTE["green"],
            },
            {
                "Мера (W_Call after offers)": f"[Экз., n={ui.fmt_int(w_ca_row['n_instances'])}] Span экземпляра",
                "Часы": m["sojourn_instance_call_after_p50_h"],
                "Цвет": ui.PALETTE["sky"],
            },
            {
                "Мера (W_Call after offers)": f"[Заявки, n={ui.fmt_int(m['sojourn_case_call_after_n'])}] Sojourn W_Call after offers",
                "Часы": m["sojourn_case_call_after_p50_h"],
                "Цвет": ui.PALETTE["blue"],
            },
            {
                "Мера (W_Call after offers)": f"[Отмены, n={ui.fmt_int(m['cancel_after_call_cases'])}] Полный sojourn W_Call after offers",
                "Часы": m["sojourn_cancelled_after_call_p50_h"],
                "Цвет": ui.PALETTE["red"],
            },
            {
                "Мера (W_Call after offers)": f"[Отмены, n={ui.fmt_int(m['cancel_after_call_cases'])}] из него: тишина перед A_Cancelled",
                "Часы": m["cancel_after_call_median_h"],
                "Цвет": ui.PALETTE["amber"],
            },
        ]
    )
    fig_soj = go.Figure(
        go.Bar(
            y=compare_bars["Мера (W_Call after offers)"],
            x=compare_bars["Часы"],
            orientation="h",
            marker_color=compare_bars["Цвет"],
            text=[
                f"{v:.1f} ч ({v / 24:.1f} сут)" if v >= 1 else f"{v * 60:.1f} мин"
                for v in compare_bars["Часы"]
            ],
            textposition="outside",
        )
    )
    fig_soj = ui.style_fig(
        fig_soj,
        height=360,
        margin={"l": 10, "r": 135, "t": 50, "b": 28},
        legend_top=False,
    )
    fig_soj.update_layout(
        title="Сопоставление выборок: минуты разговора против недель ожидания",
        xaxis_title="Медиана времени, часов",
        xaxis_range=[0, compare_bars["Часы"].max() * 1.45],
    )
    fig_soj.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_soj), width="stretch")

with s_col2:
    ci = cc[cc["aspect"] == "cancel_last_interval"].copy()
    fig_ci = go.Figure(
        go.Bar(
            x=ci["label"],
            y=ci["share"] * 100.0,
            marker_color=[
                ui.PALETTE["sky"],
                ui.PALETTE["teal"],
                ui.PALETTE["amber"],
                ui.PALETTE["red"],
            ],
            text=[
                f"{r.share * 100:.1f}%<br>({ui.fmt_int(r.n)})" for r in ci.itertuples()
            ],
            textposition="outside",
        )
    )
    fig_ci = ui.style_fig(fig_ci, height=360, legend_top=False)
    fig_ci.update_layout(
        title="Длительность финальной паузы от последнего звонка до A_Cancelled",
        yaxis_title="Доля отмен с обзвоном, %",
        yaxis_range=[0, ci["share"].max() * 126.0],
    )
    st.plotly_chart(_dash_fix(fig_ci), width="stretch")

st.caption(
    f"**Как читать:** активная работа — время, когда сотрудник действительно выполнял задание; длительность задания включает паузы; "
    f"время в заявке показывает весь период от первого до последнего события звонка. У отменённых заявок полная длительность звонкового этапа — "
    f"{m['sojourn_cancelled_after_call_p50_h'] / 24:.1f} суток, из них {m['cancel_after_call_median_h'] / 24:.1f} суток — тишина перед отменой. "
    "Сравнение с другими строками нужно делать осторожно: часть показателей рассчитана на разных группах заявок."
)

st.divider()

# ---- Section 4: Transition Time Matrix (Heatmap) ----
st.subheader("4. Сколько обычно проходит времени между шагами заявки")
top_acts = (
    tr.groupby("activity_from")["n"]
    .sum()
    .sort_values(ascending=False)
    .head(12)
    .index.tolist()
)
sub_mat = tr[
    tr["activity_from"].isin(top_acts)
    & tr["activity_to"].isin(top_acts)
    & (tr["n"] >= 30)
]
piv = sub_mat.pivot(
    index="activity_from", columns="activity_to", values="median_h"
).reindex(index=top_acts, columns=top_acts)
piv_n = (
    sub_mat.pivot(index="activity_from", columns="activity_to", values="n")
    .reindex(index=top_acts, columns=top_acts)
    .fillna(0)
)

m_col1, m_col2 = st.columns([1.25, 1.0], gap="large")
with m_col1:
    fig_hm = go.Figure(
        go.Heatmap(
            z=piv.to_numpy(),
            x=top_acts,
            y=top_acts,
            colorscale="YlOrRd",
            colorbar={"title": "p50, ч"},
            customdata=piv_n.to_numpy(),
            hovertemplate="<b>%{y} → %{x}</b><br>Медиана: %{z:.2f} ч<br>Наблюдений: %{customdata:,.0f}<extra></extra>",
        )
    )
    fig_hm = ui.style_fig(
        fig_hm,
        height=460,
        margin={"l": 10, "r": 10, "t": 46, "b": 90},
        legend_top=False,
    )
    fig_hm.update_layout(
        title="Сколько проходит между частыми шагами заявки (малые группы скрыты)"
    )
    fig_hm.update_xaxes(tickangle=-35)
    fig_hm.update_yaxes(autorange="reversed")
    st.plotly_chart(_dash_fix(fig_hm), width="stretch")

with m_col2:
    st.markdown("#### Прямые переходы в отмену `A_Cancelled`")
    to_canc = (
        tr[tr["activity_to"] == "A_Cancelled"]
        .sort_values("n_cases", ascending=False)
        .head(10)
        .copy()
    )
    to_canc["Доля от всех отмен"] = (
        to_canc["n_cases"] / m["outcome_A_Cancelled"] * 100.0
    ).map(lambda x: f"{x:.2f}%")
    to_canc["Медиана, ч"] = to_canc["median_h"].round(2)
    to_canc["Медиана, сут"] = (to_canc["median_h"] / 24.0).round(2)
    st.dataframe(
        to_canc[
            [
                "activity_from",
                "n_cases",
                "Доля от всех отмен",
                "Медиана, ч",
                "Медиана, сут",
            ]
        ].rename(
            columns={"activity_from": "Предшествующее событие", "n_cases": "Кейсов"}
        ),
        width="stretch",
        hide_index=True,
    )

st.divider()

# ---- Section 5: Single Case Timeline ----
st.subheader(
    f"5. Посмотреть историю отдельной заявки (случайная выборка и 5 показательных примеров)"
)
st.caption(
    "Выберите пример из списка. По горизонтали — время от первого события заявки; каждая точка — запись в журнале. "
    "Цвет показывает тип записи: заявка, рабочее задание или предложение. Наведите курсор, чтобы увидеть точное время и исполнителя."
)
case_summary = (
    sample.groupby("case_id", sort=False)
    .agg(
        tag=("showcase_tag", "first"),
        outcome=("outcome", "first"),
        lead_h=("lead_total_h", "first"),
        n_offers=("n_offers", "first"),
        n_events=("ts", "size"),
    )
    .reset_index()
)
# Put the 5 showcase cases first for instant access
case_summary["is_showcase"] = case_summary["tag"].ne("")
case_summary = case_summary.sort_values(
    ["is_showcase", "case_id"], ascending=[False, True]
).reset_index(drop=True)

label_map = {
    r.case_id: (
        f"★ [{r.tag}] {r.case_id} — {r.outcome}, {r.lead_h / 24:.1f} сут, офферов: {int(r.n_offers)}, событий: {int(r.n_events)}"
        if r.tag
        else f"{r.case_id} — {r.outcome}, {r.lead_h / 24:.1f} сут, офферов: {int(r.n_offers)}, событий: {int(r.n_events)}"
    )
    for r in case_summary.itertuples()
}

selected_cid = st.selectbox(
    "Выберите заявку для примера:",
    options=case_summary["case_id"].tolist(),
    format_func=lambda cid: label_map[cid],
)

one = sample[sample["case_id"] == selected_cid].sort_values("ts").copy()
t0_case = one["ts"].min()
one["rel_h"] = (one["ts"] - t0_case).dt.total_seconds() / 3600.0
one["rel_d"] = one["rel_h"] / 24.0

mc1, mc2, mc3, mc4 = st.columns(4)
mc1.metric("Исход заявки", str(one["outcome"].iloc[0]))
mc2.metric(
    "Длительность кейса",
    f"{one['lead_total_h'].iloc[0] / 24:.2f} сут",
    f"{one['lead_total_h'].iloc[0]:.2f} ч",
    delta_color="off",
)
mc3.metric("Событий в кейсе", f"{len(one)}")
mc4.metric("Создано офферов", f"{int(one['n_offers'].iloc[0])}")

origin_colors = {
    "Application": ui.PALETTE["blue"],
    "Workflow": ui.PALETTE["amber"],
    "Offer": ui.PALETTE["teal"],
}
fig_tl = go.Figure()
for orig_name, sub_o in one.groupby("origin", sort=False):
    fig_tl.add_trace(
        go.Scatter(
            x=sub_o["rel_d"],
            y=sub_o["activity"],
            mode="markers",
            name=f"Слой {orig_name}",
            marker={
                "size": 10,
                "color": origin_colors.get(orig_name, ui.PALETTE["slate"]),
                "line": {"width": 1, "color": "#ffffff"},
            },
            customdata=sub_o[["ts", "lifecycle", "resource"]].astype(str).to_numpy(),
            hovertemplate=(
                "<b>%{y}</b><br>От старта: %{x:.2f} сут<br>"
                "Метка UTC: %{customdata[0]}<br>"
                "Lifecycle: %{customdata[1]} · Ресурс: %{customdata[2]}<extra></extra>"
            ),
        )
    )
fig_tl = ui.style_fig(fig_tl, height=390)
fig_tl.update_layout(
    title=f"Хронология событий заявки {selected_cid} (сут от создания заявки)",
    xaxis_title="Суток от первого события кейса",
    yaxis_title="Активность",
)
fig_tl.update_yaxes(autorange="reversed")
st.plotly_chart(_dash_fix(fig_tl), width="stretch")

with st.expander(f"Таблица событий заявки {selected_cid} ({len(one)} строк)"):
    one_disp = one[
        [
            "ts",
            "rel_h",
            "origin",
            "activity",
            "lifecycle",
            "resource",
            "Selected",
            "Accepted",
        ]
    ].copy()
    one_disp["rel_h"] = one_disp["rel_h"].round(3)
    st.dataframe(one_disp, width="stretch", hide_index=True)
