# Протокол решения: политика контакта после оффера

Адресат: process owner, head of operations. Владелец: process owner.



Находка: application lives ~19 days with minutes of real work; follow-up after offer is a fixed +4 calendar day timer, not human SLA.

Доказательство: lead p50 19.07 сут; flow 0.109%; клиент 71.2%; on-rule 85.2% p50 95.8 ч; отмены после обзвона 81.9%, интервал 26.7 сут.

Изменение: reconfigure the waiting rule after offer and close inactive applications after 21 days without events.

Сценарий раннего закрытия (учётное правило, не эффект): порог 21 дн, затронуто 7,787 (74.7% отмен), медиана пула 19.07 сут delta 0.0 ч, медианная экономия 139.7 ч, суммарно 45,065 сут WIP. conversion unchanged.

Сценарий раннего контакта: not_identifiable, рекомендация — experiment needed.

Допущения: association, not effect; observational data, no experiment; early close is an accounting rule change; lead reduction follows by construction; conversion unchanged under early close

Проверка: re-run VERIFY.md fragments on events.parquet; re-run scripts/02_silver.py and 03_cases.py and 04_gold.py.

KPI: lead 19.07 сут; flow 0.109%; конверсия 69.09% (пороги не согласованы).
