"""06_export_protocol: build report/decision_protocol.md strictly from gold."""

from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
GOLD = BASE / "artifacts" / "gold"
REPORT = BASE / "report"


def load_json(name: str) -> dict:
    with open(GOLD / name, encoding="utf-8") as fh:
        return json.load(fh)


def fmt_int(v: float | int) -> str:
    return f"{int(round(v)):,}".replace(",", " ")


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    m = load_json("metrics.json")
    d = load_json("decision.json")
    k = load_json("kpi.json")

    sc1 = d["scenario_early_close"]
    sc2 = d["scenario_early_contact"]

    lines = [
        "# Протокол управленческого решения: политика контакта после оффера",
        "",
        f"- **Адресат:** {d['addressee']}",
        f"- **Владелец решения:** {d['owner']}",
        f"- **База расчёта:** исторический журнал BPI Challenge 2017 (`{fmt_int(m['n_events'])}` событий, `{fmt_int(m['n_cases'])}` заявок, `{fmt_int(m['n_offers'])}` офферов)",
        "",
        "## 1. Главная находка",
        "",
        d["finding"],
        "",
        "## 2. Пять KPI процесса (пороги оценочные — подлежат согласованию с владельцем)",
        "",
        "| KPI | Фактическое значение | Оценочный порог (`assumed`) | Действие при отклонении |",
        "|---|---|---|---|",
        (
            f"| {k['lead_decision']['title']} | p50 = **{k['lead_decision']['p50_h'] / 24:.2f} сут** ({k['lead_decision']['p50_h']:.1f} ч), "
            f"p95 = **{k['lead_decision']['p95_h'] / 24:.2f} сут** ({k['lead_decision']['p95_h']:.1f} ч) | "
            f"p50 ≤ {k['lead_decision']['target']['p50_h'] / 24:.0f} сут, p95 ≤ {k['lead_decision']['target']['p95_h'] / 24:.0f} сут | "
            f"{k['lead_decision']['action']} |"
        ),
        (
            f"| {k['flow_efficiency']['title']} | p50 = **{k['flow_efficiency']['p50'] * 100:.3f}%** "
            f"(активная работа p50 = {k['flow_efficiency']['active_p50_min']:.1f} мин) | "
            f"≥ {k['flow_efficiency']['target'] * 100:.2f}% | {k['flow_efficiency']['action']} |"
        ),
        (
            f"| {k['wait_split']['title']} | Ожидание клиента ≥ **{k['wait_split']['wait_client_call_share'] * 100:.2f}%** пула "
            f"(медиана кейса {k['wait_split']['wait_client_call_median_share'] * 100:.1f}%); "
            f"очередь по экз. p50 = **{k['wait_split']['queue_sum_median_h']:.2f} ч** | "
            f"Клиент ≤ {k['wait_split']['target']['wait_client_share'] * 100:.0f}% | {k['wait_split']['action']} |"
        ),
        (
            f"| {k['selected_conversion']['title']} | **{k['selected_conversion']['value'] * 100:.2f}%** кейсов "
            f"(справочно Accepted: {k['selected_conversion']['accepted_case_share'] * 100:.2f}%) | "
            f"≥ {k['selected_conversion']['target'] * 100:.0f}% | {k['selected_conversion']['action']} |"
        ),
        (
            f"| {k['cancel_after_call']['title']} | **{k['cancel_after_call']['share'] * 100:.2f}%** отмен ({fmt_int(k['cancel_after_call']['cases'])}); "
            f"тишина перед отменой p50 = **{k['cancel_after_call']['median_last_interval_h'] / 24:.1f} сут** ({k['cancel_after_call']['median_last_interval_h']:.1f} ч) | "
            f"Доля ≤ {k['cancel_after_call']['target']['share'] * 100:.0f}%, пауза ≤ {k['cancel_after_call']['target']['median_last_interval_h'] / 24:.0f} сут | "
            f"{k['cancel_after_call']['action']} |"
        ),
        "",
        "## 3. Доказательная база",
        "",
        f"- **Быстрый выпуск оффера внутри банка:** первый оффер отправляется клиенту (`O_Sent*`) медианно через **{m['time_to_offer_p50_h']:.2f} ч** ({m['time_to_offer_p50_h'] / 24:.3f} сут).",
        f"- **Автоматический первичный старт обзвона:** в **{m['call_after_initial_start_auto_share'] * 100:.2f}%** заявок первый `start` задачи `W_Call after offers` происходит в пределах 1 секунды после отправки оффера.",
        f"- **Фиксированный таймер повторного звонка:** среди `{fmt_int(m['followup_n'])}` заявок с повторным касанием **{m['followup_on_rule_share'] * 100:.2f}%** попадают в календарное правило «+4 дня с переносом воскресенья на понедельник» (медиана **{m['followup_p50_h']:.1f} ч**). Ещё `{fmt_int(m['no_followup_cases'])}` заявок обходятся без повторного звонка (почти 60% из них успешно закрываются в `A_Pending`).",
        f"- **Холостой простой перед отменой:** в `{fmt_int(m['cancel_after_call_cases'])}` из `{fmt_int(m['outcome_A_Cancelled'])}` отмен (**{m['cancel_after_call_share'] * 100:.2f}%**) отмене непосредственно предшествует `W_Call after offers` с медианной финальной паузой **{m['cancel_after_call_median_h']:.1f} ч** ({m['cancel_after_call_median_h'] / 24:.1f} сут).",
        "",
        "## 4. Предлагаемое изменение политики",
        "",
        d["proposed_change"],
        "",
        "## 5. Сценарная оценка эффекта (ассоциация и учётная граница, не причинный эффект)",
        "",
        f"### Сценарий А. Автоматическое закрытие через {sc1['threshold_d']:.0f} суток полной тишины",
        f"- **Тип оценки:** {sc1['status_ru']} (`{sc1['status']}`).",
        f"- **Охват:** `{fmt_int(sc1['affected'])}` отменённых заявок (**{sc1['affected_share'] * 100:.2f}%** всех отмен; **{sc1['affected_share_noncen'] * 100:.2f}%** нецензурированного пула).",
        f"- **Медиана всего пула (`lead_decision p50`):** **{sc1['new_lead_p50_h'] / 24:.2f} сут** (сдвиг **{sc1['lead_delta_p50_h']:.1f} ч** — все затронутые кейсы лежат выше медианы).",
        f"- **Сжатие правого хвоста:** p75 снижается на **{sc1['lead_delta_p75_h']:.1f} ч** ({sc1['lead_delta_p75_h'] / 24:.1f} сут), p90 — на **{sc1['lead_delta_p90_h']:.1f} ч**, p95 — на **{sc1['lead_delta_p95_h']:.1f} ч**.",
        f"- **Разгрузка открытого пула (WIP):** медианно **{sc1['median_saving_h']:.1f} ч** ({sc1['median_saving_h'] / 24:.1f} сут) на затронутую заявку; суммарно **{fmt_int(sc1['total_saving_d'])} кейсо-суток** (`{fmt_int(sc1['total_saving_h'])}` кейсо-часов).",
        f"- **Конверсия:** {sc1['conversion_note']}.",
        "",
        "### Сценарий Б. Перенастройка таймера повторного контакта и напоминаний",
        f"- **Статус оценки:** {sc2['status_ru']} (`{sc2['status']}`).",
        f"- **Обоснование:** {sc2['reason']}.",
        f"- **Рекомендация:** {sc2['recommendation']}.",
        "",
        "## 6. Явные допущения и ограничения",
        "",
    ]
    for i, item in enumerate(d["assumptions"], 1):
        lines.append(f"{i}. {item}")

    lines.extend(
        [
            "",
            "## 7. Способ проверки и воспроизводимости",
            "",
            d["verification"],
            "",
        ]
    )

    out = REPORT / "decision_protocol.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out} ({out.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
