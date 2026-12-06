"""05_export_html: standalone report/index.html from gold only.

Inlines plotly.js exactly once so the report opens directly from disk without a server.
"""

from __future__ import annotations

import html as html_lib
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
from plotly.offline import get_plotlyjs

BASE = Path(__file__).resolve().parents[1]
if str(BASE) not in sys.path:
    sys.path.insert(0, str(BASE))

import ui  # noqa: E402

GOLD = BASE / "artifacts" / "gold"
REPORT = BASE / "report"


def load_json(name: str) -> dict:
    with open(GOLD / name, encoding="utf-8") as fh:
        return json.load(fh)


def fig_div(fig: go.Figure) -> str:
    return fig.to_html(
        include_plotlyjs=False,
        full_html=False,
        config={"displayModeBar": False, "responsive": True},
        default_width="100%",
    )


def df_html(df: pd.DataFrame) -> str:
    return df.to_html(index=False, classes="data-table", border=0)


def esc(text: str) -> str:
    return html_lib.escape(str(text))


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    m = load_json("metrics.json")
    k = load_json("kpi.json")
    d = load_json("decision.json")

    ts = pd.read_parquet(GOLD / "time_split.parquet")
    nw = pd.read_parquet(GOLD / "nonwork.parquet")
    cc = pd.read_parquet(GOLD / "call_cycle.parquet")
    tr = pd.read_parquet(GOLD / "transitions.parquet")
    vv = pd.read_parquet(GOLD / "variants.parquet")
    de = pd.read_parquet(GOLD / "dfg_edges.parquet")
    rw = pd.read_parquet(GOLD / "rework.parquet")
    osum = pd.read_parquet(GOLD / "offers_summary.parquet")
    rp = pd.read_parquet(GOLD / "resources.parquet")
    ho = pd.read_parquet(GOLD / "handover.parquet")
    qp = pd.read_parquet(GOLD / "quality.parquet")
    wm = pd.read_parquet(GOLD / "waste_map.parquet")

    plotlyjs = get_plotlyjs()
    sc1 = d["scenario_early_close"]
    sc2 = d["scenario_early_contact"]

    # ---- Build figures ----
    # 1. Scenario quantiles
    q_df = pd.DataFrame(
        [
            {
                "q": "p50 (медиана)",
                "fact": m["lead_decision_p50_h"] / 24,
                "rule": sc1["new_lead_p50_h"] / 24,
            },
            {
                "q": "p75",
                "fact": m["lead_decision_p75_h"] / 24,
                "rule": sc1["new_lead_p75_h"] / 24,
            },
            {
                "q": "p90",
                "fact": m["lead_decision_p90_h"] / 24,
                "rule": sc1["new_lead_p90_h"] / 24,
            },
            {
                "q": "p95",
                "fact": m["lead_decision_p95_h"] / 24,
                "rule": sc1["new_lead_p95_h"] / 24,
            },
        ]
    )
    fig_scen = go.Figure(
        [
            go.Bar(
                name="Факт журнала",
                x=q_df["q"],
                y=q_df["fact"],
                marker_color=ui.PALETTE["slate"],
            ),
            go.Bar(
                name=f"Учётное закрытие ≥{sc1['threshold_d']:.0f} сут тишины",
                x=q_df["q"],
                y=q_df["rule"],
                marker_color=ui.PALETTE["blue"],
            ),
        ]
    )
    fig_scen = ui.style_fig(fig_scen, height=340)
    fig_scen.update_layout(
        barmode="group",
        title="Квантили lead_decision (сут): медиана неизменна, сжимается правый хвост",
        yaxis_title="Суток",
    )

    # 2. Time split + Nonwork
    fig_ts = go.Figure(
        [
            go.Bar(
                name="Доля в фонде часов, %",
                y=ts["label"],
                x=ts["share"] * 100.0,
                orientation="h",
                marker_color=ui.PALETTE["blue"],
            ),
            go.Bar(
                name="Медианная доля в кейсе, %",
                y=ts["label"],
                x=ts["case_median_share"] * 100.0,
                orientation="h",
                marker_color=ui.PALETTE["teal"],
            ),
        ]
    )
    fig_ts = ui.style_fig(fig_ts, height=360)
    fig_ts.update_layout(margin=dict(t=96), legend=dict(orientation="v", yanchor="bottom", y=1.0, xanchor="center", x=0.5))
    fig_ts.update_layout(
        barmode="group",
        title="Интервальная декомпозиция lead_decision",
        xaxis_title="Доля, %",
    )
    fig_ts.update_yaxes(autorange="reversed")

    fig_nw = go.Figure(
        go.Pie(
            labels=nw["label"],
            values=nw["hours"],
            hole=0.5,
            marker_colors=[ui.PALETTE["teal"], ui.PALETTE["slate"]],
        )
    )
    fig_nw = ui.style_fig(fig_nw, height=340)
    fig_nw.update_layout(margin=dict(t=96), legend=dict(orientation="v", yanchor="bottom", y=1.0, xanchor="center", x=0.5))
    fig_nw.update_layout(
        title=f"Нерабочее окно Пн–Пт 08–18: {m['nonwork_share'] * 100:.2f}% вне окна"
    )

    # 3. Call cycle + Heatmap
    fu = cc[cc["aspect"] == "followup"]
    fig_fu = go.Figure(
        go.Bar(
            y=fu["label"],
            x=fu["share"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["blue"],
        )
    )
    fig_fu = ui.style_fig(fig_fu, height=340, legend_top=False)
    fig_fu.update_layout(margin=dict(t=64))
    fig_fu.update_layout(
        title=f"Follow-up после оффера<br>({m['followup_on_rule_share'] * 100:.2f}% попаданий в таймер +4 дня)",
        xaxis_title="Доля от кейсов с O_Sent*, %",
    )
    fig_fu.update_yaxes(autorange="reversed")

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
    fig_hm = go.Figure(
        go.Heatmap(
            z=piv.to_numpy(),
            x=top_acts,
            y=top_acts,
            colorscale="YlOrRd",
            colorbar={"title": "p50, ч"},
        )
    )
    fig_hm = ui.style_fig(
        fig_hm,
        height=430,
        margin={"l": 10, "r": 10, "t": 72, "b": 85},
        legend_top=False,
    )
    fig_hm.update_layout(
        title="Матрица медианных времён переходов<br>(топ-12 активностей, n ≥ 30)"
    )
    fig_hm.update_xaxes(tickangle=-35)
    fig_hm.update_yaxes(autorange="reversed")

    # 4. Pareto + DFG + Multi-offer
    top_v = vv.head(500)
    fig_par = go.Figure(
        go.Scatter(
            x=top_v["rank"],
            y=top_v["cum_share"] * 100.0,
            mode="lines",
            line={"width": 3, "color": ui.PALETTE["blue"]},
        )
    )
    fig_par = ui.style_fig(fig_par, height=330, legend_top=False)
    fig_par.update_layout(margin=dict(t=64))
    fig_par.update_layout(
        title=f"Кривая Парето<br>({ui.fmt_int(m['n_variants'])} вариантов; топ-20 = {m['variants_top20_share'] * 100:.1f}%)",
        xaxis={"title": "Ранг варианта (лог-шкала)", "type": "log"},
        yaxis={"title": "Накопленная доля кейсов, %"},
    )

    fig_dfg = ui.build_dfg_figure(
        de[de["case_share"] >= 0.05],
        title="Трёхслойный граф переходов DFG (порог case_share ≥ 5%, самопереходы схлопнуты)",
    )

    fig_off = go.Figure(
        [
            go.Bar(
                name="Selected (конверсия), %",
                x=osum["label"],
                y=osum["selected_conversion"] * 100.0,
                marker_color=ui.PALETTE["green"],
            ),
            go.Bar(
                name="Accepted (справочно), %",
                x=osum["label"],
                y=osum["accepted_case_share"] * 100.0,
                marker_color=ui.PALETTE["slate"],
            ),
        ]
    )
    fig_off = ui.style_fig(fig_off, height=330)
    fig_off.update_layout(
        barmode="group",
        title="Конверсия заявки по числу офферов",
        yaxis_title="Доля кейсов, %",
    )

    # 5. Handover + Weekend specialists
    fig_ho = go.Figure(
        go.Bar(
            x=ho["label"],
            y=ho["handover_rate"] * 100.0,
            marker_color=[ui.PALETTE["red"], ui.PALETTE["slate"]],
        )
    )
    fig_ho = ui.style_fig(fig_ho, height=320, legend_top=False)
    fig_ho.update_layout(margin=dict(t=64, b=70))
    fig_ho.update_xaxes(tickangle=0, tickmode="array", tickvals=ho["label"],
        ticktext=["E1: по сегментам<br>(start/resume, без User_1)",
                  "Контрпример: наивно<br>по соседним событиям"])
    fig_ho.update_layout(
        title="Передача работы E1 по сегментам (72.6%)<br>vs наивный счёт по событиям (18.2%)",
        yaxis_title="%",
    )

    hum_rp = rp[~rp["is_system"]]
    top_we = (
        hum_rp[hum_rp["n_events"] >= 5000]
        .sort_values("weekend_share", ascending=False)
        .head(12)
    )
    fig_we = go.Figure(
        go.Bar(
            y=top_we["resource"],
            x=top_we["weekend_share"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["teal"],
        )
    )
    fig_we = ui.style_fig(fig_we, height=340, legend_top=False)
    fig_we.update_layout(margin=dict(t=64))
    fig_we.update_layout(
        title="Топ-12 сотрудников (≥5 000 соб.)<br>по доле работы в выходные Сб–Вс",
        xaxis_title="%",
    )
    fig_we.update_yaxes(autorange="reversed")

    # 7. TIMWOOD share metrics
    share_wm = wm[wm["is_share"]].sort_values("value", ascending=False)
    fig_wm = go.Figure(
        go.Bar(
            y=share_wm["waste_ru"],
            x=share_wm["value"] * 100.0,
            orientation="h",
            marker_color=ui.PALETTE["blue"],
        )
    )
    fig_wm = ui.style_fig(fig_wm, height=320, legend_top=False)
    fig_wm.update_layout(
        title="Долевые индикаторы карты потерь TIMWOOD (единая шкала %)",
        xaxis_title="%",
    )
    fig_wm.update_yaxes(autorange="reversed")

    # ---- Format display tables ----
    kpi_table = pd.DataFrame(
        [
            [
                k["lead_decision"]["title"],
                f"p50 = {k['lead_decision']['p50_h'] / 24:.2f} сут ({k['lead_decision']['p50_h']:.1f} ч); p95 = {k['lead_decision']['p95_h'] / 24:.2f} сут",
                f"p50 ≤ {k['lead_decision']['target']['p50_h'] / 24:.0f} сут (assumed)",
                k["lead_decision"]["action"],
            ],
            [
                k["flow_efficiency"]["title"],
                f"p50 = {k['flow_efficiency']['p50'] * 100:.3f}% (активная работа {k['flow_efficiency']['active_p50_min']:.1f} мин)",
                f"≥ {k['flow_efficiency']['target'] * 100:.2f}% (assumed)",
                k["flow_efficiency"]["action"],
            ],
            [
                k["wait_split"]["title"],
                f"Клиент ≥ {k['wait_split']['wait_client_call_share'] * 100:.2f}% пула; очередь экз. p50 = {k['wait_split']['queue_sum_median_h']:.2f} ч",
                f"Клиент ≤ {k['wait_split']['target']['wait_client_share'] * 100:.0f}% (assumed)",
                k["wait_split"]["action"],
            ],
            [
                k["selected_conversion"]["title"],
                f"{k['selected_conversion']['value'] * 100:.2f}% (Accepted справочно: {k['selected_conversion']['accepted_case_share'] * 100:.2f}%)",
                f"≥ {k['selected_conversion']['target'] * 100:.0f}% (assumed)",
                k["selected_conversion"]["action"],
            ],
            [
                k["cancel_after_call"]["title"],
                f"{k['cancel_after_call']['share'] * 100:.2f}% отмен ({ui.fmt_int(k['cancel_after_call']['cases'])}); тишина p50 = {k['cancel_after_call']['median_last_interval_h'] / 24:.1f} сут",
                f"Доля ≤ {k['cancel_after_call']['target']['share'] * 100:.0f}% (assumed)",
                k["cancel_after_call"]["action"],
            ],
        ],
        columns=[
            "KPI",
            "Фактическое значение",
            "Оценочный порог",
            "Действие при отклонении",
        ],
    )

    ts_disp = ts[
        ["label", "n", "gap_h", "share", "case_median_share", "nonwork_share"]
    ].copy()
    ts_disp["gap_h"] = ts_disp["gap_h"].round(1)
    for c_p in ["share", "case_median_share", "nonwork_share"]:
        ts_disp[c_p] = (ts_disp[c_p] * 100.0).map(lambda v: f"{v:.2f}%")
    ts_disp.columns = [
        "Класс интервала",
        "Интервалов",
        "Сумма часов",
        "Доля пула",
        "Медиана в кейсе",
        "Вне раб. окна",
    ]

    rw_disp = rw[
        [
            "activity",
            "n_events",
            "n_instances",
            "rework_rate",
            "ate_abort_rate",
            "withdraw_rate",
            "active_p50_min",
            "queue_p50_min",
        ]
    ].copy()
    for c_p in ["rework_rate", "ate_abort_rate", "withdraw_rate"]:
        rw_disp[c_p] = (rw_disp[c_p] * 100.0).map(lambda v: f"{v:.2f}%")
    rw_disp["active_p50_min"] = rw_disp["active_p50_min"].round(1)
    rw_disp["queue_p50_min"] = rw_disp["queue_p50_min"].round(1)
    rw_disp.columns = [
        "Активность Workflow",
        "Событий",
        "Экземпляров",
        "Переделка (2+)",
        "ate_abort",
        "withdraw",
        "Актив p50, мин",
        "Очередь p50, мин",
    ]

    qp_disp = qp[["category", "title", "status", "note", "impact_ru"]].rename(
        columns={
            "category": "Категория",
            "title": "Проверка",
            "status": "Статус",
            "note": "Факт",
            "impact_ru": "Обработка в пайплайне",
        }
    )
    wm_disp = wm[
        ["waste_ru", "formatted_value", "definition_ru", "page_ref", "limitation"]
    ].rename(
        columns={
            "waste_ru": "Потеря TIMWOOD",
            "formatted_value": "Значение",
            "definition_ru": "Определение",
            "page_ref": "Раздел",
            "limitation": "Ограничение",
        }
    )

    assumptions_li = "".join(f"<li>{esc(item)}</li>" for item in d["assumptions"])

    css = """
    * { box-sizing: border-box; }
    body {
        margin: 0; font-family: Inter, system-ui, -apple-system, sans-serif;
        background: #f8fafc; color: #0f172a; line-height: 1.55;
    }
    header {
        background: #0f2942; color: #f8fafc; padding: 2rem 2rem 1.5rem;
    }
    header .wrap, main .wrap { max-width: 1320px; margin: 0 auto; }
    header h1 { margin: 0 0 0.5rem; font-size: 1.75rem; }
    header p { margin: 0.25rem 0; color: #cbd5e1; font-size: 0.96rem; }
    nav.toc {
        position: sticky; top: 0; z-index: 20; background: #ffffff;
        border-bottom: 1px solid #e2e8f0; padding: 0.65rem 2rem;
    }
    nav.toc .wrap { max-width: 1320px; margin: 0 auto; display: flex; flex-wrap: wrap; gap: 0.9rem; }
    nav.toc a {
        color: #1d4ed8; text-decoration: none; font-size: 0.88rem; font-weight: 600;
    }
    nav.toc a:hover { text-decoration: underline; }
    main { padding: 1.5rem 2rem 3rem; }
    section.card {
        background: #ffffff; border: 1px solid #e2e8f0; border-radius: 12px;
        padding: 1.4rem 1.6rem; margin-bottom: 1.5rem;
        box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
    }
    h2 { margin-top: 0; color: #0f2942; font-size: 1.32rem; border-bottom: 1px solid #f1f5f9; padding-bottom: 0.45rem; }
    .grid-2 {
        display: grid;
        grid-template-columns: repeat(2, minmax(0, 1fr));
        gap: 1.2rem;
        align-items: start;
        overflow-wrap: anywhere;
    }
    .grid-2 > div { min-width: 0; }
    @media (max-width: 980px) {
        .grid-2 { grid-template-columns: 1fr; }
    }
    .grid-1 { display: grid; grid-template-columns: 1fr; gap: 1.2rem; }
    .callout {
        background: #eff6ff; border-left: 4px solid #1d4ed8; padding: 0.75rem 1rem;
        border-radius: 0 8px 8px 0; margin: 0.75rem 0; font-size: 0.92rem;
    }
    .caveat {
        background: #fffbeb; border-left: 4px solid #d97706; padding: 0.75rem 1rem;
        border-radius: 0 8px 8px 0; margin: 1.15rem 0 1.25rem 0; font-size: 0.88rem; color: #78350f;
    }
    table.data-table {
        width: 100%; border-collapse: collapse; margin: 0.75rem 0 1.15rem 0; font-size: 0.86rem;
    }
    table.data-table th {
        background: #f1f5f9; color: #334155; text-align: left; padding: 0.55rem 0.7rem;
        border-bottom: 2px solid #cbd5e1; overflow-wrap: anywhere;
    }
    table.data-table td {
        padding: 0.5rem 0.7rem; border-bottom: 1px solid #e2e8f0; vertical-align: top;
        overflow-wrap: anywhere;
    }
    """

    html = f"""<!doctype html>
<html lang="ru">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Диагностический отчёт: процесс кредитной заявки (BPI Challenge 2017)</title>
<style>{css}</style>
<script>{plotlyjs}</script>
</head>
<body>
<header>
  <div class="wrap">
    <h1>Кредитная заявка живёт ~19 суток при ~25 минутах работы: диагностический отчёт</h1>
    <p><b>Адресат:</b> {esc(d["addressee"])} · <b>Владелец решения:</b> {esc(d["owner"])}</p>
    <p>База: {ui.fmt_int(m["n_events"])} событий, {ui.fmt_int(m["n_cases"])} заявок, {ui.fmt_int(m["n_offers"])} офферов (BPI Challenge 2017, исторический закрытый журнал, статика из gold)</p>
  </div>
</header>
<nav class="toc">
  <div class="wrap">
    <a href="#s1">1. Протокол решения и 5 KPI</a>
    <a href="#s2">2. Куда уходит время</a>
    <a href="#s3">3. Цикл обзвона и отмены</a>
    <a href="#s4">4. Маршруты и повторы</a>
    <a href="#s5">5. Люди и передача E1</a>
    <a href="#s6">6. Паспорт и качество данных</a>
    <a href="#s7">7. Карта потерь TIMWOOD</a>
  </div>
</nav>
<main>
  <div class="wrap">
    <section class="card" id="s1">
      <h2>1. Протокол решения и пять KPI процесса</h2>
      <div class="callout"><b>Главная находка:</b> {esc(d["finding"])}<br><br><b>Предлагаемое изменение:</b> {esc(d["proposed_change"])}</div>
      {df_html(kpi_table)}
      <div class="grid-1">
        <div>{fig_div(fig_scen)}</div>
        <div>
          <h3>Сценарная оценка и допущения</h3>
          <p><b>Сценарий А ({esc(sc1["status_ru"])}):</b> порог {sc1["threshold_d"]:.0f} сут тишины затрагивает {ui.fmt_int(sc1["affected"])} отмен ({sc1["affected_share"] * 100:.2f}% отмен); медиана пула p50 не сдвигается (Δ = {sc1["lead_delta_p50_h"]:.1f} ч), p75 снижается на {sc1["lead_delta_p75_h"]:.1f} ч, разгрузка открытого пула — {ui.fmt_int(sc1["total_saving_d"])} кейсо-суток WIP.</p>
          <p><b>Сценарий Б ({esc(sc2["status_ru"])}):</b> {esc(sc2["reason"])}. Рекомендация: {esc(sc2["recommendation"])}.</p>
          <ul>{assumptions_li}</ul>
        </div>
      </div>
      <div class="caveat">Пороги KPI имеют статус assumed (не согласованы с владельцем процесса). Данные наблюдательные — причинных выводов и денежных ставок в журнале нет.</div>
    </section>

    <section class="card" id="s2">
      <h2>2. Куда уходит время</h2>
      <p><b>Три часов:</b> lead_total p50 = {m["lead_total_p50_h"] / 24:.2f} сут ({m["lead_total_p50_h"]:.1f} ч); lead_decision p50 = {m["lead_decision_p50_h"] / 24:.2f} сут, p95 = {m["lead_decision_p95_h"] / 24:.2f} сут, среднее = {m["lead_decision_mean_h"] / 24:.1f} сут; первый отправленный оффер O_Sent* p50 = {m["time_to_offer_p50_h"]:.2f} ч ({m["time_to_offer_p50_h"] / 24:.3f} сут).</p>
      <div class="grid-2">
        <div>{fig_div(fig_ts)}</div>
        <div>{fig_div(fig_nw)}</div>
      </div>
      {df_html(ts_disp)}
      <div class="caveat">Интервальная доля wait_employee близка к нулю из-за мгновенного перекрытия schedule маркером; реальная очередь измеряется отдельно по экземплярам (sum(queue_s) p50 = {m["queue_sum_median_h"]:.2f} ч, p90 = {m["queue_sum_p90_h"]:.1f} ч). Доля wait_client_call ({m["wait_wait_client_call_share"] * 100:.2f}%) — нижняя граница ожидания клиента.</div>
    </section>

    <section class="card" id="s3">
      <h2>3. Цикл обзвона и отмены</h2>
      <p>Исходы: A_Pending = {ui.fmt_int(m["outcome_A_Pending"])} ({m["outcome_pending_share"] * 100:.2f}%), A_Cancelled = {ui.fmt_int(m["outcome_A_Cancelled"])} ({m["outcome_cancelled_share"] * 100:.2f}%), A_Denied = {ui.fmt_int(m["outcome_A_Denied"])} ({m["outcome_denied_share"] * 100:.2f}%), цензура = {m["censored"]} ({m["censored_share"] * 100:.2f}%). Прямой переход W_Call after offers → A_Cancelled: {ui.fmt_int(m["cancel_after_call_cases"])} кейсов ({m["cancel_after_call_share"] * 100:.2f}% отмен, медиана последнего интервала тишины {m["cancel_after_call_median_h"]:.1f} ч = {m["cancel_after_call_median_h"] / 24:.1f} сут; sojourn на тех же отменах p50 = {m["sojourn_cancelled_after_call_p50_h"]:.1f} ч, против {m["sojourn_case_call_after_p50_h"]:.1f} ч по всем кейсам с обзвоном при {m["call_after_active_p50_min"]:.1f} мин активной речи на экземпляр).</p>
      <div class="grid-2">
        <div>{fig_div(fig_fu)}</div>
        <div>{fig_div(fig_hm)}</div>
      </div>
    </section>

    <section class="card" id="s4">
      <h2>4. Маршруты, граф переходов (DFG) и повторы</h2>
      <div class="grid-2">
        <div>{fig_div(fig_par)}</div>
        <div>{fig_div(fig_off)}</div>
      </div>
      {fig_div(fig_dfg)}
      {df_html(rw_disp)}
      <div class="caveat">Самый частый вариант покрывает лишь {m["variants_top1_share"] * 100:.2f}% заявок и не является нормой conformance. Мультиоффер встречается в {m["multi_offer_share"] * 100:.2f}% кейсов (макс. {m["max_offers_per_case"]}); конверсия считается строго по Selected ({m["selected_conversion"] * 100:.2f}%), не смешивая с Accepted ({m["accepted_case_share"] * 100:.2f}%).</div>
    </section>

    <section class="card" id="s5">
      <h2>5. Люди, передача работы E1 и автоматизация</h2>
      <p>E1 по сегментам = {m["e1_segments"]:.4f} ({ui.fmt_int(m["e1_pairs"])} пар) против наивных {m["e1_naive"]:.4f} по соседним событиям. Системный конвейер User_1 создаёт {m["automation_event_share"] * 100:.2f}% всех событий ({ui.fmt_int(m["user_1_events"])}) и {m["night_system_share"] * 100:.2f}% ночных событий (22:00–06:00 по Амстердаму), тогда как у сотрудников доля ночи = {m["night_human_event_rate"] * 100:.3f}%, а доля выходных = {m["weekend_human_event_rate"] * 100:.2f}% (максимум {m["weekend_max_resource_rate"] * 100:.1f}% у {esc(m["weekend_max_resource"])}).</p>
      <div class="grid-2">
        <div>{fig_div(fig_ho)}</div>
        <div>{fig_div(fig_we)}</div>
      </div>
    </section>

    <section class="card" id="s6">
      <h2>6. Паспорт и качество данных</h2>
      <p>Цензура: {m["censored"]} заявок без терминального статуса — медиана {m["censored_p50_h"]:.1f} ч ({m["censored_p50_h"] / 24:.1f} сут), максимум {m["censored_max_h"]:.1f} ч ({m["censored_max_h"] / 24:.1f} сут), при максимуме по всему логу {m["lead_total_max_h"]:.1f} ч ({m["lead_total_max_h"] / 24:.1f} сут).</p>
      {df_html(qp_disp)}
    </section>

    <section class="card" id="s7">
      <h2>7. Карта операционных потерь TIMWOOD</h2>
      {fig_div(fig_wm)}
      {df_html(wm_disp)}
    </section>
  </div>
</main>
</body>
</html>
"""
    out = REPORT / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size / 1024:.1f} KB)")


if __name__ == "__main__":
    main()
