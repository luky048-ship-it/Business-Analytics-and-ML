# Диагностический инструмент процесса кредитной заявки (BPI Challenge 2017)

Воспроизводимый пайплайн анализа журнала событий (`bronze → silver → gold`) и управленческий дашборд для владельца процесса кредитной заявки / операционного директора.

- **Бизнес-вопрос:** заявка живёт медианно **19.07 суток** (`457.6 ч`) при **25.3 минутах** реальной работы сотрудников (`flow_efficiency = 0.109%`). Где теряется время, сколько заявок теряется и какое изменение политики после оффера даёт измеримый результат?
- **Адресат и решение:** менять ли политику контакта после выставления оффера — перенастройка системного таймера повторного звонка (`+4` календарных дня, через A/B-эксперимент) и введение учётного правила автозакрытия неактивных заявок через `21` сутки полной тишины.
- **Формат:** диагностика закрытого исторического журнала заявок 2016 года (живой поток не имитируется).

---

## Быстрый старт (из корня репозитория)

### 1. Полная пересборка слоёв `silver → gold → HTML / Markdown`

```bash
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/02_silver.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/03_cases.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/04_gold.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/05_export_html.py
uv run --project ProcessAnalysis python ProcessAnalysis/HW3_ProcessMining/scripts/06_export_protocol.py
```

### 2. Запуск интерактивного Streamlit-приложения

```bash
uv run --project ProcessAnalysis streamlit run ProcessAnalysis/HW3_ProcessMining/Главная.py
```

### 3. Автономный режим без сервера (страховка)

Откройте локально в любом браузере статический одностраничный отчёт со встроенным `plotly.js` и всеми графиками:

- `ProcessAnalysis/HW3_ProcessMining/report/index.html`
- Выгруженный протокол решения: `ProcessAnalysis/HW3_ProcessMining/report/decision_protocol.md`

---

## Архитектура проекта

```text
ProcessAnalysis/HW3_ProcessMining/
├── Главная.py                    # Главная страница и навигация (читает только gold)
├── ui.py                         # Общие компоненты UI, кэш и построитель графа DFG
├── config.json                   # Единственный источник порогов, правил и определений
├── requirements.txt              # Зафиксированные зависимости рантайма приложения
├── pages/                        # 7 тематических страниц в порядке принятия решения
│   ├── 1_Протокол_решения.py
│   ├── 2_Куда_уходит_время.py
│   ├── 3_Цикл_обзвона_и_отмены.py
│   ├── 4_Маршруты_и_повторы.py
│   ├── 5_Люди_и_передача_работы.py
│   ├── 6_Паспорт_и_качество_данных.py
│   └── 7_Карта_потерь_TIMWOOD.py
├── scripts/
│   ├── 00_common.py              # Контракт, часовой пояс, объединение интервалов
│   ├── 01_prepare.py             # Подготовка bronze (не изменяется)
│   ├── 02_silver.py              # instances, segments, intervals + жёсткие assert'ы
│   ├── 03_cases.py               # offers, cases + проверка конверсии и цензуры
│   ├── 04_gold.py                # 13 parquet-витрин + kpi.json, decision.json, metrics.json
│   ├── 05_export_html.py         # Экспорт автономного report/index.html
│   └── 06_export_protocol.py     # Экспорт report/decision_protocol.md
├── artifacts/
│   ├── events.parquet            # Слой bronze (1 202 267 событий, 31 509 заявок)
│   ├── silver/                   # Пересобираемый промежуточный слой (в .gitignore)
│   └── gold/                     # Компактные предрассчитанные витрины для UI и отчётов
├── report/
│   ├── index.html                # Статический HTML-отчёт (plotly.js встроен один раз)
│   └── decision_protocol.md      # Протокол решения для руководителя
├── METRICS.md                    # Формальный реестр всех метрик
├── VERIFY.md                     # 14 самодостаточных pandas-сниппетов + 5 кейсов разбора
├── notes.md                      # Журнал проверенных и опровергнутых гипотез
└── PLAN_TALK.md                  # Сценарий 7-минутной защиты проекта
```

Все пути в коде привязаны к файлу через `Path(__file__).resolve().parent` без `Path.cwd()` и без абсолютных путей.

---

## Переносимость на другой журнал событий

Инструмент запускается без правки Python-кода на любом другом журнале с пятью обязательными полями (`case_id`, `activity`, `ts`, `resource`, `lifecycle`):
1. Укажите имена колонок в блоке `"columns"` файла `config.json`, терминальные состояния в `"terminal_states"` и системные ресурсы в `"system_resources"`.
2. Установите `"contract": {"enforce": false}` в `config.json` (отключает проверку контрольных сумм BPI Challenge 2017; при отсутствии колонки `EventOrigin` слой задачи определяется автоматически по `"instant_marker_prefixes"`).
3. Перезапустите `02_silver.py → 03_cases.py → 04_gold.py`.

---

## Деплой (бесплатные платформы)

### Основной вариант: Streamlit Community Cloud
1. Опубликуйте репозиторий на GitHub (в индексе хранятся только код, компактный слой `artifacts/gold/` ~1.2 МБ и `events.parquet` 25.4 МБ; тяжёлый `artifacts/silver/` исключён через `.gitignore`).
2. В панели [share.streamlit.io](https://share.streamlit.io) создайте приложение из репозитория:
   - **Main file path:** `ProcessAnalysis/HW3_ProcessMining/Главная.py`
   - Рабочая директория в Streamlit Cloud автоматически устанавливается в корень репозитория, подхватывая `.streamlit/config.toml` из корня и `ProcessAnalysis/HW3_ProcessMining/requirements.txt` рядом с `Главная.py`.

### Резервный вариант: GitHub Pages (статика без сервера)
Файл `ProcessAnalysis/HW3_ProcessMining/report/index.html` полностью автономен и может раздаваться напрямую через GitHub Pages или открываться локально двойным кликом.

---

## Ключевые методологические ограничения

- **Наблюдательные данные:** эксперимента в логе 2016 года нет — все зависимости и сценарные расчёты трактуются как статистические ассоциации и учётные границы, а не причинный эффект.
- **Нет данных о стоимости:** ставки оплаты сотрудников и стоимость фондирования в журнале отсутствуют, поэтому денежные оценки не выдумываются.
- **Оценочные пороги KPI (`assumed`):** целевые коридоры в `config.json` заданы как рабочий макет до согласования с владельцем процесса.
- **Сверка с внешними ориентирами (KPMG BPIC 2017):** средний lead time (`21.85 сут` ≈ `22 сут`), доля мультиоффера (`27.16%` ≈ `27%`) и конверсия `Selected` на `2+` офферах (`73.24%` = `73.24%`) сходятся точно; ориентир `69.09%` для «одного оффера» совпадает с нашей общей конверсией по всем кейсам (`69.09%`), тогда как строго при `n_offers == 1` конверсия равна `67.53%` (зафиксировано в `METRICS.md` и `notes.md`).
