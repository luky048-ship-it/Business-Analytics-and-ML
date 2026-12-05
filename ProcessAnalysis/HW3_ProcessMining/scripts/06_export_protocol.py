"""06_export_protocol: report/decision_protocol.md from gold only."""
from __future__ import annotations

import json
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
GOLD = BASE / "artifacts" / "gold"
REPORT = BASE / "report"


def main() -> None:
    REPORT.mkdir(parents=True, exist_ok=True)
    m = json.load(open(GOLD / "metrics.json", encoding="utf-8"))
    d = json.load(open(GOLD / "decision.json", encoding="utf-8"))
    k = json.load(open(GOLD / "kpi.json", encoding="utf-8"))
    sc = d["scenario_early_close"]
    lines = [
        "# Протокол решения: политика контакта после оффера",
        f"Адресат: {d['addressee']}. Владелец: {d['owner']}.",
        "",
        f"Находка: {d['finding']}.",
        (f"Доказательство: lead p50 {m['lead_decision_p50_h']/24:.2f} сут; "
         f"flow {m['flow_efficiency_p50']*100:.3f}%; клиент {m['wait_wait_client_call_share']*100:.1f}%; "
         f"on-rule {m['followup_on_rule_share']*100:.1f}% p50 {m['followup_p50_h']:.1f} ч; "
         f"отмены после обзвона {m['cancel_after_call_share']*100:.1f}%, интервал {m['cancel_after_call_median_h']/24:.1f} сут."),
        f"Изменение: {d['proposed_change']}.",
        ("Сценарий раннего закрытия (учётное правило, не эффект): "
         f"порог {sc['threshold_d']:.0f} дн, затронуто {sc['affected']:,} ({sc['affected_share']*100:.1f}% отмен), "
         f"медиана пула {sc['new_lead_p50_h']/24:.2f} сут delta {sc['lead_delta_p50_h']:.1f} ч, "
         f"медианная экономия {sc['median_saving_h']:.1f} ч, суммарно {sc['total_saving_h']/24:,.0f} сут WIP. "
         f"{sc['conversion_note']}."),
        (f"Сценарий раннего контакта: {d['scenario_early_contact']['status']}, "
         f"рекомендация — {d['scenario_early_contact']['recommendation']}."),
        "Допущения: " + "; ".join(d["assumptions"]),
        f"Проверка: {d['verification']}.",
        f"KPI: lead {k['lead_decision']['p50_h']/24:.2f} сут; flow {k['flow_efficiency']['p50']*100:.3f}%; "
        f"конверсия {k['selected_conversion']['value']*100:.2f}% (пороги не согласованы).",
    ]
    out = REPORT / "decision_protocol.md"
    out.write_text("\n\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {out} {out.stat().st_size} B")


if __name__ == "__main__":
    main()
