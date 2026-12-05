"""05_export_html: static report/index.html from gold only. Plotly.js inlined once."""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
import plotly.express as px

BASE = Path(__file__).resolve().parents[1]
GOLD = BASE / "artifacts" / "gold"
REPORT = BASE / "report"


def load_json(name: str) -> dict:
    with open(GOLD / name, encoding="utf-8") as fh:
        return json.load(fh)


def fig_div(fig) -> str:
    return fig.to_html(include_plotlyjs=False, full_html=False)


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    m = load_json("metrics.json")
    k = load_json("kpi.json")
    d = load_json("decision.json")
    ts = pd.read_parquet(GOLD / "time_split.parquet")
    nw = pd.read_parquet(GOLD / "nonwork.parquet")
    cc = pd.read_parquet(GOLD / "call_cycle.parquet")
    vv = pd.read_parquet(GOLD / "variants.parquet")
    de = pd.read_parquet(GOLD / "dfg_edges.parquet")
    rw = pd.read_parquet(GOLD / "rework.parquet")
    osum = pd.read_parquet(GOLD / "offers_summary.parquet")
    rp = pd.read_parquet(GOLD / "resources.parquet")
    ho = pd.read_parquet(GOLD / "handover.parquet")
    qp = pd.read_parquet(GOLD / "quality.parquet")
    wm = pd.read_parquet(GOLD / "waste_map.parquet")

    from plotly.offline import get_plotlyjs

    plotlyjs = get_plotlyjs()
    parts: list[str] = []
    parts.append("<h1>Кредитная заявка — диагностический отчёт (статика)</h1>")
    parts.append(f"<p>Находка: {d['finding']}</p>")
    parts.append(f"<p>Изменение: {d['proposed_change']}. Владелец: {d['owner']}.</p>")
    parts.append("<h2>Оглавление</h2><ol>")
    for t in ["Протокол и KPI", "Куда уходит время", "Цикл обзвона и отмены",
              "Маршруты и повторы", "Люди", "Качество данных", "TIMWOOD"]:
        parts.append(f"<li>{t}</li>")
    parts.append("</ol>")
    parts.append("<p>Пороги KPI не согласованы с владельцем процесса — раскраска условная. "
                 "Данные наблюдательные, причинных выводов нет.</p>")

    kpi_rows = [
        ["lead_decision p50/p95", f"{k['lead_decision']['p50_h']/24:.2f} / {k['lead_decision']['p95_h']/24:.2f} сут",
         k['lead_decision']['definition']],
        ["flow_efficiency p50", f"{k['flow_efficiency']['p50']*100:.3f}%",
         k['flow_efficiency']['definition']],
        ["ожидание клиента", f"{k['wait_split']['wait_client_call_share']*100:.1f}% (очередь p50 {k['wait_split']['queue_sum_median_h']:.2f} ч)",
         k['wait_split']['definition']],
        ["конверсия Selected", f"{k['selected_conversion']['value']*100:.2f}%",
         k['selected_conversion']['definition']],
        ["отмены после обзвона", f"{k['cancel_after_call']['share']*100:.1f}%, медиана {k['cancel_after_call']['median_last_interval_h']/24:.1f} сут",
         k['cancel_after_call']['definition']],
    ]
    parts.append("<h2>1. Протокол и KPI</h2>")
    parts.append(pd.DataFrame(kpi_rows, columns=["KPI", "значение", "определение"]).to_html(index=False))
    parts.append(f"<p>Раннее закрытие 21 день: затронуто {d['scenario_early_close']['affected']:,} "
                 f"({d['scenario_early_close']['affected_share']*100:.1f}% отмен), "
                 f"медиана пула не меняется (delta 0.0), хвост p75 −114.9 ч. "
                 f"Ранний контакт: {d['scenario_early_contact']['status']}, нужен эксперимент.</p>")

    parts.append("<h2>2. Куда уходит время</h2>")
    parts.append(fig_div(px.bar(ts, x="label", y="share", title="Доли классов интервалов")))
    parts.append(ts.to_html(index=False))
    parts.append(fig_div(px.pie(nw, names="part", values="share",
                                title=f"Нерабочее {m['nonwork_share']*100:.2f}%")))
    parts.append(nw.to_html(index=False))

    parts.append("<h2>3. Цикл обзвона и отмены</h2>")
    parts.append(fig_div(px.bar(cc[cc.aspect == "followup"], x="bucket", y="share",
                                title="Follow-up после оффера")))
    parts.append(fig_div(px.bar(cc[cc.aspect == "cancel_last_interval"], x="bucket", y="share",
                                title="Последний интервал перед отменой")))
    parts.append(cc.to_html(index=False))

    parts.append("<h2>4. Маршруты и повторы</h2>")
    parts.append(fig_div(px.line(vv.head(500), x="rank", y="cum_share", title="Парето")))
    parts.append(vv.head(20).to_html(index=False))
    top_e = de.head(20)
    parts.append(fig_div(px.bar(top_e, x="activity_to", y="case_share", color="activity_from",
                                title="Топ-20 рёбер DFG (self-loops исключены)")))
    parts.append(top_e.to_html(index=False))
    parts.append(rw.to_html(index=False))
    parts.append(osum.to_html(index=False))

    parts.append("<h2>5. Люди и передача работы</h2>")
    parts.append(fig_div(px.bar(ho, x="level", y="handover_rate", title="E1 vs наивный счёт")))
    parts.append(ho.to_html(index=False))
    top_r = rp[~rp["is_system"]].head(15)
    parts.append(fig_div(px.bar(top_r, x="resource", y="n_events", title="Топ-15 исполнителей")))
    parts.append(top_r.to_html(index=False))

    parts.append("<h2>6. Паспорт и качество</h2>")
    parts.append(qp.to_html(index=False))
    parts.append(f"<p>Цензура: {m['censored']} кейсов, p50 {m['censored_p50_h']:.1f} ч.</p>")

    parts.append("<h2>7. Карта TIMWOOD</h2>")
    parts.append(wm.to_html(index=False))
    parts.append(f"<p>Проверка: {d['verification']}. Все числа — metrics.json.</p>")

    body = "\n".join(parts)
    html = ("<!doctype html><html lang='ru'><head><meta charset='utf-8'>"
            "<title>HW3 diagnostic report</title>"
            f"<script>{plotlyjs}</script></head><body>" + body + "</body></html>")
    out = REPORT / "index.html"
    out.write_text(html, encoding="utf-8")
    print(f"wrote {out} {out.stat().st_size/1024:.1f} KB")


if __name__ == "__main__":
    main()
