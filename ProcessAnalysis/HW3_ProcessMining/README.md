# HW3 diagnostic tool: кредитная заявка (BPI Challenge 2017)

Диагностический прототип владельца процесса. Вопрос: заявка живёт ~19 суток при
десятках минут работы — где теряется время, сколько теряется, какое изменение сильнее.

## Порядок запуска (из корня репозитория)

```bash
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/02_silver.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/03_cases.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/04_gold.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/05_export_html.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/06_export_protocol.py
streamlit run ProcessAnalysis/HW3_ProcessMining/app.py
```

Статика без сервера: открыть `ProcessAnalysis/HW3_ProcessMining/report/index.html`.

## Структура

`scripts/00_common.py`, `02_silver.py` (instances/segments/intervals), `03_cases.py`
(offers/cases), `04_gold.py` (16 агрегатов + kpi/decision/metrics.json), `app.py` + `pages/`
(только gold), `report/index.html`, `report/decision_protocol.md`, `config.json`.
Ноутбуки ДЗ1/ДЗ2 и `01_prepare.py` не трогаем.

## Определения (кратко, полно — METRICS.md)

lead_decision — первое→первое терминальное; time_to_offer — первое→первый `O_Sent*`;
flow=union(active)/lead_decision; конверсия — доля кейсов с `Selected==True`;
KPI 5 строгий (81.86%) + широкий фон 98.95% справочно. Пороги `assumed`, не согласованы.

## Ограничения

Наблюдательные данные, причинности нет. Раннее закрытие — учётное правило
(median delta 0.0). Денег в журнале нет. `wait_employee≈0` — артефакт, очередь — отдельно.
